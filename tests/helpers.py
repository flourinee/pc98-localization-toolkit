# SPDX-License-Identifier: GPL-2.0-only
"""Shared synthetic projects, dependency-scoped imports and CLI fixtures."""

import csv
import importlib
import json
import os
import runpy
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import warnings
import wave
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"


def tool(directory, name):
    previous = sys.path[:]
    try:
        sys.path.insert(0, str(directory))
        return importlib.import_module(name)
    finally:
        sys.path[:] = previous


def skill(name, script):
    return tool(SKILLS / name / "scripts", script)


options = tool(SKILLS / "pc98-runtime", "pc98_options")
run_options = options
from pc98_toolkit import audit_ops, engine_adapter, text_manifest

engine, tm, op_audit = engine_adapter, text_manifest, audit_ops
from pc98_toolkit import font_sources as sources
from pc98_toolkit import project_manifest

projects = project_manifest

gaps = skill("translate-pc98-text", "translation_gaps")
local_model = skill("translate-pc98-text", "local_model")
terms = skill("translate-pc98-text", "terminology")
context = skill("translate-pc98-text", "prepare_context")
unified = skill("translate-pc98-text", "audit_translation")
images = skill("rebuild-pc98-images", "indexed_compare")
audio = skill("rebuild-pc98-music", "audit_audio")
fonts = skill("build-pc98-fonts", "build_font_interchange")
collector = skill("build-pc98-fonts", "collect_effective_chars")
from common.pc98_font import FontLayout, build_font_map


def write_fixture_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def cli_run(script, *args, expected=0):
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-B", str(script), *map(str, args)],
        capture_output=True,
        encoding="utf-8",
        cwd=ROOT,
    )
    if result.returncode != expected:
        raise AssertionError(f"exit {result.returncode}, expected {expected}\n{result.stdout}\n{result.stderr}")
    return result


dump = write_fixture_json
cli = cli_run


def run(script, *args, ok=0):
    return cli_run(script, *args, expected=ok)


def distribution_fixture(root):
    source = root / "source"
    source.mkdir()
    (source / "VERSION").write_text("0.1.0\n", encoding="ascii")
    dump(
        source / "toolkit.json",
        {
            "format": "pc98-skill-bundle-v1",
            "version": "0.1.0",
            "skills": [
                {"name": "alpha", "requires": ["beta"]},
                {"name": "beta", "requires": []},
            ],
        },
    )
    for name in ("alpha", "beta"):
        folder = source / "skills" / name
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(
            "---\nname: " + name + "\ndescription: Synthetic fixture.\n---\n", encoding="utf-8"
        )
    return source


def fixture(root, texts=("Alpha",)):
    files = []
    for index, text in enumerate(texts):
        name = f"F{index}.BIN"
        raw = b"\x01" + text.encode("utf-8") + b"\x00"
        (root / name).write_bytes(raw)
        files.append(
            {
                "file": name,
                "records": [
                    {
                        "id": f"f{index}:start",
                        "kind": "control",
                        "offset": 0,
                        "length": 1,
                        "raw_hex": "01",
                        "name": "begin",
                    },
                    {
                        "id": f"f{index}:text",
                        "kind": "text",
                        "offset": 1,
                        "length": len(raw) - 2,
                        "raw_hex": raw[1:-1].hex(),
                        "original_text": text,
                        "codec": "utf-8",
                        "scene": "scene",
                        "speaker": "guard",
                        "byte_limit": 200,
                    },
                    {
                        "id": f"f{index}:end",
                        "kind": "control",
                        "offset": len(raw) - 1,
                        "length": 1,
                        "raw_hex": "00",
                        "name": "end",
                    },
                ],
            }
        )
    return tm.create({"adapter_id": "test-utf8-v1", "files": files}, root)


def edit_csv(path, edit):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    edit(rows)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields or [])
        writer.writeheader()
        writer.writerows(rows)


set_csv = edit_csv


def term_data():
    return {
        "format": "pc98-terminology-v1",
        "version": "1",
        "terms": [{"id": "captain", "source": "Alpha", "approved_translation": "Beta", "status": "approved"}],
    }


def review(row):
    return {
        "id": row["id"],
        "source_sha256": tm.digest(row["original_text"].encode()),
        "translation_sha256": tm.digest(row["translation_final"].encode()),
        "coverage": "full",
        "first_pass_reviewed": True,
        "second_pass_reviewed": True,
        "accuracy": "pass",
        "terminology": "pass",
        "voice": "pass",
        "context_refs": ["scene"],
        "pending_actions": [],
        "translation_agent": "translator-1",
        "review_agent": "reviewer-2",
    }


