# SPDX-License-Identifier: GPL-2.0-only
"""An invented UTF-8 fixture format, not a decoder for any actual game."""

import struct

from pc98_toolkit.engine_adapter import EngineAdapter, Reference, Token
from pc98_toolkit.errors import AdapterError

MAGIC = b"PX98"


class SyntheticAdapter(EngineAdapter):
    adapter_id = "synthetic-px98-utf8-v1"

    def decode_next(self, data, offset, state):
        if offset == 0:
            if len(data) < 7 or data[:4] != MAGIC:
                raise AdapterError("bad synthetic header")
            return Token("control", 0, 6, data[:6], name="end_reference", metadata={"id": "header"})
        opcode = data[offset]
        if opcode == 0:
            return Token("control", offset, 1, data[offset : offset + 1], name="end", metadata={"id": "end"})
        if opcode == 0x10:
            if offset + 2 > len(data):
                raise AdapterError("truncated wait")
            index = state.get("wait_index", 0) + 1
            state["wait_index"] = index
            return Token(
                "control",
                offset,
                2,
                data[offset : offset + 2],
                name="wait_frames",
                metadata={"id": f"wait:{index}", "frames": data[offset + 1]},
            )
        if opcode != 1 or offset + 3 > len(data):
            raise AdapterError("unknown/truncated synthetic record")
        size = struct.unpack_from("<H", data, offset + 1)[0]
        end = offset + 3 + size
        if end > len(data):
            raise AdapterError("truncated text")
        text = data[offset + 3 : end].decode("utf-8")
        index = state.get("text_index", 0) + 1
        state["text_index"] = index
        return Token(
            "text", offset, end - offset, data[offset:end], text=text, codec="utf-8", metadata={"id": f"line:{index}"}
        )

    def encode_text(self, text, token):
        if "\0" in text:
            raise AdapterError("NUL is forbidden in this fixture text")
        raw = text.encode("utf-8")
        if len(raw) > 100:
            raise AdapterError("fixture text byte budget exceeded")
        return b"\x01" + struct.pack("<H", len(raw)) + raw

    def finalize(self, original, rebuilt_stream, tokens):
        if len(rebuilt_stream) > 65535:
            raise AdapterError("synthetic 16-bit address overflow")
        result = bytearray(rebuilt_stream)
        struct.pack_into("<H", result, 4, len(result) - 1)
        return bytes(result)

    def references(self, data, *, tokens=None, rebuilt=False):
        target = struct.unpack_from("<H", data, 4)[0]
        target_id = next(
            (
                token.metadata["id"]
                for token in (self.parse(data) if tokens is None else tokens)
                if token.offset == target
            ),
            "invalid",
        )
        return [Reference("header", "end_offset", target_id)]

    def validate_fixup(self, original, rebuilt, before, after, fixup):
        if before.raw[:4] != MAGIC or after.raw[:4] != MAGIC or len(after.raw) != 6:
            raise AdapterError("only the end-reference operand may change")
        if struct.unpack_from("<H", after.raw, 4)[0] != len(rebuilt) - 1 or rebuilt[-1] != 0:
            raise AdapterError("end-reference does not target the final terminator")


def create_adapter(profile, file_entry):
    return SyntheticAdapter()
