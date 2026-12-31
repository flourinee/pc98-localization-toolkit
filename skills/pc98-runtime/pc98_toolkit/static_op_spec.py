# SPDX-License-Identifier: GPL-2.0-only
"""Validated, evidence-bound opcode specifications; no executable expressions."""

from __future__ import annotations

import codecs
import copy
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

from .errors import AdapterError
from .errors import require as require
from .io import digest, sha256_file

FORMAT = "pc98-static-op-spec-v1"
INTEGER_TYPES: dict[str, tuple[int, Literal["little", "big"], bool]] = {
    f"{sign}{bits}{order if bits > 8 else ''}": (bits // 8, "little" if order == "le" else "big", sign == "i")
    for sign in ("u", "i")
    for bits in (8, 16, 32)
    for order in ("le", "be")
}
OPERATIONS = {
    name: 2
    for name in (
        "add",
        "sub",
        "mul",
        "div",
        "mod",
        "bit_and",
        "bit_or",
        "bit_xor",
        "shl",
        "shr",
        "eq",
        "ne",
        "lt",
        "le",
        "gt",
        "ge",
        "and",
        "or",
    )
}
OPERATIONS.update(neg=1, bit_not=1, **{"not": 1})


def fields(value: Any, required: set[str], optional: set[str], where: str) -> None:
    require(isinstance(value, dict), f"{where}: expected an object")
    require(required <= value.keys(), f"{where}: missing fields {sorted(required - value.keys())}")
    require(
        value.keys() <= required | optional, f"{where}: unknown fields {sorted(value.keys() - required - optional)}"
    )


def name(value: Any, where: str) -> None:
    require(
        isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value)),
        f"{where}: expected an identifier",
    )


def integer(value: Any, low: int, high: int, where: str) -> None:
    require(type(value) is int and low <= value <= high, f"{where}: integer outside {low}..{high}")


def hex_bytes(value: Any, where: str) -> bytes:
    require(
        isinstance(value, str) and bool(value) and len(value) % 2 == 0 and bool(re.fullmatch(r"[0-9a-fA-F]+", value)),
        f"{where}: expected nonempty, even-length hex",
    )
    return bytes.fromhex(value)


def ranges(value: Any, where: str) -> None:
    require(isinstance(value, list) and bool(value), f"{where}: expected byte ranges")
    for pair in value:
        require(isinstance(pair, list) and len(pair) == 2, f"{where}: expected [first,last]")
        integer(pair[0], 0, 255, where)
        integer(pair[1], pair[0], 255, where)


def encoding(value: Any) -> None:
    require(isinstance(value, str) and bool(value), "encoding must be a codec name")
    try:
        "".encode(value)
        b"".decode(value)
        codecs.lookup(value)
    except (LookupError, TypeError) as error:
        raise AdapterError(f"unsupported text encoding: {value}") from error


def expression(value: Any, params: set[str], variables: set[str], depth: int = 0) -> None:
    require(depth <= 32, "expression nesting exceeds 32")
    if type(value) in (int, bool, str):
        if type(value) is int:
            integer(value, -(1 << 63), (1 << 64) - 1, "expression constant")
        return
    require(isinstance(value, dict), "expression must be a scalar or a structured expression")
    if set(value) == {"table", "index"}:
        table = value["table"]
        require(isinstance(table, list) and 1 <= len(table) <= 4096, "expected 1..4096 lookup constants")
        require(
            type(table[0]) in (int, bool, str) and all(type(v) is type(table[0]) for v in table),
            "lookup requires homogeneous scalar constants",
        )
        for constant in table:
            expression(constant, params, variables, depth + 1)
        expression(value["index"], params, variables, depth + 1)
    elif set(value) == {"param"}:
        require(isinstance(value["param"], str) and value["param"] in params, "unknown expression parameter")
    elif set(value) == {"var"}:
        require(isinstance(value["var"], str) and value["var"] in variables, "unknown state variable")
    else:
        fields(value, {"op", "args"}, set(), "expression")
        require(isinstance(value["op"], str) and value["op"] in OPERATIONS, "unsupported expression operation")
        require(
            isinstance(value["args"], list) and len(value["args"]) == OPERATIONS[value["op"]],
            "wrong expression argument count",
        )
        for arg in value["args"]:
            expression(arg, params, variables, depth + 1)


