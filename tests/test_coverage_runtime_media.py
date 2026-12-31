# SPDX-License-Identifier: GPL-2.0-only
"""Byte-accurate font, graphics and sound edge cases."""

import struct
import wave
from typing import Any
from unittest.mock import Mock, patch

from helpers import RuntimeCase, dump

from pc98_toolkit import font_codec as fc
from pc98_toolkit import font_sources, music
from pc98_toolkit import graphics as gfx
from pc98_toolkit.errors import ToolkitError


class Fonts(RuntimeCase):
    def test_fallback_policies(self):
        self.assertFalse(fc.is_cjk("ab"))
        self.assertTrue(fc.requires_mapping("汉"))
        self.assertTrue(fc.requires_mapping("α", policy="non-ascii"))
        self.assertTrue(fc.requires_mapping("a", policy="all"))
        self.assertFalse(fc.requires_mapping("\n", policy="all"))
        self.assertTrue(fc.requires_mapping("🙂", policy="unencodable"))
        bad_cases = (
            lambda: fc.sjis_codec("unknown-codec"),
            lambda: fc.validate_scalar("aa"),
            lambda: fc.requires_mapping("ab"),
            lambda: fc.requires_mapping("a", policy="unsupported"),
            lambda: fc.jis_to_sjis(0x20, 0x7E),
            lambda: fc.sjis_to_jis(0xF0, 0x40),
            lambda: fc.sjis_to_jis(0xE0, 0x7F),
        )
        for call in bad_cases:
            with self.assertRaises(ValueError):
                call()

    def test_all_jis_rows_and_columns(self):
        for row in range(0x21, 0x7F):
            for column in range(0x21, 0x7F):
                code = fc.jis_to_sjis(row, column)
                self.assertEqual(fc.sjis_to_jis(*code), (row, column))

    def test_mapping_identity_and_replacement(self):
        invalid: dict[str, Any]
        for invalid in (
            {},
            {"entries": []},
            {"entries": [3]},
            {"entries": [{"char": "a"}]},
            {"a": "85ab", "b": "85ab"},
        ):
            with self.assertRaises(fc.MappingError):
                fc.load_map(dump(self.root / "map", invalid))
        mapping = fc.load_map(dump(self.root / "ok", {"entries": [{"character": "汉", "encoded_hex": "85ab"}]}))
        self.assertEqual(fc.decode_mapped_text(b"A\x85\xab", mapping), "A汉")
        units: list[bytes] = []
        self.assertEqual(fc.encode_mapped_text("A汉", mapping, units=units), b"A\x85\xab")
        self.assertEqual(units, [b"A", b"\x85\xab"])
        with self.assertRaisesRegex(fc.MappingError, "unknown encoding"):
            fc.encode_mapped_text("Z", mapping, fallback_encoding="no-codec")
        with self.assertRaisesRegex(fc.MappingError, "cannot be encoded"):
            fc.encode_mapped_text("%", mapping, fallback_encoding="cp864", mapping_policy="non-ascii")
        with self.assertRaises(ValueError):
            fc.decode_mapped_text(b"", mapping, errors="ignore")
        with self.assertRaisesRegex(fc.MappingError, "byte 1"):
            fc.decode_mapped_text(b"A\x81", mapping)
        self.assertEqual(fc.decode_mapped_text(b"A\x81", mapping, errors="replace"), "A\ufffd")

    def test_source_profile_checked_before_distribution(self):
        font = self.root / "glyph"
        font.write_bytes(b"sample")
        src = dict(path=font.name, sha256=font_sources.sha(font), id="tiny", font_size=8, license="test")
        profile = dict(format="pc98-font-sources-v1", sources=[src], default_source="tiny")
        invalid: dict[str, Any]
        for invalid in (
            {"sources": []},
            {"sources": [src, src]},
            {"sources": [dict(src, font_size=0)]},
            {"sources": [dict(src, render_mode="other")]},
            {"default_source": "missing"},
            {"glyph_sources": {"ab": "tiny"}},
            {"sources": [dict(src, sha256="0" * 64)]},
        ):
            with self.assertRaises(ValueError):
                font_sources.load_profile(dump(self.root / "bad", {**profile, **invalid}))
        with self.assertRaisesRegex(ValueError, "distribution"):
            font_sources.load_profile(dump(self.root / "nodist", profile), distribution=True)


