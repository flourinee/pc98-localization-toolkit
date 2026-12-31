# SPDX-License-Identifier: GPL-2.0-only
"""The preview uses exactly the same dependency closure, file list and optional payload as installation."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from helpers import ROOT

from pc98_toolkit import native

sys.path.insert(0, str(ROOT / "scripts"))
import bundle
import install


class SelectionPreview(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.tmp / "skills"
        self.enterContext(patch.object(install, "source_git", return_value=None))

    def test_requested_reason_shared_resource_deduplication_and_unchanged_update(self):
        chosen = ("translate-pc98-text", "build-pc98-text-toolchain", "translate-pc98-text")
        preview = install.install(ROOT, self.target, iter(chosen), dry_run=True)
        detail = preview["selection"]
        parts = detail["components"]
        self.assertEqual(parts["translate-pc98-text"]["kind"], "requested")
        self.assertEqual(parts["build-pc98-text-toolchain"]["kind"], "requested")
        self.assertEqual(parts["build-pc98-text-toolchain"]["required_by"], ["translate-pc98-text"])
        self.assertEqual(parts["localize-game-text-two-pass"]["kind"], "dependency")
        self.assertEqual(parts["pc98-runtime"]["kind"], "shared-runtime")
        self.assertCountEqual(parts["pc98-runtime"]["required_by"], preview["skills"])
        self.assertFalse(self.target.exists())
        self.assertEqual(detail["warnings"], [])
        installed = install.install(ROOT, self.target, chosen)
        self.assertNotIn("selection", installed)
        receipt = install.receipt_for(self.target)
        for name, files in receipt["installed"].items():
            self.assertEqual(parts[name]["files"], len(files))
            self.assertEqual(parts[name]["bytes"], sum((self.target / name / f).stat().st_size for f in files))
        self.assertEqual(detail["installed_bytes"], detail["staged_bytes"])
        repeat = install.install(ROOT, self.target, chosen, dry_run=True)
        self.assertEqual(repeat["selection"]["staged_bytes"], 0)
        self.assertEqual(repeat["selection"]["installed_bytes"], detail["installed_bytes"])
        extra = install.install(ROOT, self.target, (*chosen, "build-pc98-disk-toolchain"), dry_run=True)["selection"]
        self.assertEqual(extra["staged_bytes"], extra["components"]["build-pc98-disk-toolchain"]["bytes"])
        self.assertTrue(install.verify(self.target)["ok"])

    def test_all_selection_and_transitive_dependencies_match_each_dry_run(self):
        data = bundle.load_bundle(ROOT)
        for entry in data["skills"]:
            skill = entry["name"]
            preview = install.install(ROOT, self.target, [skill], dry_run=True)
            parts = preview["selection"]["components"]
            self.assertEqual(set(parts), set(preview["skills"] + preview["resources"]))
            self.assertEqual(parts[skill]["kind"], "requested")
            self.assertTrue(all(n == skill or v["required_by"] for n, v in parts.items()))
            self.assertTrue(all(v["bytes"] > 0 for v in parts.values()))
        everything = install.install(ROOT, self.target, dry_run=True)
        self.assertTrue(
            all(everything["selection"]["components"][k]["kind"] == "default" for k in everything["skills"])
        )
        self.assertFalse(self.target.exists())

    def test_native_runtime_reason_payload_size_and_removal_warning(self):
        # Model a selected native extension without loading an untrusted binary.
        selection = ["game-compression-codecs"]
        payload = self.tmp / "native"
        payload.write_bytes(b"example binary")
        manifest = self.tmp / "manifest"
        manifest.write_text("{}")
        extra = {
            "pc98_toolkit/" + native.MANIFEST: manifest,
            "pc98_toolkit/" + native.FILENAME: payload,
        }
        with patch.object(install, "native_payload", return_value=extra), patch.object(install, "probe_runtime"):
            first = install.install(ROOT, self.target, selection, dry_run=True, native_manifest=manifest)
            self.assertEqual(first["selection"]["components"]["pc98-runtime"]["kind"], "native-runtime")
            install.install(ROOT, self.target, selection, native_manifest=manifest)
        before = install.install(ROOT, self.target, selection, dry_run=True)
        self.assertTrue(before["remove_native"])
        self.assertIn("--native-manifest", before["selection"]["warnings"][0])
        self.assertEqual(
            first["selection"]["installed_bytes"] - before["selection"]["installed_bytes"],
            sum(f.stat().st_size for f in extra.values()),
        )
        self.assertEqual(before["updated_components"], ["pc98-runtime"])
        self.assertTrue((self.target / "pc98-runtime" / ("pc98_toolkit/" + native.FILENAME)).is_file())