def state_value(value: Any, declaration: dict[str, Any], *, wrap: bool = False) -> Any:
    kind = declaration["type"]
    if kind == "int":
        require(type(value) is int, "integer state requires an integer")
        bits, signed = declaration["bits"], declaration["signed"]
        if wrap:
            value %= 1 << bits
            if signed and value >= 1 << (bits - 1):
                value -= 1 << bits
        integer(value, -(1 << (bits - 1)) if signed else 0, (1 << (bits - int(signed))) - 1, "state value")
    else:
        require(type(value) is (bool if kind == "bool" else str), f"state requires {kind}")
    return value


def _validate_evidence_and_state(source: dict[str, Any]) -> tuple[set[str], set[str]]:
    require(isinstance(source["evidence"], list) and bool(source["evidence"]), "spec requires source evidence")
    evidence_ids: set[str] = set()
    for entry in source["evidence"]:
        fields(entry, {"id", "path", "sha256", "location"}, set(), "evidence")
        for key in ("id", "path", "location"):
            require(isinstance(entry[key], str) and bool(entry[key].strip()), f"evidence requires {key}")
        require(entry["id"] not in evidence_ids, "duplicate evidence ID")
        evidence_ids.add(entry["id"])
        require(
            isinstance(entry["sha256"], str) and bool(re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])),
            "evidence requires lowercase SHA-256",
        )
    require(isinstance(source["state"], dict), "state must map names to declarations")
    variables = set(source["state"])
    for key, declaration in source["state"].items():
        name(key, "state")
        fields(declaration, {"type"}, {"bits", "signed", "initial"}, "state declaration")
        require(declaration["type"] in ("int", "bool", "str"), "unsupported state type")
        if declaration["type"] == "int":
            require(
                declaration.get("bits") in (8, 16, 32, 64) and type(declaration.get("bits")) is int,
                "integer state requires bits: 8,16,32,64",
            )
            require(type(declaration.get("signed")) is bool, "integer state requires signed")
        else:
            require(not ({"bits", "signed"} & declaration.keys()), "bits/signed only apply to integers")
        if "initial" in declaration:
            state_value(declaration["initial"], declaration)
    return evidence_ids, variables


def _validate_operands(operands: Any, default_encoding: str) -> tuple[set[str], set[str]]:
    require(isinstance(operands, list), "operands must be ordered")
    params: set[str] = set()
    integer_params: set[str] = set()
    target_params: set[str] = set()
    for operand in operands:
        fields(operand, {"name", "type"}, {"length", "encoding", "terminator_hex", "target"}, "operand")
        key, kind = operand["name"], operand["type"]
        name(key, "operand")
        require(key not in params, "duplicate operand name")
        require(
            isinstance(kind, str) and kind in (*INTEGER_TYPES, "bytes", "string", "cstring"),
            "unsupported operand type",
        )
        if kind in INTEGER_TYPES:
            require(not ({"length", "encoding", "terminator_hex"} & operand.keys()), "invalid integer fields")
            integer_params.add(key)
        else:
            require("target" not in operand, "targets require integer operands")
            if kind == "cstring":
                hex_bytes(operand.get("terminator_hex"), "string terminator")
                require("length" not in operand, "cstring cannot also have length")
            else:
                require("terminator_hex" not in operand, "terminator only applies to cstring")
                length = operand.get("length")
                if isinstance(length, dict):
                    require(
                        set(length) == {"param"}
                        and isinstance(length["param"], str)
                        and length["param"] in integer_params,
                        "length must name an earlier integer operand",
                    )
                else:
                    integer(length, 0, (1 << 31) - 1, "operand length")
            if kind == "bytes":
                require("encoding" not in operand, "bytes operand cannot have encoding")
            else:
                encoding(operand.get("encoding", default_encoding))
        if "target" in operand:
            target = operand["target"]
            fields(target, {"base"}, {"addend"}, "target")
            require(target["base"] in ("file", "instruction", "next"), "unsupported target base")
            integer(target.get("addend", 0), -(1 << 31), (1 << 31) - 1, "target addend")
            target_params.add(key)
        params.add(key)
    return params, target_params


