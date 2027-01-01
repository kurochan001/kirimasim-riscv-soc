# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Synthetic checks of the source lock and first AXI read verdict."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cva6


class Cva6Checks(unittest.TestCase):
    def test_inputs(self):
        lock = cva6.LOCK
        files = lock["hashes"]
        self.assertIn(cva6.PATCH, files)
        self.assertIn(cva6.MACROS, files)
        self.assertEqual(sum(p.endswith((".sv", ".v")) for p in files), 241)
        self.assertEqual(sum(p.endswith(".svh") for p in files), 13)
        for item in lock["repositories"].values():
            self.assertRegex(item["revision"], r"^[0-9a-f]{40}$")
        for name, sha in files.items():
            self.assertIn(name.split("/")[0], lock["repositories"])
            self.assertNotIn("..", Path(name).parts)
            self.assertRegex(sha, r"^[0-9a-f]{64}$")
        for folder in lock["include_dirs"]:
            self.assertTrue(any(p.startswith(folder + "/") for p in files))

    def test_first_read(self):
        event = "CVA6 fetch 262 0000000080000000 1 3\n"
        run = {"returncode": 0, "host_timeout": False}
        self.assertEqual(cva6.evaluate(run, event)["verdict"], "PASS")
        for bad in ("", event * 2, event.replace("262", "0"), event.replace("262", "4097"),
                    event.replace("80000000", "80000008"), event.replace("1 3", "0 3"),
                    event.replace("1 3", "1 x"), "CVA6 error\n" + event):
            self.assertEqual(cva6.evaluate(run, bad)["verdict"], "FAIL", bad)
        for failure in ({"returncode": 1}, {"host_timeout": True}):
            self.assertEqual(cva6.evaluate(run | failure, event)["verdict"], "FAIL")
