# SPDX-License-Identifier: GPL-2.0-only
"""Bind configuration to argparse declarations while leaving command selection to argparse."""
from __future__ import annotations

import argparse
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from threading import RLock
from typing import Any


class ConfiguredParser(argparse.ArgumentParser):
    """Keep the public Action objects returned during parser construction."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.declared_actions: list[argparse.Action] = []
        super().__init__(*args, **kwargs)

    def add_argument(self, *args: Any, **kwargs: Any) -> argparse.Action:
        action = super().add_argument(*args, **kwargs)
        self.declared_actions.append(action)
        return action

    def add_subparsers(self, **kwargs: Any) -> Any:
        commands = super().add_subparsers(**kwargs)
        self.declared_actions.append(commands)
        return commands


def _declarations(parser: argparse.ArgumentParser) -> Sequence[argparse.Action]:
    if isinstance(parser, ConfiguredParser):
        return parser.declared_actions
    # External v1 callers can supply an already constructed vanilla parser.
    # argparse has no public iterator for previously registered actions.
    return parser._actions


def _actions_by_command(
    parser: argparse.ArgumentParser, command: str | None = None,
) -> Iterator[tuple[str | None, argparse.Action]]:
    for action in _declarations(parser):
        yield command, action
        if action.nargs == argparse.PARSER and isinstance(action.choices, dict):
            for name, child in action.choices.items():
                yield from _actions_by_command(child, command or name)


_UNBOUND = object()


def _default(action: argparse.Action, tool: Mapping[str, Any], entry: Mapping[str, Any]) -> Any:
    key = tool.get("arguments", {}).get(action.dest)
    if key is not None:
        return entry["options"][key]
    context = tool.get("context", {}).get(action.dest)
    if context in entry.get("context", {}):
        return entry["context"][context]["path"]
    return _UNBOUND


_parse_lock = RLock()
_ListDefault = tuple[str | None, argparse.Action, list[Any], bool]


@contextmanager
def _defaults_for_parse(
    parser: argparse.ArgumentParser,
    script: str,
    tools: Mapping[str, dict[str, Any]],
    entry: Mapping[str, Any],
) -> Iterator[tuple[str, list[_ListDefault]]]:
    base = tools.get(script, {})
    command_dest = "command"
    saved: list[tuple[argparse.Action, Any, bool]] = []
    lists: list[_ListDefault] = []
    try:
        for command, action in _actions_by_command(parser):
            if action.nargs == argparse.PARSER:
                if command is None:
                    command_dest = action.dest
                continue
            tool = tools.get(f"{script}:{command}", base) if command is not None else base
            value = _default(action, tool, entry)
            bound = value is not _UNBOUND
            if not bound:
                value = action.default
                if not isinstance(value, list):
                    continue
            saved.append((action, action.default, action.required))
            if bound and value is not None:
                action.required = False
            if isinstance(value, list):
                # Let an explicit append start empty, even with set_defaults().
                lists.append((command, action, value, bound))
                action.default = None
            else:
                action.default = value
        yield command_dest, lists
    finally:
        for action, default, required in reversed(saved):
            action.default, action.required = default, required


def parse_bound(
    parser: argparse.ArgumentParser,
    argv: Sequence[str],
    script: str,
    tools: Mapping[str, dict[str, Any]],
    entry: Mapping[str, Any],
) -> tuple[argparse.Namespace, dict[str, Any]]:
    """Temporarily provide typed defaults, including required context paths and repeatable flags."""
    with _parse_lock, _defaults_for_parse(parser, script, tools, entry) as (dest, lists):
        result = parser.parse_args(argv)
        selected = getattr(result, dest, None)
        for command, action, values, bound in lists:
            if command in (None, selected) and getattr(result, action.dest, None) is None:
                convert = action.type
                items = [convert(v) for v in values] if bound and callable(convert) else list(values)
                setattr(result, action.dest, items)
        return result, tools.get(f"{script}:{selected}", tools.get(script, {}))
