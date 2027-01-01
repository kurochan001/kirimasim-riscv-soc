# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Synthetic xv6 timer and permission cases. No compiler or simulator is needed."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import xv6_probe_check as probe


class TimerProbe(unittest.TestCase):
    def setUp(self):
        start = probe.TIMER_START
        cycle = 15
        self.events = []
        for n in range(4):
            self.events.append(f"XV6 sample {cycle} {start + cycle:x}")
            cycle += 4096
            self.events.append(f"XV6 compare {cycle - 4090} {start + cycle:x}")
            if n == 3:
                break
            self.events.extend([f"MTIP {cycle} 1 {start + cycle:x} {start + cycle:x}",
                                f"XV6 compare {cycle + 10} ffffffffffffffff",
                                f"MTIP {cycle + 11} 0 {start + cycle + 11:x} ffffffffffffffff",
                                f"AXI mem {cycle + 15} 80008038 {n+1}"])
            cycle += 20
        self.events.extend(["XV6 PLIC 1 1 0", f"CVA6 exit {cycle - 4000} 0"])
        self.symbols = dict(machine=4, forward=8, kernelvec=12, kerneltrap=16,
                            clockintr=20, wakeup=24, timer_rearm=28)
        self.path = ["3 04 (0x13)", "3 05 (0x34202373) x 6 8000000000000007",
                     "3 08 (0x13)", "1 0c (0x13)", "1 10 (0x13)", "1 14 (0x13)",
                     "1 18 (0x13)", "3 04 (0x13)", "3 05 (0x34202373) x 6 09",
                     "3 06 (0x34102373) x 6 1c", "1 20 (0x10200073)"]

    def test_interrupt_sequence(self):
        text = "\n".join(self.events)
        self.assertEqual(probe.check_irq(text, 0x80008038)["ticks"], [1, 2, 3])
        for bad in (text.replace("10000100f", "10000100e"),
                    text.replace("80008038 2", "80008038 3"),
                    text.replace("XV6 PLIC 1 1 0", "XV6 PLIC 1 0 0"),
                    text[:-1] + "1", text + "\nMTIP 16459 1 10000404b 10000404b"):
            with self.assertRaises(ValueError):
                probe.check_irq(bad, 0x80008038)

    def test_handler_and_rearm(self):
        text = "\n".join(self.path * 3)
        self.assertIn("clockintr", probe.check_path(text, self.symbols))
        for bad in (text.replace("1 14", "3 14"), text.replace("x 6 1c", "x 6 1e"),
                    text.replace("x 6 09", "x 6 08"), "\n".join(self.path * 2)):
            with self.assertRaises(ValueError):
                probe.check_path(bad, self.symbols)


class PermissionProbe(unittest.TestCase):
    def setUp(self):
        self.symbols = dict(mappages=4, check_faults=8, fault=12, denied_store=16, tables=0x8000b000)
        self.exit = "CVA6 exit 6000 0000000000000000"
        self.trace = ["1 04 (0x1141)"] * 5 + [
            "1 08 (0x180022f3) x 5 0x800000000008000b",
            "1 14 (0x0004b283) x 5 0x8067",
            "1 0c (0x142022f3) x 5 0xf",
            "1 18 (0x143022f3) x 5 0x80071000",
            "1 20 (0x141022f3) x 5 0x10",
            "1 24 (0x10200073)",
            "1 28 (0x00043283) x 5 0x8067",
            "1 0c (0x142022f3) x 5 0xc",
            "1 18 (0x143022f3) x 5 0x80070000",
            "1 20 (0x141022f3) x 5 0x80070000",
            "1 24 (0x10200073)",
        ]

    def test_only_expected_faults_and_unchanged_data_pass(self):
        text = "\n".join(self.trace)
        result = probe.check_permissions(self.exit, text, self.symbols)
        self.assertEqual(result["store_fault"][0], 15)
        self.assertEqual(result["execute_fault"][0], 12)
        for bad in (text.replace("80071000", "80070000"), text.replace("0x8067", "0x0"),
                    text.replace("0xf", "0xd"), text.replace("800000000008000b", "0"),
                    "\n".join(self.trace[:-1]), "\n".join(self.trace[1:])):
            with self.assertRaises(ValueError):
                probe.check_permissions(self.exit, bad, self.symbols)
