# SPDX-License-Identifier: GPL-2.0-only
"""Presentation-only projections. The evaluator and layout audit always consume original text."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .errors import require

TEXT_MODES = ("original", "placeholder", "address")


def _scalars(values: Mapping[str, Any]) -> dict[str, Any]:
    return {key: "<text>" if isinstance(value, str) else value for key, value in values.items()}


def _project_events(events: list[dict[str, Any]], mode: str) -> None:
    for event in events:
        for key in ("parameters", "state_before", "state_after"):
            event[key] = _scalars(event[key])
        if isinstance(event.get("target"), str):
            event["target"] = "<text>"
        if "text" in event:
            del event["text"]
            # For single glyph decoding the opcode can itself be the encoded text.
            del event["opcode_hex"]
            event["text_mode"] = mode
            event["display_text"] = (
                "<text>" if mode == "placeholder" else (f"{event['stream']}@0x{event['file_offset']:X}")
            )


def project_trace(trace: dict[str, Any], mode: str) -> dict[str, Any]:
    """Project an owned single-run report after all VM state changes."""
    require(mode in TEXT_MODES, "unknown trace text mode")
    if mode != "original":
        trace["text_mode"] = mode
        _project_events(trace["events"], mode)
        trace["state"] = _scalars(trace["state"])
        trace["initial_state"] = _scalars(trace["initial_state"])
    return trace


def project_routes(report: dict[str, Any], mode: str) -> dict[str, Any]:
    """Project after computing witnesses and drawing coordinates from the original events."""
    require(mode in TEXT_MODES, "unknown trace text mode")
    if mode == "original":
        return report
    report["text_mode"] = mode
    report["domains"] = {
        name: ["<text>" if isinstance(v, str) else v for v in domain] for name, domain in report["domains"].items()
    }
    for witness in report["witnesses"].values():
        witness["initial"] = _scalars(witness["initial"])
    for route in report["routes"]:
        _project_events(route["events"], mode)
        route["state"] = _scalars(route["state"])
        route["initial"] = _scalars(route["initial"])
        for condition in route["constraints"]:
            condition["state"] = _scalars(condition["state"])
            condition["parameters"] = _scalars(condition["parameters"])
            condition["condition"] = "<expression>"
        layout = route["layout"]
        if "screens" in layout:
            # Keep measured overflow positions but omit recoverable glyph strings.
            layout["screen_count"] = len(layout.pop("screens"))
            for problem in layout["problems"]:
                del problem["char"]
                problem["sample"] = _scalars(problem["sample"])
    return report
