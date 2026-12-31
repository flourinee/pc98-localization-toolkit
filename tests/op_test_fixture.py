# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic test-only byte grammar: 01 begin, Unicode text, 00 end; never a game decoder."""

from pathlib import Path

from pc98_toolkit.engine_adapter import EngineAdapter, Token


class FixtureAdapter(EngineAdapter):
    adapter_id = "test-utf8-v1"

    def __init__(self, encoding, prefix):
        self.encoding, self.prefix = encoding, prefix

    def decode_next(self, data, offset, state):
        if data[offset] in (0, 1):
            name, suffix = ("begin", "start") if data[offset] == 1 else ("end", "end")
            return Token(
                "control", offset, 1, data[offset : offset + 1], name=name, metadata={"id": self.prefix + ":" + suffix}
            )
        end = offset
        while end < len(data) and data[end] not in (0, 1):
            end += 1
        return Token(
            "text",
            offset,
            end - offset,
            data[offset:end],
            text=data[offset:end].decode(self.encoding),
            codec=self.encoding,
            metadata={"id": self.prefix + ":text"},
        )

    def encode_text(self, text, token):
        return text.encode(self.encoding)


def create_adapter(profile, file_entry):
    return FixtureAdapter(profile["encoding"], Path(file_entry["file"]).stem.lower())
