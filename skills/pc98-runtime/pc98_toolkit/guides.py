# SPDX-License-Identifier: GPL-2.0-only
"""Collect witnessed conditions, target-specific flow and progress as escaped offline HTML."""

from __future__ import annotations

import json
from html import escape
from typing import Any

from .errors import require
from .font_codec import is_cjk
from .relocation import Pointer


def guide(routes: dict[str, Any], goals: list[dict[str, Any]], save: bytes | None = None) -> str:
    require(routes["format"] == "pc98-routes-v1", "expected route report")
    ids = [g["id"] for g in goals]
    require(len(set(ids)) == len(ids) and all(i for i in ids), "invalid checkpoints")
    parts = [
        '<!doctype html><html lang="zh"><meta charset="utf-8"><title>路线核对</title>',
        "<style>body{color:#252934;background:#faf9f6;font:16px/1.65 sans-serif;margin:3rem auto;max-width:54rem}"
        "article{padding:0 1rem;border-left:3px solid #247688}a{color:#00695c}code{overflow-wrap:anywhere}</style>",
        "<h1>路线核对</h1><p>以下条件来自给定输入的执行轨迹。未观察到的路径仍需核实。</p>",
        "<nav>",
    ]
    for i, g in enumerate(goals):
        parts.append(f'<a href="#g{i}">{escape(g["title"])}</a> ')
    parts.append("</nav>")
    # Save the decision prefix length, not a copy of every prefix at every step.
    positions = {key: i for i, key in enumerate(ids)}
    visits: dict[str, list[tuple[dict[str, Any], dict[str, Any], list[tuple[str, bool | None]], int]]] = {
        key: [] for key in ids
    }
    for route in routes["routes"]:
        choices: list[tuple[str, bool | None]] = []
        seen: set[str] = set()
        for event in route["events"]:
            identity = event.get("record_id")
            if identity in visits and identity not in seen:
                visits[identity].append((route, event, choices, len(choices)))
                seen.add(identity)
                if len(seen) == len(ids):
                    break
            if "taken" in event:
                choices.append((event["record_id"], event["taken"]))
    for i, g in enumerate(goals):
        parts.append(f'<article id="g{i}"><h2>{escape(g["title"])}</h2>')
        if save is not None and "progress" in g:
            requirements = g["progress"]
            require(bool(requirements), "empty progress conditions")
            passed = [Pointer(**p["field"]).address(save) == p["equals"] for p in requirements]
            parts.append("<p>" + ("存档符合" if all(passed) else "存档未满足") + "</p>")
        groups: dict[str, list[dict[str, Any]]] = {}
        for r, event, decisions, count in visits[g["id"]]:
            summary = {
                "decisions": decisions[:count],
                "conditions": [c["condition"] for c in r.get("constraints", []) if c["step"] < event["step"]],
                "status": r["status"],
                "step": event["step"],
                "return_stack": event.get("return_stack", []),
            }
            key = json.dumps(summary, ensure_ascii=False, sort_keys=True)
            groups.setdefault(key, []).append({"initial": r["initial"], "state": event["state_before"]})
        for conditions, witnesses in groups.items():
            observations = json.dumps(witnesses, ensure_ascii=False, separators=(",", ":"))
            parts.append(
                f"<details><summary>已观察到的入口条件（{len(witnesses)} 组输入）</summary><code>"
                + escape(conditions)
                + "</code><p>初态与到达状态</p><code>"
                + escape(observations)
                + "</code></details>"
            )
        if not groups:
            parts.append("<p>尚未观察到</p>")
        for key in g.get("related", []):
            j = positions[key] if key in positions else ids.index(key)
            parts.append(f'<a href="#g{j}">{escape(goals[j]["title"])}</a>')
        parts.append("</article>")
    return "".join(parts) + "</html>"


def _source_matches(text: str, rule: dict[str, Any]) -> bool:
    term: str = rule["source"]
    mode = rule.get("match", "substring")
    require(
        isinstance(term, str) and bool(term) and mode in ("substring", "exact", "boundary"),
        "invalid speaker source or match mode",
    )
    if mode == "substring":
        return term in text
    if mode == "exact":
        return term == text

    def adjacent(edge: str, char: str) -> bool:
        # Japanese particles can follow kanji directly. Only guard against
        # compounds, not against all Unicode letters as a regex word break would.
        return is_cjk(char) if is_cjk(edge) else char.isalnum() or char == "_"

    start = text.find(term)
    while start >= 0:
        end = start + len(term)
        if not (start and adjacent(term[0], text[start - 1]) or end < len(text) and adjacent(term[-1], text[end])):
            return True
        start = text.find(term, start + 1)
    return False


def speakers(rows: list[dict[str, Any]], rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flag explicit wording conflicts within the relevant character, addressee and scene."""
    issues = []
    for row in rows:
        for rule in rules:
            if any(row.get(k) != v for k, v in rule["when"].items()):
                continue
            if not _source_matches(row["original_text"], rule):
                continue
            final = row["translation_final"]
            if not any(s in final for s in rule["allow"]) or any(s in final for s in rule.get("avoid", [])):
                issues.append(
                    {
                        "id": row["id"],
                        "source": rule["source"],
                        "speaker": row.get("speaker"),
                        "expected": rule["allow"],
                        "actual": final,
                    }
                )
    return issues
