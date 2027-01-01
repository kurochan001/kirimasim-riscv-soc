# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Small synthetic traces exercise the disk audit without an RTL run."""

from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import xv6_disk_check as check


class DiskAudit(unittest.TestCase):
    def setUp(self):
        bounds = patch.multiple(check, PHYSTOP=0x80080000, RAM_END=0x80080010)
        bounds.start()
        self.addCleanup(bounds.stop)
        self.words = ["0000000000001234", "8000000000000001"]
        self.digest = sha256(bytes.fromhex("34120000000000000100000000000080")).hexdigest()
        self.labels = dict(snapshot=4, kinit=8, kvminithart=12, read_disk=16, disk_load=20)
        self.trace = [
            "1 0x04 (0x100002b7)", "1 0x08 (0x1141)", "1 0x04 (0x100002b7)",
            "1 0x0c (0x1141)", "1 0x10 (0x18002373) x 6 0x800000000008007f",
            "1 0x11 (0x01351513) x10 0x80080000",
            "1 0x14 (0x00053283) x 5 0x0000000000001234",
            "1 0x18 (0x00850513) x10 0x80080008",
            "1 0x14 (0x00053283) x 5 0x8000000000000001",
            "1 0x18 (0x00850513) x10 0x80080010",
        ]
        self.events = [f"IO tx {n} {byte:02x}" for n, byte in enumerate(check.BANNER)]
        self.events.extend(["XV6 snapshot 25 1", "XV6 snapshot 50 2", "CVA6 exit 90 0"])

    def test_little_endian_and_stage_order(self):
        self.assertEqual(check.snapshot_hash(self.words), self.digest)
        self.assertEqual(check.trace_hash(self.trace, self.labels), (self.digest, 0x800000000008007f))
        self.assertEqual(check.event_cycles(self.events), {"before": 25, "after": 50, "exit": 90})

    def test_bad_snapshots(self):
        for lines in (self.words[:1], self.words * 2, ["xxxxxxxxxxxxxxxx", self.words[1]]):
            with self.assertRaises(ValueError):
                check.snapshot_hash(lines)
        self.assertNotEqual(check.snapshot_hash(reversed(self.words)), self.digest)

    def test_missing_repeated_or_unmapped_load(self):
        for n, replacement in [(1, self.trace[3]), (4, self.trace[4].replace("0x8", "0x0")),
                               (6, self.trace[6].replace("1 0x14", "3 0x14")),
                               (7, self.trace[5]), (8, self.trace[7]), (9, self.trace[5])]:
            trace = self.trace.copy()
            trace[n] = replacement
            with self.subTest(index=n), self.assertRaises(ValueError):
                check.trace_hash(trace, self.labels)

    def test_write_or_wrong_exit(self):
        for events in (self.events[:-1], self.events[:-2] + ["CVA6 exit 90 0"],
                       self.events[:-1] + ["CVA6 exit 90 1"],
                       ["AXI aw 60 11 0000000080080000 0 3 0 00", *self.events]):
            with self.assertRaises(ValueError):
                check.event_cycles(events)

    def test_physical_prefix_during_run(self):
        cycles = check.checkpoint(self.events[:-1] + ["AXI aw "], self.trace[:3] + ["1 "], self.labels)
        self.assertEqual(cycles, {"before": 25, "after": 50})
        for events, trace in [(self.events[:-2], self.trace), (self.events, self.trace[1:]),
                              (["AXI aw 10 11 80080000 0 3 0 00", *self.events], self.trace)]:
            with self.assertRaises(ValueError):
                check.checkpoint(events, trace, self.labels)
