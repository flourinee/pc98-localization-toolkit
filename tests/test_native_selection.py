# SPDX-License-Identifier: GPL-2.0-only
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SKILLS = Path(__file__).resolve().parents[1] / "skills"
sys.path.insert(0, str(SKILLS / "pc98-runtime"))
from pc98_toolkit import native
from pc98_toolkit.errors import ToolkitError


class Selection(unittest.TestCase):
    def test_explicit_modes(self):
        with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="invalid")), self.assertRaises(ToolkitError):
            native.resolve("example", SKILLS)
        with (
            patch.object(os, "environ", dict(os.environ, PC98_BACKEND="python")),
            patch.object(native, "_extension") as load,
        ):
            self.assertIsNone(native.resolve("example", SKILLS))
            load.assert_not_called()
        with patch.object(os, "environ", dict(os.environ, PC98_BACKEND="native")):
            with self.assertRaisesRegex(ValueError, "unavailable"):
                native.resolve("example", SKILLS)
            with self.assertRaisesRegex(ValueError, "different"):
                native.resolve("example", SKILLS.parent)

    def test_auto_fallback_and_load_failure(self):
        with (
            patch.object(os, "environ", dict(os.environ, PC98_BACKEND="auto")),
            patch.object(native, "ENABLED", {"example"}),
        ):
            self.assertIsNone(native.resolve("example", SKILLS))
            with patch.object(native, "_extension", side_effect=ImportError("broken")), self.assertRaises(ImportError):
                native.resolve("example", SKILLS)
