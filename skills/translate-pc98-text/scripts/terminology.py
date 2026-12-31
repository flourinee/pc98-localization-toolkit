#!/usr/bin/env python3
"""Validate scoped terminology and report contextual candidates without editing prose."""

import json
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "pc98-runtime"))
from pc98_options import ConfiguredParser, configured_args
from pc98_toolkit.io import CLI_ERRORS
from pc98_toolkit.text_manifest import atomic_json, effective_records, load, read_json


def validate_terms(data):
    if not isinstance(data, dict) or data.get("format") != "pc98-terminology-v1" or not data.get("version"):
        raise ValueError("terminology requires format and nonempty version")
    if not isinstance(data.get("terms"), list):
        raise ValueError("terms must be a list")
    seen = set()
    for term in data["terms"]:
        if not term.get("id") or term["id"] in seen:
            raise ValueError("duplicate/missing term ID")
        seen.add(term["id"])
        if not term.get("source"):
            raise ValueError("term requires source")
        if term.get("status") not in ("approved", "pending", "retired"):
            raise ValueError("term status must be approved, pending or retired")
        if term.get("form", "any") not in ("any", "full", "short"):
            raise ValueError("form must be any, full or short")
        if term["status"] == "approved" and not term.get("approved_translation"):
            raise ValueError("approved term requires approved_translation")
        scope = term.get("scope", {})
        if not isinstance(scope, dict) or set(scope) - {"scenes", "speakers", "ids"}:
            raise ValueError("scope supports scenes, speakers and ids")
        ids = set()
        for exception in term.get("exceptions", []):
            if not exception.get("id") or exception["id"] in ids or not exception.get("reason"):
                raise ValueError("exception requires unique id and reason")
            ids.add(exception["id"])
    return data


def scope_matches(term, record):
    scope = term.get("scope", {})
    return all(
        not scope.get(key) or record.get(field) in scope[key]
        for key, field in (("ids", "id"), ("scenes", "scene"), ("speakers", "speaker"))
    )


def scopes_overlap(a, b):
    return all(not a.get(k) or not b.get(k) or bool(set(a[k]) & set(b[k])) for k in ("ids", "scenes", "speakers"))


def _matcher(index):
    """Aho-Corasick over literal Unicode strings. Report every overlapping term once."""
    edges: list[dict[str, int]] = [{}]
    hits: list[set[int]] = [set()]
    for word, positions in index.items():
        state = 0
        for ch in word:
            if ch not in edges[state]:
                edges[state][ch] = len(edges)
                edges.append({})
                hits.append(set())
            state = edges[state][ch]
        hits[state].update(positions)

    fallback = [0] * len(edges)

    def advance(state, ch):
        while state and ch not in edges[state]:
            state = fallback[state]
        return edges[state].get(ch, 0)

    queue = deque(edges[0].values())
    while queue:
        state = queue.popleft()
        for ch, child in edges[state].items():
            fallback[child] = advance(fallback[state], ch)
            hits[child].update(hits[fallback[child]])
            queue.append(child)

    def match(text):
        found = hits[0].copy()
        state = 0
        for ch in text:
            state = advance(state, ch)
            found.update(hits[state])
        return sorted(found)

    return match


def audit_terms(data, records):
    validate_terms(data)
    terms = [t for t in data["terms"] if t["status"] != "retired"]
    conflicts, findings = [], []
    spellings = [{t["source"], *t.get("aliases", [])} for t in terms]
    index: dict[str, list[int]] = {}
    for i, names in enumerate(spellings):
        for name in names:
            index.setdefault(name, []).append(i)
    match = _matcher(index)
    for i, left in enumerate(terms):
        for j in sorted({j for name in spellings[i] for j in index[name] if j > i}):
            right = terms[j]
            forms = (left.get("form", "any"), right.get("form", "any"))
            aliases = spellings[i] & spellings[j]
            if (
                aliases
                and left["status"] == right["status"] == "approved"
                and left["approved_translation"] != right["approved_translation"]
                and ("any" in forms or forms[0] == forms[1])
                and scopes_overlap(left.get("scope", {}), right.get("scope", {}))
            ):
                conflicts.append(
                    {
                        "terms": [left["id"], right["id"]],
                        "sources": sorted(aliases),
                        "kind": "overlapping_approved_targets",
                    }
                )
    for record in records:
        if record.get("scope", "editable") != "editable":
            continue
        for i in match(record["original_text"]):
            term = terms[i]
            if not scope_matches(term, record):
                continue
            form = term.get("form", "any")
            if form != "any" and record.get("name_form") != form:
                if not record.get("name_form"):
                    findings.append({"id": record["id"], "term_id": term["id"], "kind": "unresolved_name_form"})
                continue
            exception = next((e for e in term.get("exceptions", []) if e["id"] == record["id"]), None)
            if exception is not None and "approved_translation" not in exception:
                continue
            target = (
                exception.get("approved_translation") if exception is not None else term.get("approved_translation", "")
            )
            kind = "unapproved_term" if term["status"] != "approved" else "missing_approved_term"
            if term["status"] != "approved" or target not in record["effective_text"]:
                findings.append({"id": record["id"], "term_id": term["id"], "kind": kind, "expected": target})
    return {
        "format": "pc98-terminology-report-v1",
        "version": data["version"],
        "integrity_ok": not conflicts,
        "conflicts": conflicts,
        "review_candidates": findings,
        "ok": not conflicts and not findings,
    }


def main():
    p = ConfiguredParser(description=__doc__)
    p.add_argument("--terminology", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--overrides", type=Path, action="append", default=[])
    p.add_argument("--report", type=Path, required=True)
    a = configured_args(p, "translate-pc98-text", "terminology.py")
    try:
        if a.report.resolve() in {x.resolve() for x in [a.terminology, a.manifest] + a.overrides}:
            raise ValueError("report must differ from inputs")
        report = audit_terms(read_json(a.terminology), effective_records(load(a.manifest), a.overrides))
        atomic_json(a.report, report)
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report["ok"] else 1
    except CLI_ERRORS as e:
        p.error(str(e))


if __name__ == "__main__":
    raise SystemExit(main())