def make_op_report(root, data, encoding="shift_jis", overrides=()):
    """Build and replay real synthetic consumer bytes, rather than fabricating passing flags."""
    adapter_path = Path(__file__).with_name("op_test_fixture.py")
    profile = dump(
        root / "op-profile.json",
        {
            "format": op_audit.PROFILE_FORMAT,
            "adapter_id": data["adapter_id"],
            "encoding": encoding,
            "adapter": {"path": str(adapter_path), "sha256": tm.digest(adapter_path.read_bytes())},
            "op_spec": {"path": str(adapter_path), "sha256": tm.digest(adapter_path.read_bytes())},
        },
    )
    master = dump(root / "op-master.json", data)
    rebuilt = root / "op-rebuilt"
    rebuilt.mkdir(exist_ok=True)
    factory = op_audit.load_factory(adapter_path)
    effective = {row["id"]: row for row in op_audit.effective_projection(data, overrides)}
    for entry in data["files"]:
        adapter = factory({"encoding": encoding}, entry)
        output = rebuilt / entry["file"]
        output.parent.mkdir(parents=True, exist_ok=True)
        original = (root / entry["file"]).read_bytes()
        output.write_bytes(
            adapter.rebuild(
                original,
                {row["offset"]: effective[row["id"]]["text"] for row in entry["records"] if row["kind"] == "text"},
            )
        )
    result = op_audit.audit(master, root, rebuilt, profile, overrides)
    if not result["ok"]:
        raise AssertionError(result)
    return dump(root / "op-audit.json", result)


class PointerAdapter(engine.EngineAdapter):
    def decode_next(self, data, offset, state):
        if offset == 0:
            return engine.Token("control", 0, 2, data[:2], name="jump", metadata={"id": "jump"})
        if data[offset] == 0:
            return engine.Token("control", offset, 1, b"\0", name="end", metadata={"id": "end"})
        end = data.index(0, offset)
        return engine.Token(
            "text", offset, end - offset, data[offset:end], text=data[offset:end].decode(), metadata={"id": "body"}
        )

    def encode_text(self, text, token):
        return text.encode()

    def references(self, data, *, tokens=None, rebuilt=False):
        target = next(
            (t.metadata["id"] for t in (self.parse(data) if tokens is None else tokens) if t.offset == data[1]),
            "invalid",
        )
        return [engine.Reference("jump", "target", target)]

    def validate_fixup(self, original, rebuilt, before, after, fixup):
        if before.raw[0] != after.raw[0] or len(after.raw) != 2:
            raise engine.AdapterError("not an address-only change")


def ne_fixture(*, os_type=2, block_id=2, named=False, aliases=False):
    """Hand-authored NE: resource alignment 16, segment alignment 512."""
    b = bytearray(0x430)
    b[:2] = b"MZ"
    struct.pack_into("<I", b, 0x3C, 0x80)
    base = 0x80
    b[base : base + 2] = b"NE"
    b[base + 54] = os_type
    for off, val in {0x16: 1, 0x1C: 1, 0x1E: 1, 0x22: 0x40, 0x24: 0x48, 0x32: 9, 0x3E: 0x030A}.items():
        struct.pack_into("<H", b, base + off, val)
    struct.pack_into("<4H", b, 0xC0, 2, 16, 0x100, 16)
    table = bytearray(struct.pack("<H", 4))
    table += struct.pack("<HHI", 0x8006, 2 if aliases else 1, 0)
    first_name_pos = len(table) + 6
    table += struct.pack("<6H", 0x20, 4, 0x30, 0x8000 | block_id, 0, 0)
    if aliases:
        table += struct.pack("<6H", 0x20, 4, 0x30, 0x8000 | (block_id + 1), 0, 0)
    table += struct.pack("<HHI", 0x800A, 1, 0)
    table += struct.pack("<6H", 0x28, 1, 0x30, 0x8007, 0, 0)
    table += b"\0\0"
    if named:
        struct.pack_into("<H", table, first_name_pos, len(table))
        table += b"\x08../BLOCK"
    b[0xC8 : 0xC8 + len(table)] = table
    resident = 0xC8 + len(table)
    names = b"\x04DEMO\0\0\0"
    b[resident : resident + len(names)] = names
    modtab = resident + len(names)
    struct.pack_into("<H", b, modtab, 0)
    imptab = modtab + 2
    b[imptab : imptab + 5] = b"\x04USER"
    entry = imptab + 5
    b[entry : entry + 6] = b"\x01\x01\x01\x02\x00\x00"
    for off, val in {4: entry - base, 6: 6, 0x26: resident - base, 0x28: modtab - base, 0x2A: imptab - base}.items():
        struct.pack_into("<H", b, base + off, val)
    nonresident = b"\x07CAPTION\x01\x00\x00"
    struct.pack_into("<H", b, base + 0x20, len(nonresident))
    struct.pack_into("<I", b, base + 0x2C, 0x180)
    b[0x180 : 0x180 + len(nonresident)] = nonresident
    strings = [b"Hello", b"World"] + [b""] * 14
    payload = b"".join(bytes([len(s)]) + s for s in strings)
    b[0x200 : 0x200 + len(payload)] = payload
    b[0x280:0x290] = b"CUSTOM-UNCHANGED!"
    b[0x400:0x410] = b"\xff\xff" + b"\x90" * 14
    b[0x410:0x41A] = b"\x01\x00" + struct.pack("<BBHHH", 5, 1, 0, 1, 37)
    b[0x41A:] = b"OPAQUE-EOF-DATA" + bytes(8)
    return bytes(b)


