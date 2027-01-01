# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Synthetic traces for the independent AXI reference model."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from axi_check import replay


class AxiTraceTests(unittest.TestCase):
    def test_sparse_write_and_multiple_beats(self):
        text = """AXI w 1 0123456789abcdef 81 0
AXI aw 3 03 000000008000ffe0 1 3 0 00
AXI w 5 fedcba9876543210 0c 1
AXI b 7 03 0
AXI mem 7 000000008000ffe0 01000000000000ef
AXI ar 10 08 000000008000ffe0 1 3 0
AXI r 11 08 01000000000000ef 0 0
AXI r 12 08 0000000076540000 1 0
"""
        self.assertEqual(replay(text, "")["strobes"], [129, 12])
        for a, b in (("81 0", "81 1"), ("0c 1", "0c 0"), ("b 7 03", "b 7 02"),
                     ("ffe0 1 3", "fff8 1 3"), ("ffe0 1 3", "0ff8 1 3"),
                     ("r 11 08", "r 11 07"), ("76540000", "76540100"),
                     ("76540000 1", "76540000 0"), ("0c 1", "04 1")):
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                replay(text.replace(a, b), "")
        for n in range(len(text.splitlines())):
            rows = text.splitlines()
            del rows[n]
            with self.subTest(remove=n), self.assertRaises(ValueError):
                replay("\n".join(rows), "")
        with self.assertRaises(ValueError):
            replay(text + "AXI r 13 08 0000000076540000 1 0\n", "")

    def test_sc_exclusive_response_and_memory_must_agree(self):
        text = """AXI ar 1 1f 80002000 0 3 1
AXI r 2 1f 0 1 1
AXI aw 3 1f 80002000 0 3 1 00
AXI w 3 12345678 ff 1
AXI b 5 1f 1
AXI mem 5 80002000 12345678
"""
        self.assertEqual(replay(text, "")["sc"], [1])
        revoked = text.replace("AXI aw", "AXI kill 2\nAXI aw")
        with self.assertRaisesRegex(ValueError, "write response"):
            replay(revoked, "")
        failure = revoked.replace("b 5 1f 1", "b 5 1f 0")
        with self.assertRaisesRegex(ValueError, "RAM mismatch"):
            replay(failure, "")
        self.assertEqual(replay(failure.replace("80002000 12345678", "80002000 0"), "")["sc"], [0])

    def test_amo_checks_both_responses(self):
        text = """AXI aw 1 12 80002000 0 3 0 20
AXI w 1 87654321 ff 1
AXI r 3 12 0 1 0
AXI b 3 12 0
AXI mem 3 80002000 87654321
"""
        self.assertEqual(replay(text, "")["atomic_returns"], [(32, 0)])
        for a, b in (("r 3 12 0", "r 3 12 1"), ("80002000 87654321", "80002000 0"),
                     ("ff 1", "0f 1"), ("0 20", "0 21"), ("AXI r 3 12 0 1 0", "")):
            with self.subTest(a=a), self.assertRaises(ValueError):
                replay(text.replace(a, b), "")

    def test_mtime_is_sampled_at_address_acceptance(self):
        text = "AXI ar 18 1f 0200bff8 0 3 0\nAXI r 22 1f 0000000100000012 1 0\n"
        self.assertEqual(replay(text, "", timer=True)["mtime"], [2**32 + 18])
        with self.assertRaises(ValueError):
            replay(text, "")
        for old, new in [("0012", "0016"), ("0100000012", "0000000012"),
                         ("0 3 0", "1 3 0"), ("0 3 0", "0 3 1"), ("bff8", "bff0")]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                replay(text.replace(old, new), "", timer=True)

    def test_mtimecmp_readback_and_mmio_limits(self):
        text = """AXI ar 1 1f 02004000 0 3 0
AXI r 2 1f ffffffffffffffff 1 0
AXI w 3 0000000100000120 ff 1
AXI aw 5 1f 02004000 0 3 0 00
AXI b 7 1f 0
AXI ar 9 1f 02004000 0 3 0
AXI r 10 1f 0000000100000120 1 0
"""
        bus = replay(text, "", timer=True, compare=True)
        self.assertEqual(bus["compare_writes"], [(7, 2**32 + 0x120)])
        self.assertEqual(bus["compare_reads"], [2**64 - 1, 2**32 + 0x120])
        self.assertEqual(bus["snapshots"], [])
        with self.assertRaises(ValueError):
            replay(text, "", timer=True)
        for a, b in [("ff 1", "0f 1"), ("b 7", "b 6"), ("0 3 0", "1 3 0"),
                     ("0120 1 0", "0121 1 0"), ("02004000", "02004008")]:
            with self.subTest(a=a), self.assertRaises(ValueError):
                replay(text.replace(a, b), "", timer=True, compare=True)