def _validate_text_rule(
    rule: dict[str, Any], match: dict[str, Any], default_encoding: str, runs: dict[str, str]
) -> None:
    if rule["kind"] != "text":
        require("text" not in rule, "only text rules can decode translatable text")
        return
    raw_text = rule.get("text")
    require(isinstance(raw_text, dict), "text rule requires text decoding")
    text = cast(dict[str, Any], raw_text)
    if "operand" in text:
        fields(text, {"operand"}, set(), "text operand")
        require(
            any(p["name"] == text["operand"] and p["type"] in ("string", "cstring") for p in rule["operands"]),
            "text must name a string operand",
        )
        return
    fields(text, {"length"}, {"encoding", "trail_ranges", "run"}, "text unit")
    integer(text["length"], 1, 4, "text unit length")
    require(not rule["operands"], "text units cannot also have operands")
    require(
        "hex" not in match or len(bytes.fromhex(match["hex"])) <= text["length"],
        "text unit is shorter than its match",
    )
    encoding(text.get("encoding", default_encoding))
    if "run" in text:
        group = text["run"]
        name(group, "text run")
        codec = codecs.lookup(text.get("encoding", default_encoding)).name
        require(runs.setdefault(group, codec) == codec, "text run mixes encodings")
        require(
            rule["semantics"] == {"effects": [], "flow": {"type": "next"}},
            "text run requires next flow without per-unit effects",
        )
    if "trail_ranges" in text:
        ranges(text["trail_ranges"], "text trail ranges")


def _validate_semantics(rule: dict[str, Any], params: set[str], target_params: set[str], variables: set[str]) -> None:
    semantics = rule["semantics"]
    if semantics is None:
        return  # Explicitly unresolved; decoding is still useful.
    fields(semantics, {"effects", "flow"}, set(), "semantics")
    require(isinstance(semantics["effects"], list), "effects must be ordered")
    for effect in semantics["effects"]:
        require(isinstance(effect, dict), "effect requires an object")
        if effect.get("type") == "set":
            fields(effect, {"type", "var", "value"}, set(), "set effect")
            require(isinstance(effect["var"], str) and effect["var"] in variables, "set requires a declared variable")
            expression(effect["value"], params, variables)
        elif effect.get("type") == "emit":
            fields(effect, {"type", "kind", "name", "parameters"}, set(), "emit effect")
            for key in ("kind", "name"):
                require(isinstance(effect[key], str) and bool(effect[key]), "emit requires kind/name")
            require(isinstance(effect["parameters"], dict), "event parameters must be an object")
            for expr in effect["parameters"].values():
                expression(expr, params, variables)
        else:
            raise AdapterError("unsupported effect type")
    flow = semantics["flow"]
    fields(flow, {"type"}, {"target", "condition", "reason"}, "flow")
    kind = flow["type"]
    require(kind in ("next", "jump", "branch", "call", "return", "halt", "unresolved"), "unsupported flow")
    expected = {"type"}
    if kind in ("jump", "branch", "call"):
        expected.add("target")
        target = flow.get("target")
        if isinstance(target, str):
            require(target in target_params, "flow target must name an operand with a target base")
        else:
            expression(target, params, variables)
    if kind == "branch":
        expected.add("condition")
        expression(flow.get("condition"), params, variables)
    if kind == "unresolved":
        expected.add("reason")
        require(isinstance(flow.get("reason"), str) and bool(flow["reason"]), "unresolved flow requires reason")
    require(set(flow) == expected, "flow has missing or inapplicable fields")
    if rule["kind"] == "text":
        require(kind == "next", "text records require next flow; expose control flow as separate control records")


