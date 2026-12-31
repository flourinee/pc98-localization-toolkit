# SPDX-License-Identifier: GPL-2.0-only
import json
import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import doctor


class OptionalCapabilities(unittest.TestCase):
    def test_missing_optional_modules(self):
        with patch.object(doctor, "import_module", side_effect=ImportError("absent")):
            report = doctor.inspect()
            self.assertTrue(report["ok"])
            self.assertEqual(report["required_capabilities"], [])
            for name in ("tk", "unicorn"):
                self.assertEqual(report["optional_capabilities"][name], {"available": False, "error": "absent"})
            with patch.object(sys, "argv", ["doctor", "--require-tk"]), redirect_stdout(StringIO()) as output:
                self.assertEqual(doctor.main(), 1)
                self.assertEqual(json.loads(output.getvalue())["required_capabilities"], ["tk"])

    def test_x86_support_required_only_on_request(self):
        stub = SimpleNamespace(TkVersion=8.6, UC_ARCH_X86=4, uc_arch_supported=lambda arch: False, __version__="2")
        with patch.object(doctor, "import_module", return_value=stub):
            self.assertFalse(doctor.inspect(require_unicorn=True)["ok"])
            self.assertTrue(doctor.inspect(require_tk=True)["ok"])
            stub.uc_arch_supported = lambda arch: arch == 4
            with (
                patch.object(sys, "argv", ["doctor", "--require-tk", "--require-unicorn"]),
                redirect_stdout(StringIO()) as output,
            ):
                self.assertEqual(doctor.main(), 0)
            self.assertEqual(
                json.loads(output.getvalue())["optional_capabilities"],
                {"tk": {"available": True, "version": "8.6"}, "unicorn": {"available": True, "version": "2"}},
            )
