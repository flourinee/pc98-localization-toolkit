# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic loader-layout and preservation regressions, with no game assets."""
from pathlib import Path
import copy
import importlib.util
import json
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills/build-pc98-ne-toolchain/scripts'
sys.path.insert(0, str(SCRIPTS))
from ne_format import NEError, NEImage, export_strings, identify, rebuild_strings


def fixture(*, os_type=2, block_id=2, named=False, aliases=False):
    """Hand-authored NE: resource alignment 16, segment alignment 512."""
    b = bytearray(0x430)
    b[:2] = b'MZ'; struct.pack_into('<I', b, 0x3C, 0x80)
    base = 0x80; b[base:base + 2] = b'NE'
    b[base + 54] = os_type
    for off, val in {0x16: 1, 0x1C: 1, 0x1E: 1, 0x22: 0x40, 0x24: 0x48, 0x32: 9, 0x3E: 0x030A}.items():
        struct.pack_into('<H', b, base + off, val)
    struct.pack_into('<4H', b, 0xC0, 2, 16, 0x100, 16)
    table = bytearray(struct.pack('<H', 4))
    table += struct.pack('<HHI', 0x8006, 2 if aliases else 1, 0)
    first_name_pos = len(table) + 6
    table += struct.pack('<6H', 0x20, 4, 0x30, 0x8000 | block_id, 0, 0)
    if aliases:
        table += struct.pack('<6H', 0x20, 4, 0x30, 0x8000 | (block_id + 1), 0, 0)
    table += struct.pack('<HHI', 0x800A, 1, 0)
    table += struct.pack('<6H', 0x28, 1, 0x30, 0x8007, 0, 0)
    table += b'\0\0'
    if named:
        struct.pack_into('<H', table, first_name_pos, len(table))
        table += b'\x08../BLOCK'
    b[0xC8:0xC8 + len(table)] = table
    resident = 0xC8 + len(table)
    names = b'\x04DEMO\0\0\0'
    b[resident:resident + len(names)] = names
    modtab = resident + len(names); struct.pack_into('<H', b, modtab, 0)
    imptab = modtab + 2; b[imptab:imptab + 5] = b'\x04USER'
    entry = imptab + 5; b[entry:entry + 6] = b'\x01\x01\x01\x02\x00\x00'
    for off, val in {4: entry - base, 6: 6, 0x26: resident - base, 0x28: modtab - base, 0x2A: imptab - base}.items():
        struct.pack_into('<H', b, base + off, val)
    nonresident = b'\x07CAPTION\x01\x00\x00'
    struct.pack_into('<H', b, base + 0x20, len(nonresident))
    struct.pack_into('<I', b, base + 0x2C, 0x180)
    b[0x180:0x180 + len(nonresident)] = nonresident
    strings = [b'Hello', b'World'] + [b''] * 14
    payload = b''.join(bytes([len(s)]) + s for s in strings)
    b[0x200:0x200 + len(payload)] = payload
    b[0x280:0x290] = b'CUSTOM-UNCHANGED!'
    b[0x400:0x410] = b'\xff\xff' + b'\x90' * 14
    b[0x410:0x41A] = b'\x01\x00' + struct.pack('<BBHHH', 5, 1, 0, 1, 37)
    b[0x41A:] = b'OPAQUE-EOF-DATA' + bytes(8)
    return bytes(b)


