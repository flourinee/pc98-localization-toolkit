# SPDX-License-Identifier: GPL-2.0-only
"""Finite-domain route witnesses. Absence of a witness never proves unreachability."""
from __future__ import annotations

from itertools import product
from math import prod
from typing import Any
from collections.abc import Mapping, Sequence

from .io import digest
from .layout import audit_screen
from .static_adapter import SpecAdapter
from .static_op_spec import OPERATIONS, expression, integer, require
from .static_vm import execute


def rpn(items: Sequence[Any], params: set[str], variables: set[str]) -> Any:
    """Lower a decoded postfix program into the existing checked expression language."""
    stack: list[Any] = []
    for item in items:
        if isinstance(item, dict) and set(item) == {"op"}:
            op = item["op"]
            require(isinstance(op, str) and op in OPERATIONS, "unknown postfix operation")
            size = OPERATIONS[op]
            require(len(stack) >= size, "postfix stack underflow")
            stack[-size:] = [{"op": op, "args": stack[-size:]}]
        else:
            stack.append(item)
    require(len(stack) == 1, "postfix stack must contain one result")
    expression(stack[0], params, variables)
    return stack[0]


def explore(adapter: SpecAdapter, data: bytes, domains: Mapping[str, list[Any]], *,
            pages: Mapping[str, bytes] | None = None, links: Mapping[str, str] | None = None,
            entry: int = 0, max_paths: int = 256, max_steps: int = 10000,
            layout: dict[str, Any] | None = None) -> dict[str, Any]:
    integer(max_paths, 1, 65536, "max_paths")
    samples = dict(domains)
    for var, declaration in adapter.spec.data["state"].items():
        if declaration["type"] == "bool" and "initial" not in declaration:
            samples.setdefault(var, [False, True])
    require(all(isinstance(v, list) and v for v in samples.values()), "empty input domain")
    total = prod(len(v) for v in samples.values())
    require(total <= max_paths, "route budget exceeded")
    routes = []
    paths: dict[tuple[str, ...], list[int]] = {}
    witnesses: dict[str, dict[str, Any]] = {}
    for idx, values in enumerate(product(*samples.values())):
        state = dict(zip(samples, values, strict=True))
        trace = execute(adapter, data, entry=entry, initial_state=state, max_steps=max_steps, pages=pages, links=links)
        records = [event for event in trace["events"] if "record_id" in event]
        path = tuple(e["record_id"] for e in records)
        paths.setdefault(path, []).append(idx)
        for step, event in enumerate(records):
            record = event["record_id"]
            if record not in witnesses or witnesses[record]["steps"] > step:
                witnesses[record] = {"route": idx, "steps": step, "initial": state}
        drawing = audit_screen(trace["events"], layout) if layout is not None else {"ok": True}
        routes.append(dict(initial=state, status=trace["status"], state=trace["state"],
                           ok=trace["ok"] and drawing["ok"], layout=drawing,
                           decisions=[(e["record_id"], e["taken"]) for e in records if "taken" in e],
                           events=trace["events"]))
    streams = {adapter.stream_id: data, **(pages or {})}
    all_ids = {t.metadata["id"] for name, payload in streams.items() for t in SpecAdapter(adapter.spec, name).parse(payload)}
    return {"format": "pc98-routes-v1", "ok": all(r["ok"] for r in routes), "cases": total,
            "streams": {name: digest(payload) for name,payload in streams.items()},
            "paths": [{"records": list(path), "routes": group} for path, group in paths.items()],
            "domains": samples, "witnesses": witnesses, "unobserved": sorted(all_ids - witnesses.keys()), "routes": routes}
