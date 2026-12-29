# SPDX-License-Identifier: GPL-2.0-only
"""Common domain errors, retaining historical ValueError/RuntimeError handling."""


class ToolkitError(ValueError):
    """Invalid toolkit input or an unmet integrity requirement."""


class ManifestError(ToolkitError):
    """Invalid project manifest or completion evidence."""


class AdapterError(ToolkitError, RuntimeError):
    """A parser/rebuilder violated the engine adapter contract."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AdapterError(message)