class NETests(unittest.TestCase):
    def test_signature_not_extension_or_mz_alone(self):
        self.assertEqual(identify(b'MZ' + bytes(80))['kind'], 'dos-mz')
        pe = bytearray(fixture()); pe[0x80:0x84] = b'PE\0\0'
        self.assertEqual(identify(pe)['kind'], 'pe')
        for sig in (b'LE', b'LX'):
            pe[0x80:0x82] = sig
            self.assertEqual(identify(pe)['kind'], sig.decode().lower())

    def test_distinct_offset_domains_and_fixup_fields(self):
        image = NEImage(fixture())
        self.assertEqual(image.segments[0]['file_offset'], 0x400)
        self.assertEqual(image.resources[0]['file_offset'], 0x200)
        self.assertEqual(image.nonresident_names[0]['ascii'], 'CAPTION')
        self.assertEqual(image.entries[0]['offset'], 2)
        self.assertEqual(image.modules[0]['module_index'], 1)
        self.assertEqual(image.modules[0]['ascii'], 'USER')
        self.assertEqual(image.segments[0]['relocations'][0]['target2'], 37)

    def test_os2_is_not_windows_resources(self):
        image = NEImage(fixture(os_type=1))
        self.assertFalse(image.windows)
        self.assertEqual(image.resources, [])
        with self.assertRaises(NEError):
            export_strings(image, 'cp932')

    def test_no_edit_is_exact_and_empty_slots_keep_ids(self):
        raw = fixture(); image = NEImage(raw); doc = export_strings(image, 'cp932')
        self.assertEqual(len(doc['rows']), 16)
        self.assertEqual(doc['rows'][0]['string_id'], 16)
        self.assertEqual(doc['rows'][-1]['string_id'], 31)
        out, report = rebuild_strings(image, doc)
        self.assertEqual(out, raw); self.assertTrue(report['no_edit_identity'])

    def test_dbcs_length_is_encoded_bytes(self):
        raw = fixture(); image = NEImage(raw); doc = export_strings(image, 'cp932')
        doc['rows'][0]['translation'] = '欢迎'
        out, report = rebuild_strings(image, doc, 'cp936')
        self.assertEqual(out[0x200:0x205], b'\x04' + '欢迎'.encode('cp936'))
        self.assertEqual(out[0x205:0x20B], b'\x05World')
        self.assertEqual(out[:0x200], raw[:0x200])
        self.assertEqual(out[0x240:], raw[0x240:])
        self.assertEqual(report['growth'], 0)

    def test_capacity_requires_explicit_append_and_preserves_overlay(self):
        raw = fixture(); image = NEImage(raw); doc = export_strings(image, 'cp932')
        doc['rows'][0]['translation'] = '长' * 40
        with self.assertRaises(NEError):
            rebuild_strings(image, doc, 'cp936')
        out, report = rebuild_strings(image, doc, 'cp936', 'append')
        at = image.resources[0]['entry_file_offset']
        off, units = struct.unpack_from('<HH', out, at)
        self.assertEqual(off * 16, (len(raw) + 15) // 16 * 16)
        self.assertEqual(units * 16, 112)
        self.assertEqual(out[off * 16], 80)
        self.assertEqual(out[0x200:len(raw)], raw[0x200:])
        self.assertTrue(report['unrelated_bytes_preserved'])

    def test_byte_prefix_overflow_is_rejected(self):
        image = NEImage(fixture()); doc = export_strings(image, 'cp932')
        doc['rows'][0]['translation'] = '字' * 128
        with self.assertRaisesRegex(NEError, '255'):
            rebuild_strings(image, doc, 'cp936', 'append')

    def test_clear_is_explicit(self):
        image = NEImage(fixture()); doc = export_strings(image, 'cp932')
        doc['rows'][0]['translation'] = ''
        self.assertEqual(rebuild_strings(image, doc)[0], image.data)
        doc['rows'][0]['clear'] = True
        self.assertEqual(rebuild_strings(image, doc)[0][0x200:0x207], b'\0\x05World')

    def test_stale_and_tampered_exports_are_rejected(self):
        image = NEImage(fixture()); original = export_strings(image, 'cp932')
        for field, value in [('slot', 8), ('original_text', 'wrong'), ('raw_hex', '00'), ('string_id', 0)]:
            doc = copy.deepcopy(original); doc['rows'][0][field] = value
            with self.assertRaises(NEError):
                rebuild_strings(image, doc)
        doc = copy.deepcopy(original); doc['source_sha256'] = '0' * 64
        with self.assertRaises(NEError):
            rebuild_strings(image, doc)
        doc = copy.deepcopy(original); doc['rows'][-1] = doc['rows'][0]
        with self.assertRaises(NEError):
            rebuild_strings(image, doc)

    def test_nonzero_opaque_resource_tail_is_preserved(self):
        raw = bytearray(fixture()); raw[0x225:0x240] = b'X' * 27
        image = NEImage(raw); doc = export_strings(image, 'cp932'); doc['rows'][0]['translation'] = 'Hi'
        self.assertEqual(rebuild_strings(image, doc)[0][0x225:0x240], b'X' * 27)
        doc['rows'][0]['translation'] = 'A' * 60
        with self.assertRaisesRegex(NEError, 'trailing'):
            rebuild_strings(image, doc, allocation='append')

    def test_source_codec_is_bound_even_for_ascii_only_text(self):
        image = NEImage(fixture()); doc = export_strings(image, 'cp932')
        doc['source_encoding'] = 'cp1252'
        with self.assertRaisesRegex(NEError, 'view fingerprint'):
            rebuild_strings(image, doc)

    def test_alias_and_segment_overlap_fail_closed(self):
        for raw in [fixture(aliases=True), self._overlap()]:
            image = NEImage(raw); doc = export_strings(image, 'cp932'); doc['rows'][0]['translation'] = 'Hi'
            with self.assertRaises(NEError):
                rebuild_strings(image, doc)

    @staticmethod
    def _overlap():
        raw = bytearray(fixture()); struct.pack_into('<H', raw, 0xC0, 1); struct.pack_into('<H', raw, 0xC4, 0)
        return bytes(raw)

    def test_checksum_and_iterated_segment_need_adapters(self):
        for where, value in [(0x88, 1), (0xC4, 8)]:
            raw = bytearray(fixture()); struct.pack_into('<H', raw, where, value)
            image = NEImage(raw); doc = export_strings(image, 'cp932')
            self.assertEqual(rebuild_strings(image, doc)[0], raw)
            doc['rows'][0]['translation'] = 'Hi'
            with self.assertRaises(NEError):
                rebuild_strings(image, doc)

    def test_named_resource_does_not_invent_string_id(self):
        image = NEImage(fixture(named=True)); doc = export_strings(image, 'cp932')
        self.assertEqual(image.resources[0]['id']['ascii'], '../BLOCK')
        self.assertIsNone(doc['rows'][0]['string_id'])

    def test_zero_segment_size_means_64k_and_zero_sector_is_bss(self):
        raw = bytearray(fixture()); struct.pack_into('<4H', raw, 0xC0, 0, 0, 1, 0)
        seg = NEImage(raw).segments[0]
        self.assertIsNone(seg['file_offset']); self.assertEqual(seg['declared_bytes'], 65536)
        self.assertEqual(seg['minimum_allocation'], 65536)

    def test_truncated_header_tables_and_payload_are_rejected(self):
        raw = fixture()
        for length in [0x90, 0xD0, 0x210, 0x405]:
            with self.assertRaises(NEError):
                NEImage(raw[:length])

    def test_cli_uses_stable_export_names_and_refuses_source_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); source = root / 'test.exe'; source.write_bytes(fixture(named=True))
            tool = SCRIPTS / 'ne_tool.py'
            subprocess.run([sys.executable, str(tool), 'extract-resources', '--input', str(source), '--out-dir', str(root / 'export')], check=True, capture_output=True)
            self.assertTrue((root / 'export/resource-00000.bin').exists())
            self.assertFalse((root / 'BLOCK').exists())
            doc = root / 'strings.json'; doc.write_text(json.dumps(export_strings(NEImage(source.read_bytes()), 'cp932')), encoding='utf-8')
            proc = subprocess.run([sys.executable, str(tool), 'rebuild-strings', '--input', str(source), '--manifest', str(doc), '--output', str(source)], capture_output=True)
            self.assertNotEqual(proc.returncode, 0); self.assertEqual(source.read_bytes(), fixture(named=True))


if __name__ == '__main__':
    unittest.main()
