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


class Rv64Checks(unittest.TestCase):
    def test_hello64(self):
        events = ["init", "loaded", "release", "fetch 260 0000000080000000 1 3",
                  "store 300 0000000080002000 1234567800000001",
                  "load 320 0000000080002000 1234567800000001"]
        events += [f"char {400 + i} {c:016x}" for i, c in enumerate(b"HELLO64\n")]
        events.append("exit 500 0000000000000000")
        text = "".join("CVA6 " + event + "\n" for event in events)
        record = {"test": "hello64", "host_timeout": False, "returncode": 0,
                  "timing_ns": {"init": 10, "loaded": 20, "release": 30, "exit": 1000000030}}
        trace = ("3 0x0000000080000000 (0x10000437) x 8 0x0000000010000000\n"
                 "3 0x000000008000002c (0x0004b303) x 6 0x1234567800000001\n")
        result = cva6.evaluate(record, text, trace)
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(result["cycles_per_second"], 500)
        for bad in (text.replace("12345678", "00000000"), text.replace("load 320", "load 290"),
                    text.replace("0048", "0049"), text.replace("exit 500", "exit 4097")):
            self.assertEqual(cva6.evaluate(record, bad, trace)["verdict"], "FAIL")
        for bad in ("", trace.replace("3 0x", "1 0x"), trace.replace("12345678", "00000000")):
            self.assertEqual(cva6.evaluate(record, text, bad)["verdict"], "FAIL")
        self.assertEqual(cva6.evaluate(record | {"timing_ns": {}}, text, trace)["verdict"], "FAIL")

    def test_rv64_regions(self):
        place = cva6.rv64.place_images
        base = cva6.rv64.BASE
        first = ("boot", base, b"abc", 8)
        last = ("data", base + 8, b"xyz", 8)
        self.assertEqual(place([last, first], capacity=16), b"abc" + bytes(5) + b"xyz" + bytes(5))
        for offset, span in ((-1, 1), (8, 9), (16, 1), (10, 0), (10, -1)):
            with self.assertRaisesRegex(ValueError, "physical range"):
                place([("data", base + offset, b"X", span)], capacity=16)
        for offset in (0, 2, 3, 7):
            # BSS and other zero-filled tails are occupied even without file bytes.
            with self.assertRaisesRegex(ValueError, "overlaps"):
                place([first, ("overlap", base + offset, b"", 1)], capacity=16)
        with self.assertRaisesRegex(ValueError, "physical range"):
            place([("too long", base, b"ab", 1)])
        for addr, size in ((1, 16), (base, 0), (base, 15), ((1 << 64) - 8, 16)):
            with self.assertRaisesRegex(ValueError, "RAM bounds"):
                place([], base=addr, capacity=size)


class PreparationChecks(unittest.TestCase):
    def test_rtl_patch_postcondition(self):
        from hashlib import sha256
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        with TemporaryDirectory() as folder, patch.object(cva6, "DESIGN", Path(folder)), \
                patch.object(cva6, "PATCHED_RTL_SHA256", sha256(b"correct").hexdigest()):
            diff = Path(folder, cva6.PATCH)
            diff.parent.mkdir(parents=True)
            diff.write_text("+++ b/rtl/core.sv\n+++ b/rtl/tb/include/unused.h\n")
            rtl = Path(folder, "hp/rtl/core.sv")
            rtl.parent.mkdir(parents=True)
            rtl.write_bytes(b"unpatched")
            self.assertFalse(cva6.patch_verified())
            rtl.write_bytes(b"correct")
            self.assertTrue(cva6.patch_verified())
