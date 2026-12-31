# SPDX-License-Identifier: GPL-2.0-only
"""Exercise both public NE import orders in clean interpreters."""

import subprocess
import sys
import unittest
from pathlib import Path


class NeImportOrder(unittest.TestCase):
    def test_strings_and_image_apis_share_types(self):
        scripts = Path(__file__).resolve().parents[1] / "skills/build-pc98-ne-toolchain/scripts"
        for first in ("ne_strings", "ne_format"):
            code = f"""
import sys
sys.path.insert(0, sys.argv[1])
import {first}
import ne_image, ne_format, ne_strings
assert ne_image.NEError is ne_strings.NEError is ne_format.NEError
assert ne_image.NEImage is ne_strings.NEImage is ne_format.NEImage
assert ne_format.export_strings is ne_strings.export_strings
assert ne_format.rebuild_strings is ne_strings.rebuild_strings
# A short DOS stub without any valid segment or resource tables stays DOS.
raw = bytearray(128)
raw[:2] = b"MZ"
raw[60] = 64
raw[64:66] = b"NE"
assert ne_format.identify(raw)["kind"] == "dos-mz"
assert ne_format.u16(b'AB', 0)==0x4241
"""
            subprocess.run([sys.executable, "-I", "-B", "-c", code, str(scripts)], check=True)
