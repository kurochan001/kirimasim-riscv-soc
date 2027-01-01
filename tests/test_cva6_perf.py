# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Check that the two measurements exercise the same retired program."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cva6_perf


class PerformanceTests(unittest.TestCase):
    def test_matched_runs_and_medians(self):
        reference = dict(firmware={"image_sha256": "image", "build_seconds": 1},
                         commit_sha256="retirement")
        runs = []
        for i, case in enumerate(cva6_perf.ORDER):
            cycles = 500 if case == "platform" else 480
            seconds = [3, 1, 2][i // 2]
            runs.append(dict(**reference, test=case, verdict="PASS", console="HELLO64\n",
                             simulator="vm", seed=0, command=["--tier=vm", "--state=4"],
                             revisions={"cv": "rtl"}, events_sha256=case, cycles=cycles,
                             startup_seconds=3, ram_init_seconds=0.01, reset_seconds=0.1,
                             execution_seconds=seconds, max_rss_bytes=1024,
                             cycles_per_second=round(cycles/seconds, 2)))
        stats = cva6_perf.summarize(runs, reference)
        self.assertEqual(stats["hello64"]["cycles_per_second"], 240)
        self.assertEqual(stats["platform"]["cycles_per_second"], 250)
        with self.assertRaises(ValueError):
            cva6_perf.summarize(runs[:-1], reference)
        for k, v in [("firmware", {"image_sha256": "other"}), ("commit_sha256", "other"),
                     ("command", ["--tier=native", "--state=4"]), ("events_sha256", "other"),
                     ("cycles_per_second", 123), ("verdict", "FAIL"), ("seed", 1),
                     ("max_rss_bytes", 0), ("execution_seconds", 0)]:
            with self.subTest(field=k), self.assertRaises(ValueError):
                cva6_perf.summarize([*runs[:-1], runs[-1] | {k: v}], reference)
