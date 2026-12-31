# SPDX-License-Identifier: GPL-2.0-only
"""Resolve static cross-file control transfers in the same address space as the VM."""

from __future__ import annotations

from collections.abc import Mapping

from .address_fields import PageBinding
from .engine_adapter import Token
from .errors import require
from .static_adapter import SpecAdapter

Pages = dict[str, list[Token]]
# Keyed by the flow instruction's stable ID, never by the numeric address alone.
Transfers = dict[str, tuple[str, str, str, int]]


def read_pages(
    adapter: SpecAdapter, sources: Mapping[str, bytes], links: Mapping[str, str], *, output: bool = False
) -> tuple[dict[str, SpecAdapter], Pages, Transfers]:
    require(
        bool(sources)
        and len({k.casefold() for k in sources}) == len(sources)
        and all(k and ":" not in k for k in sources),
        "invalid or duplicate page names",
    )
    adapters = {name: adapter.derive(stream_id=name, external_links=links) for name in sources}
    pages = {
        name: (adapters[name].parse_output(data) if output else adapters[name].parse(data))
        for name, data in sources.items()
    }
    transfers: Transfers = {}
    incoming: dict[str, set[int]] = {name: set() for name in pages}
    found = set()
    for name, tokens in pages.items():
        for token in tokens:
            key = token.metadata["id"]
            if key not in links or token.kind == "unknown":
                continue
            dest = links[key]
            flow = (adapter.rules[token.name]["semantics"] or {}).get("flow", {})
            require(dest in pages and flow.get("type") in ("branch", "jump", "call"), "unknown page link")
            found.add(key)
            if isinstance(flow["target"], str):
                field = flow["target"]
                address = adapter.target(token, field)
                transfers[key] = name, field, dest, address
                incoming[dest].add(address)
    require(found == links.keys(), "unknown page link")
    for name, offsets in incoming.items():
        # Only a jump into a coalesced run needs another pass. Ordinary pages stay single-pass.
        if offsets - {t.offset for t in pages[name]}:
            page = adapters[name].derive(protected_offsets=sorted(offsets))
            page.output_offsets = sorted(offsets)
            adapters[name] = page
            pages[name] = page.parse_output(sources[name]) if output else page.parse(sources[name])
    return adapters, pages, transfers


def bind_pages(adapters: dict[str, SpecAdapter], before: Pages, after: Pages, transfers: Transfers) -> None:
    """Use destination layouts for the writer, and actual destination tokens for readback."""
    indexes = {}
    for name, old in before.items():
        new = after[name]
        require(
            [(t.metadata["id"], t.kind) for t in old] == [(t.metadata["id"], t.kind) for t in new],
            "ambiguous page record layout",
        )
        indexes[name] = PageBinding(
            {t.offset: t for t in old},
            {t.offset: t for t in new},
            {a.offset: b.offset for a, b in zip(old, new, strict=True)},
        )
    bindings: dict[str, dict[tuple[str, str], PageBinding]] = {name: {} for name in adapters}
    targets: dict[str, set[int]] = {name: set() for name in adapters}
    for key, (name, field, dest, address) in transfers.items():
        binding = indexes[dest]
        require(
            address in binding.before and binding.before[address].kind != "unknown",
            f"{key} is not linked to a known boundary in {dest}",
        )
        bindings[name][key, field] = binding
        targets[dest].add(binding.offsets[address])
    for name, adapter in adapters.items():
        adapter.bindings = bindings[name]
        adapter.output_offsets = sorted(targets[name])