def make_audio(root, samples):
    path = root / "audio.wav"
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(struct.pack("<" + "h" * len(samples), *samples))
    evidence = dump(root / "ending.json", {"ending": "natural", "fixture": True})
    track = {
        "path": path.name,
        "sha256": audio.sha(path),
        "ending": "natural",
        "expected_duration_seconds": len(samples) / 8000,
        "ending_evidence": {"path": evidence.name, "sha256": audio.sha(evidence)},
    }
    return path, track


def fixture_font(root, multi=False):
    font_root = SKILLS / "build-pc98-fonts"
    profile = sources.wqy_profile(font_root)
    if multi:
        fixtures = Path(os.environ.get("PC98_TEST_FIXTURES", SKILLS.parent / "tests" / "fixtures"))
        extra = fixtures / "fonts" / "boutique9"
        font = extra / "BoutiqueBitmap9x9.ttf"
        license = extra / "OFL-BoutiqueBitmap9x9.txt"
        if not font.is_file() or not license.is_file():
            raise AssertionError("bundled licensed font fixture is required")
        profile["sources"].append(
            {
                "id": "small",
                "path": str(font),
                "sha256": sources.sha(font),
                "font_size": 10,
                "license": "LicenseRef-BoutiqueBitmap9x9-Upstream",
                "license_files": [{"path": str(license), "sha256": sources.sha(license)}],
                "notice": "Unmodified BoutiqueBitmap9x9 source used for an explicit test glyph.",
            }
        )
        profile["glyph_sources"] = {"日": "small"}
    profile_path = dump(root / "sources.json", profile)
    layout = FontLayout("test", 16, 64, 16, 16, 16, 16, 0, 0, 0, 0, 0x30, 0x30, 0x21, 0x24, "shift_jis")
    mapping, _ = build_font_map("中日", layout)
    map_path = dump(root / "map.json", mapping.to_data())
    return profile_path, map_path, mapping


class ExchangeFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="pc98-exchange-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.data = fixture(self.root, ("Alpha {NAME}", "Second scene", "Already done"))
        records = [r for _, r in tm.text_records(self.data)]
        records[0]["scene"] = "first"
        records[1]["scene"] = "second"
        records[2]["scene"] = "third"
        records[2].update({"translation_draft": "已完成", "translation_final": "已完成"})
        self.master = dump(self.root / "master.json", self.data)
        self.terms = dump(self.root / "terms.json", term_data())
        self.batch = self.root / "batch"

    def export(self, **kwargs):
        return gaps.export_batch(self.master, self.terms, self.batch, **kwargs)

    def accept(self, value="Beta {NAME}", index=0):
        edit_csv(self.batch / "translations.csv", lambda rows: rows[index].update(translation=value, decision="accept"))

    def server(self, transform=None, declared_extra=0):
        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append((self.path, payload, self.headers.get("Authorization")))
                body = json.loads(payload["messages"][1]["content"])
                items = [
                    {
                        "id": row["id"],
                        "translation": "Beta {NAME}" if "{NAME}" in row["original_text"] else "第二句",
                        "uncertainties": [],
                    }
                    for row in body["targets"]
                ]
                result = {
                    "model": payload["model"],
                    "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"translations": items})}}],
                }
                if transform:
                    result = transform(result)
                raw = json.dumps(result).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw) + declared_extra))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/v1", received


class RuntimeCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def cli(self, module, *args, expected=0):
        """Run the same parser, error handling and exit path as python -m."""
        name = "pc98_toolkit." + module
        out, err = StringIO(), StringIO()
        with patch.object(sys, "argv", [name, *map(str, args)]), warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=".*found in sys.modules.*", category=RuntimeWarning)
            with redirect_stdout(out), redirect_stderr(err), self.assertRaises(SystemExit) as exit_info:
                runpy.run_module(name, run_name="__main__")
        self.assertEqual(exit_info.exception.code, expected, err.getvalue() + out.getvalue())
        return err.getvalue() if expected == 2 else out.getvalue()
