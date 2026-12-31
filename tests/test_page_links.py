# SPDX-License-Identifier: GPL-2.0-only
import unittest

from test_relocation import DATA, SPEC, SpecAdapter, execute, load_spec

from pc98_toolkit.errors import AdapterError


class PageLinks(unittest.TestCase):
    def test_link(self):
        s = SpecAdapter(load_spec(SPEC))
        page = DATA[:24] + bytes([8]) + DATA[25:]
        run = execute(s, DATA, initial_state={"choice": True}, pages={"sub": page}, links={"stream:call:0": "sub"})
        self.assertTrue(run["complete"])
        self.assertEqual(
            [i["stream"] for i in run["events"] if i["file_offset"] in (17, 23, 25, 20)][:4],
            ["stream", "sub", "sub", "stream"],
        )
        self.assertEqual(run["state"]["counter"], 9)
        self.assertFalse(run["return_streams"])
        for pages, links in (({"stream": DATA}, {}), ({}, {"fake": "no-page"})):
            with self.assertRaises(AdapterError):
                execute(s, DATA, pages=pages, links=links)
        short = execute(s, DATA, initial_state={"choice": True}, pages={"sub": b""}, links={"stream:call:0": "sub"})
        self.assertEqual(short["status"], "invalid_target")