def validate_spec(source: Any) -> dict[str, Any]:
    """Reject ambiguous/misspelled semantics before generating an adapter."""
    fields(source, {"format", "adapter_id", "encoding", "evidence", "state", "rules"}, {"description"}, "OP spec")
    require(source["format"] == FORMAT, f"expected {FORMAT}")
    require(isinstance(source["adapter_id"], str) and bool(source["adapter_id"].strip()), "missing adapter_id")
    encoding(source["encoding"])
    evidence_ids, variables = _validate_evidence_and_state(source)
    require(isinstance(source["rules"], list) and bool(source["rules"]), "spec requires ordered rules")
    names: set[str] = set()
    matches: set[bytes] = set()
    runs: dict[str, str] = {}
    for rule in source["rules"]:
        fields(rule, {"name", "kind", "match", "operands", "semantics", "evidence"}, {"text"}, "rule")
        name(rule["name"], "rule")
        require(rule["name"] != "unknown", "unknown is reserved for undecoded bytes")
        require(rule["name"] not in names, "duplicate rule name")
        names.add(rule["name"])
        require(rule["kind"] in ("text", "control", "expression", "literal"), "unsupported token kind")
        require(
            isinstance(rule["evidence"], list)
            and bool(rule["evidence"])
            and all(isinstance(item, str) and item in evidence_ids for item in rule["evidence"]),
            "every rule requires known evidence IDs",
        )
        match = rule["match"]
        require(isinstance(match, dict) and set(match) in ({"hex"}, {"ranges"}), "match requires hex or ranges")
        if "hex" in match:
            prefix = hex_bytes(match["hex"], "opcode")
            require(prefix not in matches, "duplicate opcode match")
            matches.add(prefix)
        else:
            ranges(match["ranges"], "opcode ranges")
        params, target_params = _validate_operands(rule["operands"], source["encoding"])
        _validate_text_rule(rule, match, source["encoding"], runs)
        _validate_semantics(rule, params, target_params, variables)
    if runs:
        require(not runs.keys() & (names | {"unknown"}), "text run collides with rule name")
        for rule in source["rules"]:
            flow = (rule["semantics"] or {}).get("flow", {})
            require(
                type(flow.get("target", "")) in (int, str), "text runs cannot infer computed control-flow boundaries"
            )
    return copy.deepcopy(cast(dict[str, Any], source))


@dataclass(frozen=True)
class LoadedSpec:
    data: dict[str, Any]
    path: Path
    inputs: tuple[dict[str, str], ...]

    @property
    def semantics_complete(self) -> bool:
        return all(
            rule["semantics"] is not None and rule["semantics"]["flow"]["type"] != "unresolved"
            for rule in self.data["rules"]
        )


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise AdapterError("duplicate JSON field in OP specification")
    return result


def load_spec(path: str | Path) -> LoadedSpec:
    path = Path(path).resolve()
    raw = path.read_bytes()
    data = validate_spec(json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_unique_fields))
    inputs = [{"role": "op_spec", "path": str(path), "sha256": digest(raw)}]
    for entry in data["evidence"]:
        target = (path.parent / entry["path"]).resolve()
        require(sha256_file(target) == entry["sha256"], "evidence fingerprint differs: " + entry["id"])
        inputs.append(
            {
                "role": "op_evidence",
                "path": str(target),
                "sha256": entry["sha256"],
                "id": entry["id"],
                "location": entry["location"],
            }
        )
    return LoadedSpec(data, path, tuple(inputs))
