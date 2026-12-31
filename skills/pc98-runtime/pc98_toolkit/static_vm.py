# SPDX-License-Identifier: GPL-2.0-only
"""Conservative control-flow recovery and bounded offline execution of OP semantics."""

from __future__ import annotations

import operator
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Any

from .engine_adapter import Token
from .errors import AdapterError
from .page_graph import Pages, read_pages
from .static_adapter import SpecAdapter
from .static_op_spec import integer, require, state_value
from .trace_view import project_trace

UNKNOWN = object()


def truth(value: object) -> bool:
    require(type(value) in (bool, int), "condition must be boolean or integer")
    return bool(value)


def evaluate(expr: Any, parameters: Mapping[str, Any], state: Mapping[str, Any]) -> Any:
    if not isinstance(expr, dict):
        return expr
    if "param" in expr:
        return parameters[expr["param"]]
    if "var" in expr:
        return state[expr["var"]]
    if "table" in expr:
        index = evaluate(expr["index"], parameters, state)
        if index is UNKNOWN:
            return UNKNOWN
        integer(index, 0, len(expr["table"]) - 1, "lookup index")
        return expr["table"][index]
    if expr["op"] in ("and", "or"):
        left = evaluate(expr["args"][0], parameters, state)
        short_value = expr["op"] == "or"
        if left is not UNKNOWN and truth(left) == short_value:
            return short_value
        right = evaluate(expr["args"][1], parameters, state)
        if right is not UNKNOWN and truth(right) == short_value:
            return short_value
        return UNKNOWN if left is UNKNOWN or right is UNKNOWN else not short_value
    args = [evaluate(arg, parameters, state) for arg in expr["args"]]
    if any(arg is UNKNOWN for arg in args):
        return UNKNOWN
    op = expr["op"]
    if op == "not":
        return not truth(args[0])
    if op in ("eq", "ne", "lt", "le", "gt", "ge"):
        require(type(args[0]) is type(args[1]), "comparison operands must have the same type")
        return getattr(operator, op)(*args)
    require(all(type(arg) is int for arg in args), "arithmetic requires integer operands")
    if op in ("div", "mod"):
        require(args[1] != 0, "division by zero")
        quotient = (abs(args[0]) // abs(args[1])) * (-1 if (args[0] < 0) != (args[1] < 0) else 1)
        result = quotient if op == "div" else args[0] - quotient * args[1]
    else:
        if op in ("shl", "shr"):
            integer(args[1], 0, 63, "shift count")
        functions: dict[str, Callable[..., int]] = {
            "add": operator.add,
            "sub": operator.sub,
            "mul": operator.mul,
            "bit_and": operator.and_,
            "bit_or": operator.or_,
            "bit_xor": operator.xor,
            "shl": operator.lshift,
            "shr": operator.rshift,
            "neg": operator.neg,
            "bit_not": operator.invert,
        }
        result = functions[op](*args)
    require(result.bit_length() <= 128, "expression intermediate exceeds 128 bits")
    return result


def snapshot(state: Mapping[str, Any]) -> dict[str, Any]:
    return {key: None if value is UNKNOWN else value for key, value in state.items()}


def token_record(token: Token) -> dict[str, Any]:
    result = {
        "id": token.metadata["id"],
        "kind": token.kind,
        "name": token.name,
        "offset": token.offset,
        "length": token.length,
        "raw_hex": token.raw.hex(),
        "parameters": token.metadata.get("parameters", {}),
    }
    if token.kind == "text":
        result.update(original_text=token.text, codec=token.codec)
    return result


def flow_target(adapter: SpecAdapter, token: Token, flow: dict[str, Any], state: Mapping[str, Any]) -> Any:
    target = flow["target"]
    return (
        adapter.target(token, target)
        if isinstance(target, str)
        else evaluate(target, token.metadata["parameters"], state)
    )


def _program_pages(
    adapter: SpecAdapter, data: bytes, pages: Mapping[str, bytes] | None, links: Mapping[str, str]
) -> Pages:
    require(adapter.stream_id not in (pages or {}), "duplicate stream")
    sources = {adapter.stream_id: data, **(pages or {})}
    return read_pages(adapter, sources, links, output=True)[1]


def _reachable_locations(
    start: tuple[str, int], valid_entry: bool, edges: Sequence[dict[str, Any]], stream_id: str
) -> set[tuple[str, int]]:
    reachable: set[tuple[str, int]] = set()
    pending = [start] if valid_entry else []
    adjacency: dict[tuple[str, int], list[tuple[str, int]]] = {}
    for item in edges:
        if item["valid"]:
            source = (item.get("stream", stream_id), item["from"])
            adjacency.setdefault(source, []).append((item.get("to_stream", stream_id), item["to"]))
    while pending:
        current = pending.pop()
        if current not in reachable:
            reachable.add(current)
            pending.extend(adjacency.get(current, []))
    return reachable


def control_flow(
    adapter: SpecAdapter,
    data: bytes,
    entry: int = 0,
    *,
    pages: Mapping[str, bytes] | None = None,
    links: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    destinations = links or {}
    streams = _program_pages(adapter, data, pages, destinations)
    multi = len(streams) > 1
    tokens = [(name, t) for name, group in streams.items() for t in group]
    known = {(name, t.offset) for name, t in tokens if t.kind != "unknown"}
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    problems: list[dict[str, Any]] = []
    continuations = {
        (name, t.offset + t.length)
        for name, t in tokens
        if t.kind != "unknown" and (adapter.rules[t.name]["semantics"] or {}).get("flow", {}).get("type") == "call"
    }

    def edge(token: Token, target: int, kind: str, page: str, current_scene: str, current_loc: dict[str, Any]) -> None:
        valid = type(target) is int and (page, target) in known
        edges.append(
            {
                "from": token.offset,
                "to": target,
                "kind": kind,
                "valid": valid,
                **({"stream": current_scene, "to_stream": page} if multi else {}),
            }
        )
        if not valid:
            problems.append({**current_loc, "kind": "invalid_target", "target": target})

    for scene, token in tokens:
        dest = destinations.get(token.metadata["id"], scene)
        origin = {"stream": scene} if multi else {}
        location = {"offset": token.offset, **origin}
        node = token_record(token)
        node.update(origin)
        nodes.append(node)
        semantics = adapter.rules[token.name]["semantics"] if token.kind != "unknown" else None
        if semantics is None:
            node["flow"] = "unresolved"
            problems.append(
                {**location, "kind": "unknown_opcode" if token.kind == "unknown" else "unresolved_semantics"}
            )
            continue
        flow = semantics["flow"]
        kind, following = flow["type"], token.offset + token.length
        node["flow"] = kind
        node["evidence"] = adapter.rules[token.name]["evidence"]
        for operand in adapter.rules[token.name]["operands"]:
            reference_page = dest if flow.get("target") == operand["name"] else scene
            if "target" in operand and (reference_page, adapter.target(token, operand["name"])) not in known:
                problems.append(
                    {
                        **location,
                        "kind": "invalid_reference",
                        "field": operand["name"],
                        "target": adapter.target(token, operand["name"]),
                    }
                )
        if kind in ("next", "branch", "call"):
            edge(token, following, "fallthrough" if kind != "call" else "return_continuation", scene, scene, location)
        if kind in ("jump", "branch", "call"):
            target = flow["target"]
            try:
                destination = flow_target(adapter, token, flow, {name: UNKNOWN for name in adapter.spec.data["state"]})
                if destination is UNKNOWN:
                    edges.append({**origin, "from": token.offset, "to": None, "kind": "indirect", "valid": False})
                    problems.append({**location, "kind": "indirect_target", "expression": target})
                else:
                    edge(token, destination, "taken" if kind == "branch" else kind, dest, scene, location)
            except (AdapterError, TypeError, ValueError) as error:
                problems.append({**location, "kind": "target_evaluation", "error": str(error)})
        if kind == "return":
            if not continuations:
                problems.append({**location, "kind": "unresolved_return"})
            for caller, target in sorted(continuations):
                edge(token, target, "possible_return", caller, scene, location)
        if kind == "unresolved":
            problems.append({**location, "kind": "unresolved_semantics", "reason": flow["reason"]})
    start = (adapter.stream_id, entry)
    valid_entry = type(entry) is int and start in known
    if not valid_entry:
        problems.append({"offset": entry, "kind": "invalid_entry"})
    reachable = _reachable_locations(start, valid_entry, edges, adapter.stream_id)

    def locations(addresses: set[tuple[str, int]]) -> list[Any]:
        return [{"stream": s, "offset": n} if multi else n for s, n in sorted(addresses)]

    return {
        "format": "pc98-linked-cfg-v1" if multi else "pc98-static-cfg-v1",
        "ok": not problems,
        "complete": not problems,
        "entry": {"stream": start[0], "offset": entry} if multi else entry,
        "nodes": nodes,
        "edges": edges,
        "problems": problems,
        "reachable_offsets": locations(reachable),
        "unreached_offsets": locations({(s, t.offset) for s, t in tokens} - reachable),
    }


class _ObservedState(dict[str, Any]):
    """Collect executed variable accesses, including same-value writes and short-circuit reads."""

    reads: list[str]
    writes: list[str]

    def __getitem__(self, key: str) -> Any:
        self.reads.append(key)
        return super().__getitem__(key)

    def __setitem__(self, key: str, value: Any) -> None:
        self.writes.append(key)
        super().__setitem__(key, value)


@dataclass(frozen=True)
class _Program:
    """Execution-scoped decoded streams. No mutable VM or event state is shared."""

    adapter: SpecAdapter
    streams: Mapping[str, Mapping[int, Token]]
    destinations: Mapping[str, str]
    record_ids: frozenset[str]
    complete: bool


def _freeze_page(tokens: list[Token]) -> Mapping[int, Token]:
    records = {}
    for token in tokens:
        metadata = {
            key: MappingProxyType(value) if isinstance(value, dict) else value for key, value in token.metadata.items()
        }
        records[token.offset] = replace(token, metadata=MappingProxyType(metadata))
    return MappingProxyType(records)


def _prepare(
    adapter: SpecAdapter, data: bytes, pages: Mapping[str, bytes] | None, links: Mapping[str, str] | None
) -> _Program:
    destinations = links or {}
    streams = {
        name: _freeze_page(tokens) for name, tokens in _program_pages(adapter, data, pages, destinations).items()
    }
    record_ids = frozenset(t.metadata["id"] for page_tokens in streams.values() for t in page_tokens.values())
    complete = adapter.spec.semantics_complete and all(
        t.kind != "unknown" for page in streams.values() for t in page.values()
    )
    return _Program(adapter, MappingProxyType(streams), MappingProxyType(dict(destinations)), record_ids, complete)


def execute(
    adapter: SpecAdapter,
    data: bytes,
    *,
    entry: int = 0,
    initial_state: dict[str, Any] | None = None,
    max_steps: int = 10000,
    max_call_depth: int = 128,
    pages: Mapping[str, bytes] | None = None,
    links: Mapping[str, str] | None = None,
    observe_access: bool = False,
    text_mode: str = "original",
) -> dict[str, Any]:
    program = _prepare(adapter, data, pages, links)
    return project_trace(_execute(program, entry, initial_state, max_steps, max_call_depth, observe_access), text_mode)


def _event_kind(token: Token, flow_kind: str) -> str:
    if token.kind == "text":
        return "text"
    if flow_kind in ("jump", "branch"):
        return "branch"
    return flow_kind if flow_kind in ("call", "return") else token.kind


def _apply_effects(
    effects: Sequence[dict[str, Any]],
    parameters: Mapping[str, Any],
    state: dict[str, Any],
    declarations: Mapping[str, Any],
    events: list[dict[str, Any]],
    step_index: int,
    pc: int,
    scene: str,
) -> None:
    for effect in effects:
        if effect["type"] == "set":
            value = evaluate(effect["value"], parameters, state)
            state[effect["var"]] = (
                UNKNOWN if value is UNKNOWN else state_value(value, declarations[effect["var"]], wrap=True)
            )
        else:
            values = {name: evaluate(value, parameters, state) for name, value in effect["parameters"].items()}
            events.append(
                {
                    "index": len(events),
                    "step": step_index,
                    "kind": effect["kind"],
                    "name": effect["name"],
                    "file_offset": pc,
                    "stream": scene,
                    "parameters": snapshot(values),
                    "unknown_parameters": [name for name, value in values.items() if value is UNKNOWN],
                    "state_before": snapshot(state),
                    "state_after": snapshot(state),
                }
            )


def _valid_target(target: object, page_tokens: Mapping[int, Token]) -> bool:
    return type(target) is int and target in page_tokens and page_tokens[target].kind != "unknown"


def _build_step_event(
    adapter: SpecAdapter,
    token: Token,
    flow_kind: str,
    parameters: Mapping[str, Any],
    state: dict[str, Any],
    events_count: int,
    steps: int,
    pc: int,
    scene: str,
    return_pages: list[str],
    stack: list[int],
) -> dict[str, Any]:
    event: dict[str, Any] = {
        "index": events_count,
        "step": steps,
        "kind": _event_kind(token, flow_kind),
        "name": token.name,
        "record_id": token.metadata["id"],
        "file_offset": pc,
        "opcode_hex": token.metadata["opcode"],
        "parameters": dict(parameters),
        "state_before": snapshot(state),
    }
    if token.kind == "text":
        event["text"] = token.text
        text_operand = adapter.rules[token.name]["text"].get("operand")
        event["parameters"] = {name: value for name, value in parameters.items() if name != text_operand}
    event["stream"] = scene
    if isinstance(state, _ObservedState):
        state.reads, state.writes = [], []
        event.update(reads=state.reads, writes=state.writes, return_stack=list(zip(return_pages, stack, strict=True)))
    return event


def _resolve_flow_transfer(
    adapter: SpecAdapter,
    token: Token,
    flow: dict[str, Any],
    parameters: Mapping[str, Any],
    state: dict[str, Any],
    streams: Mapping[str, Mapping[int, Token]],
    destinations: Mapping[str, str],
    scene: str,
    following: int,
    stack: list[int],
    return_pages: list[str],
    max_call_depth: int,
    event: dict[str, Any],
) -> tuple[str | None, str, int]:
    kind = flow["type"]
    if kind == "halt":
        return "halted", scene, following
    if kind == "return":
        if not stack:
            return "stack_underflow", scene, following
        return None, return_pages.pop(), stack.pop()
    if kind not in ("jump", "branch", "call"):
        return None, scene, following
    condition = evaluate(flow["condition"], parameters, state) if kind == "branch" else True
    if condition is UNKNOWN:
        event["taken"] = None
        return "needs_input", scene, following
    taken = truth(condition)
    event["taken"] = taken
    if not taken:
        return None, scene, following
    target = flow_target(adapter, token, flow, state)
    if target is UNKNOWN:
        return "needs_input", scene, following
    event["target"] = target
    destination = destinations.get(token.metadata["id"], scene)
    event["target_stream"] = destination
    if not _valid_target(target, streams[destination]):
        return "invalid_target", scene, following
    if kind == "call":
        if not _valid_target(following, streams[scene]):
            return "invalid_return_address", scene, following
        if len(stack) >= max_call_depth:
            return "call_depth_limit", scene, following
        stack.append(following)
        return_pages.append(scene)
    return None, destination, target


def _execute(
    program: _Program,
    entry: int,
    initial_state: dict[str, Any] | None,
    max_steps: int,
    max_call_depth: int,
    observe_access: bool,
) -> dict[str, Any]:
    adapter = program.adapter
    integer(max_steps, 1, 1000000, "max_steps")
    integer(max_call_depth, 1, 4096, "max_call_depth")
    integer(entry, 0, (1 << 63) - 1, "entry")
    declarations = adapter.spec.data["state"]
    overrides = {} if initial_state is None else initial_state
    require(
        isinstance(overrides, dict) and overrides.keys() <= declarations.keys(), "initial state has unknown variables"
    )
    state = {name: value.get("initial", UNKNOWN) for name, value in declarations.items()}
    for name, value in overrides.items():
        state[name] = state_value(value, declarations[name])
    starting = snapshot(state)
    if observe_access:
        state = _ObservedState(state)
    scene = adapter.stream_id
    streams, destinations = program.streams, program.destinations
    by_offset = streams[scene]
    return_pages: list[str] = []
    events: list[dict[str, Any]] = []
    stack: list[int] = []
    problems: list[dict[str, Any]] = []
    pc, steps, status = entry, 0, "step_limit"

    while steps < max_steps:
        token = by_offset.get(pc)
        if token is None:
            status = "invalid_target"
            break
        if token.kind == "unknown":
            status = "unknown_opcode"
            break
        semantics = adapter.rules[token.name]["semantics"]
        if semantics is None or semantics["flow"]["type"] == "unresolved":
            status = "unresolved_semantics"
            if semantics is not None:
                problems.append({"offset": pc, "reason": semantics["flow"]["reason"]})
            break
        flow = semantics["flow"]
        parameters = token.metadata["parameters"]
        event = _build_step_event(
            adapter,
            token,
            flow["type"],
            parameters,
            state,
            len(events),
            steps,
            pc,
            scene,
            return_pages,
            stack,
        )
        events.append(event)
        steps += 1
        following = token.offset + token.length
        try:
            _apply_effects(semantics["effects"], parameters, state, declarations, events, steps - 1, pc, scene)
            event["state_after"] = snapshot(state)
            event["unknown_state"] = [name for name, value in state.items() if value is UNKNOWN]
            stop_status, next_scene, following = _resolve_flow_transfer(
                adapter,
                token,
                flow,
                parameters,
                state,
                streams,
                destinations,
                scene,
                following,
                stack,
                return_pages,
                max_call_depth,
                event,
            )
            if stop_status is not None:
                status = stop_status
                break
            scene = next_scene
            by_offset = streams[scene]
            if not _valid_target(following, by_offset):
                status = "unknown_opcode" if following in by_offset else "invalid_target"
                problems.append({"offset": pc, "target": following})
                break
            pc = following
        except (AdapterError, TypeError, ValueError, OverflowError) as error:
            status = "evaluation_error"
            event["state_after"] = snapshot(state)
            problems.append({"offset": pc, "error": str(error)})
            break
    if status != "halted":
        problems.append({"offset": pc, "kind": status})
    return {
        "format": "pc98-engine-event-trace-v1",
        "scene": adapter.stream_id,
        "execution": "offline-static-model",
        "ok": status == "halted",
        "complete": status == "halted",
        "status": status,
        "entry": entry,
        "pc": pc,
        "steps": steps,
        "max_steps": max_steps,
        "max_call_depth": max_call_depth,
        "initial_state": starting,
        "state": snapshot(state),
        "unknown_state": [name for name, value in state.items() if value is UNKNOWN],
        "call_stack": stack,
        "return_streams": return_pages,
        "stream": scene,
        "events": events,
        "problems": problems,
        "model_complete": program.complete,
    }
