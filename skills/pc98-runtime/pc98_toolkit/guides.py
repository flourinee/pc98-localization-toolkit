# SPDX-License-Identifier: GPL-2.0-only
"""Collect witnessed conditions, target-specific flow and progress as escaped offline HTML."""

from __future__ import annotations

from html import escape
import json
from typing import Any

from .relocation import Pointer
from .static_op_spec import require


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
    for i, g in enumerate(goals):
        parts.append(f'<article id="g{i}"><h2>{escape(g["title"])}</h2>')
        if save is not None and "progress" in g:
            requirements = g["progress"]
            require(bool(requirements), "empty progress conditions")
            passed = [Pointer(**p["field"]).address(save) == p["equals"] for p in requirements]
            parts.append("<p>" + ("存档符合" if all(passed) else "存档未满足") + "</p>")
        found = False
        for r in routes["routes"]:
            decisions: list[tuple[str, bool | None]] = []
            for event in r["events"]:
                if event.get("record_id") == g["id"]:
                    found = True
                    info = {
                        "initial": r["initial"],
                        "decisions": decisions,
                        "state": event["state_before"],
                        "status": r["status"],
                        "step": event["step"],
                    }
                    parts.append(
                        "<details><summary>已观察到的入口条件</summary><code>"
                        + escape(json.dumps(info, ensure_ascii=False))
                        + "</code></details>"
                    )
                    break
                if "taken" in event:
                    decisions.append((event["record_id"], event["taken"]))
        if not found:
            parts.append("<p>尚未观察到</p>")
        for key in g.get("related", []):
            j = ids.index(key)
            parts.append(f'<a href="#g{j}">{escape(goals[j]["title"])}</a>')
        parts.append("</article>")
    return "".join(parts) + "</html>"


def speakers(rows: list[dict[str, Any]], rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flag explicit wording conflicts within the relevant character, addressee and scene."""
    issues = []
    for row in rows:
        for rule in rules:
            if any(row.get(k) != v for k, v in rule["when"].items()):
                continue
            if rule["source"] not in row["original_text"]:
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
