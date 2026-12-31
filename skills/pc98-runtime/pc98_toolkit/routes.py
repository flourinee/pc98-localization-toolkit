# SPDX-License-Identifier: GPL-2.0-only
"""Finite-domain route witnesses. Absence of a witness never proves unreachability."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from itertools import product
from math import prod
from typing import Any

from .io import digest
from .layout import audit_screen
from .static_adapter import SpecAdapter
from .static_op_spec import OPERATIONS, expression, integer, require
from .static_vm import _execute, _prepare
from .trace_view import project_routes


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


def explore(
    adapter: SpecAdapter,
    data: bytes,
    domains: Mapping[str, list[Any]],
    *,
    pages: Mapping[str, bytes] | None = None,
    links: Mapping[str, str] | None = None,
    entry: int = 0,
    max_paths: int = 256,
    max_steps: int = 10000,
    layout: dict[str, Any] | None = None,
    text_mode: str = "original",
) -> dict[str, Any]:
    integer(max_paths, 1, 65536, "max_paths")
    samples = dict(domains)
    for var, declaration in adapter.spec.data["state"].items():
        if declaration["type"] == "bool" and "initial" not in declaration:
            samples.setdefault(var, [False, True])
    require(all(isinstance(v, list) and v for v in samples.values()), "empty input domain")
    total = prod(len(v) for v in samples.values())
    require(total <= max_paths, "route budget exceeded")
    program = _prepare(adapter, data, pages, links)
    routes = []
    paths: dict[tuple[str, ...], list[int]] = {}
    witnesses: dict[str, dict[str, Any]] = {}
    access: dict[str, dict[str, set[str]]] = {}
    states: dict[tuple[Any, ...], int] = {}
    nodes: list[dict[str, Any]] = []
    edges: dict[tuple[int, int], int] = {}
    observed = 0
    for idx, values in enumerate(product(*samples.values())):
        state = dict(zip(samples, values, strict=True))
        trace = _execute(program, entry, state, max_steps, max_call_depth=128, observe_access=True)
        records = [event for event in trace["events"] if "record_id" in event]
        observed += len(records)
        require(observed <= 1_000_000, "aggregate route budget exceeded")
        path = tuple(e["record_id"] for e in records)
        paths.setdefault(path, []).append(idx)
        previous = None
        constraints: list[dict[str, Any]] = []
        for step, event in enumerate(records):
            record = event["record_id"]
            summary = access.setdefault(record, {"reads": set(), "writes": set()})
            for key in summary:
                summary[key].update(event[key])
            # Never join on a PC alone. A different caller can give the same bytes a different continuation.
            signature = (record, tuple(event["state_before"].items()), tuple(event["return_stack"]))
            node = states.setdefault(signature, len(states))
            if node == len(nodes):
                nodes.append({"record_id": record, "route": idx, "step": step, "visits": 0})
            nodes[node]["visits"] += 1
            event["node"] = node
            if previous is not None:
                edges.setdefault((previous, node), idx)
            previous = node
            if record not in witnesses or witnesses[record]["steps"] > step:
                witnesses[record] = {
                    "route": idx,
                    "steps": step,
                    "initial": state,
                    "constraint_count": len(constraints),
                }
            flow = adapter.rules[event["name"]]["semantics"]["flow"]
            if flow["type"] == "branch" and "taken" in event:
                constraints.append(
                    {
                        "record_id": record,
                        "step": step,
                        "condition": deepcopy(flow["condition"]),
                        "taken": event["taken"],
                        "state": event["state_after"],
                        "parameters": event["parameters"],
                    }
                )
        drawing = audit_screen(trace["events"], layout) if layout is not None else {"ok": True}
        routes.append(
            dict(
                initial=state,
                status=trace["status"],
                state=trace["state"],
                ok=trace["ok"] and drawing["ok"],
                layout=drawing,
                decisions=[(e["record_id"], e["taken"]) for e in records if "taken" in e],
                constraints=constraints,
                events=trace["events"],
            )
        )
    streams = {adapter.stream_id: data, **(pages or {})}
    all_ids = program.record_ids
    result = {
        "format": "pc98-routes-v1",
        "ok": all(r["ok"] for r in routes),
        "cases": total,
        "streams": {name: digest(payload) for name, payload in streams.items()},
        "paths": [{"records": list(path), "routes": group} for path, group in paths.items()],
        "observed_order": sorted(witnesses, key=lambda k: (witnesses[k]["steps"], witnesses[k]["route"], k)),
        "variable_access": {r: {k: sorted(v) for k, v in info.items()} for r, info in access.items()},
        "observed_graph": {
            "nodes": nodes,
            "edges": [{"from": a, "to": b, "route": i} for (a, b), i in edges.items()],
            "visits": observed,
            "merged_visits": observed - len(nodes),
        },
        "domains": samples,
        "witnesses": witnesses,
        "unobserved": sorted(all_ids - witnesses.keys()),
        "routes": routes,
    }
    return project_routes(result, text_mode)
