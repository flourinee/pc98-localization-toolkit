# SPDX-License-Identifier: GPL-2.0-only
import importlib
import struct
import sysconfig
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from helpers import audio, dump, fixture, make_audio, ne_fixture, options, skill

from common.collector import CharacterCollector
from common.pc98_font import Bmp1Image, FontLayout, FontMap, FontToolError, decode_text, encode_text, verify_bmp
from pc98_toolkit import audit_localization, font_codec, native
from pc98_toolkit.binary import check_int, difference_runs
from pc98_toolkit.errors import ToolkitError
from pc98_toolkit.text_structure import split_text


class AuditRegression(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        layout = FontLayout("test", 9, 1, 1, 1, 1, 1, 0, 0, 0, 0, 33, 33, 33, 33, "cp932")
        self.font = FontMap(layout, (), {"汉": b"\x82\xa0"}, {b"\x82\xa0": "汉"})

    def test_both_auditors_enforce_missing_ideographs_and_reassigned_slots(self):
        tool = skill("build-pc98-text-toolchain", "pc98_text_tool")
        mapped = font_codec.load_map(dump(self.root / "map.json", {"汉": "82a0"}))
        for text in ("日", "あ", "汉"):
            master = fixture(self.root)
            master["files"][0]["records"][1]["translation_final"] = text
            rows = tool.load_rows(dump(self.root / "master.json", master))
            _, issues = tool.audit_rows(rows, "translation_final", mapped, "cp932", [])
            self.assertEqual(bool(issues), text != "汉")
            result = audit_localization.audit_rows(
                [rows[0]["source"]], final_field="translation_final", mapping=mapped, encoding="cp932"
            )
            self.assertEqual(result["ok"], text == "汉")

    def test_multiline_roundtrip_and_unsafe_scalars(self):
        raw = b"\x82\xa0\r\nA\t"
        self.assertEqual(encode_text(decode_text(raw, self.font), self.font), raw)
        with self.assertRaises(FontToolError):
            CharacterCollector("cp932", "cjk").add("A\u200b", "line")

    def test_palette_inversion_and_non_byte_padding(self):
        rendered = Bmp1Image(bytearray(4), 0, 9, 1, 4, 1)
        original = Bmp1Image(bytearray([255, 230, 17, 0]), 0, 9, 1, 4, 0)
        self.assertEqual(verify_bmp(self.font, rendered, original)["changed_pixels"], 0)
        original.data[1] ^= 128
        self.assertEqual(verify_bmp(self.font, rendered, original)["outside_glyph_changes"], 1)
        for width, height, offset in [(-1, 1, 62), (1, 0, 62), (1, 1, 60)]:
            header = bytearray(66)
            header[:2] = b"BM"
            struct.pack_into("<IIiiHH", header, 10, offset, 40, width, height, 1, 1)
            path = self.root / "a.bmp"
            path.write_bytes(header)
            with self.assertRaises(FontToolError):
                Bmp1Image.load(path)

    def test_corrupt_wave_and_bool_limit(self):
        path, track = make_audio(self.root, [12] * 10)
        self.assertEqual(audio.audit_track(dict(track, max_full_scale_samples=False), self.root)["status"], "failed")
        path.write_bytes(b"RIFF\x08\0\0\0WAVE")
        track["sha256"] = audio.sha(path)
        with patch.object(audio.shutil, "which", return_value=None) as which:
            self.assertEqual(audio.audit_track(track, self.root)["status"], "failed")
            which.assert_not_called()

    def test_difference_runs_join_across_page_edges(self):
        for n in (4095, 4096, 8191):
            left = bytes(n) + b"12345"
            right = bytes(n) + b"ab"
            self.assertEqual(
                difference_runs(left, right, 7),
                [dict(offset=n + 7, length=5, original_hex="31 32 33 34 35", candidate_hex="61 62")],
            )
        with self.assertRaises(ToolkitError):
            check_int(True, "number")

    def test_ne_eof_and_mz_secondary_signature(self):
        ne = skill("build-pc98-ne-toolchain", "ne_format")
        sample = bytearray(ne_fixture())
        image = ne.NEImage(sample)
        self.assertEqual(image.table_limit(len(sample)), len(sample))
        sample[130:192] = bytes(62)
        self.assertEqual(ne.identify(sample)["kind"], "dos-mz")

    def test_dos_switches_and_relative_bitmap(self):
        probe = skill("debug-pc98-dosbox-x", "run_probe")
        config = probe.config_text(
            dict(
                mode="bmp", font_target="PROBEFNT.BMP", entry=Path("GAME.EXE"), args=["/S", "A B"], cycles=1000, plan={}
            )
        )
        self.assertIn('GAME.EXE /S "A B"\n', config)
        self.assertIn("pc-98 anex86 font=PROBEFNT.BMP\n", config)

    def test_structural_symbols_do_not_split_placeholders(self):
        self.assertEqual(split_text("A{name}<end>B", symbols=["{", "<"])["plain_text"], "AB")

    def test_config_unknown_context_and_list_precedence(self):
        config = dump(
            self.root / "bad.json",
            dict(format=options.CONFIG_FORMAT, skill="rebuild-pc98-images", context={"typo": "path"}),
        )
        with self.assertRaises(ToolkitError):
            options.resolve(config)
        parser = options.ConfiguredParser()
        parser.add_argument("--item", action="append", default=["old"])
        args = options.configured_args(parser, "example", "example.py", ["--item", "a", "--item", "b"])
        self.assertEqual(args.item, ["a", "b"])

    def test_cold_loading_checks_api_without_hashing_binary(self):
        info = dict(
            format="pc98-native-v1", api=native.API, filename=native.FILENAME, platform=sysconfig.get_platform()
        )
        dump(self.root / native.MANIFEST, info)
        native._extension.cache_clear()
        self.addCleanup(native._extension.cache_clear)
        with (
            patch.object(native, "PACKAGE", self.root),
            patch.object(native, "sha256_file") as hash_file,
            patch.object(importlib, "import_module") as load,
        ):
            load.return_value.__file__ = str(self.root / native.FILENAME)
            load.return_value.API_VERSION = native.API
            self.assertIs(native._extension(), load.return_value)
            hash_file.assert_not_called()
            with self.assertRaisesRegex(ToolkitError, "hash mismatch"):
                native.selftest()