class Graphics(RuntimeCase):
    def test_planar_high_bit_padding_and_native_dispatch(self):
        with self.assertRaises(ToolkitError):
            gfx.decode_planar(b"")
        raw = bytearray(4 * 0x8000)
        raw[0], raw[0x8000], raw[0x18000], raw[32000] = 128, 64, 128, 255
        with patch.object(gfx, "resolve", return_value=None):
            self.assertEqual(gfx.decode_planar(raw), b"\x09\x02" + bytes(255998))
        kernel = Mock(return_value=bytes(256000))
        with patch.object(gfx, "resolve", return_value=kernel):
            self.assertEqual(gfx.decode_planar(raw), kernel.return_value)
        kernel.assert_called_once_with(bytes(raw))

    def test_frame_geometry_and_packed_palette(self):
        a = ((1, 2, 3), (4, 5, 6))
        for frame in (
            gfx.Frame(1, 2, b"x", a),
            gfx.Frame(1, 1, b"\0", ((256, 1, 2),)),
            gfx.Frame(1, 1, b"\x02", a),
            gfx.Frame(1, 1, b"\x01", a, 2),
        ):
            with self.assertRaises(ToolkitError):
                frame.validate()
        left = gfx.Frame(1, 1, b"\0", a, 0).validate()
        right = gfx.Frame(1, 1, b"\1", a, 0).validate()
        with self.assertRaisesRegex(ValueError, "geometry"):
            gfx.compare_frames(left, gfx.Frame(2, 1, b"\0\0", a))
        fn = Mock(return_value=[(1, [0, 0, 0, 0])] * 2)
        with patch.object(gfx, "resolve", return_value=fn):
            report = gfx.compare_frames(left, right)
        fn.assert_called_once_with(left.indices, right.indices, 1, 1, [0, 0x040506FF], [0, 0x040506FF])
        self.assertFalse(report["identical"])
        self.assertEqual(report["visible_rgba"]["count"], 1)

    def test_only_managed_previews_are_retired(self):
        preview = self.root / "before.png"
        preview.touch()
        gfx.prepare_output(self.root, False)
        self.assertTrue(preview.exists())
        dump(self.root / "comparison.json", {"run_options": {"previews": True}})
        gfx.prepare_output(self.root, True)
        self.assertTrue(preview.exists())
        gfx.prepare_output(self.root, False)
        self.assertFalse(preview.exists())


class Music(RuntimeCase):
    def test_riff_structure(self):
        def riff(parts):
            return b"RIFF" + struct.pack("<I", len(parts) + 4) + b"WAVE" + parts

        for raw, error in (
            (b"", "container"),
            (riff(b"x"), "header"),
            (riff(b"data\x01\0\0\0"), "truncated WAV"),
            (riff(b""), "missing PCM"),
            (riff(b"smpl\0\0\0\0"), "smpl"),
        ):
            with self.assertRaisesRegex(ValueError, error):
                music._read_loop(raw, 1, 1)

    def test_loop_padding_and_timing_contracts(self):
        one, two = self.root / "a.wav", self.root / "b.wav"
        with wave.open(str(one), "wb") as wav:
            wav.setparams((1, 1, 8000, 0, "NONE", ""))
            wav.writeframes(b"abc")
        with self.assertRaisesRegex(ValueError, "PCM size"):
            music.smooth_repeat(b"abc", music.Loop(0, 2), 1, 2)
        self.assertEqual(music.smooth_repeat(b"abc", music.Loop(0, 2), 1, 1), b"abc")
        with self.assertRaisesRegex(ValueError, "tick budget"):
            music.frame_loop(music.Loop(0, 10_000_001), 8000, [])
        music.write_loop(one, two, music.Loop(1, 3))
        self.assertEqual(music.read_loop(two), music.Loop(1, 3))
        self.assertIsNone(music.audit_loop(one, {"ending": "natural", "loop": None}))
        spec: dict[str, Any] = dict(start=1, end_exclusive=3)
        track = dict(ending="loop", loop=spec, active_channels=["a"])
        report = music.audit_loop(two, track)
        assert report is not None
        self.assertEqual(report["timing"], "unverified")
        spec.update(channel_intro_period_ticks={"a": [1, 2]}, loop_ticks=[1, 3])
        report = music.audit_loop(two, track)
        assert report is not None
        self.assertEqual(report["timing"], "periods")

    def test_invalid_volume_evidence(self):
        event = dict(channel="fm0", level=3, kind="fm", tick=5, software_envelope=False)
        for changes in ([], [dict(event, channel="")], [dict(event, writes=[256])]):
            with self.assertRaises(ValueError):
                music.check_volume(changes)
