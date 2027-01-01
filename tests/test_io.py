# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Exercise wrong-path evidence independently of a simulator installation."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import io_check
from axi_check import replay
from rv64 import BASE


class IoTests(unittest.TestCase):
    def test_claim_after_redirect(self):
        # W before AW, full 32-bit lanes, including the upper word at claim.
        events = """IO attrs 000000000c201004 1 1
AXI w 1 1 0f 1
AXI aw 2 01 0c201000 0 2 0 00
AXI b 4 01 0
AXI aw 5 01 0c000028 0 2 0 00
AXI w 5 1 0f 1
AXI b 7 01 0
AXI aw 8 01 0c002080 0 2 0 00
AXI w 8 400 0f 1
AXI b 10 01 0
AXI aw 11 01 0c201000 0 2 0 00
AXI w 11 0 0f 1
AXI b 13 01 0
IO decode 14 000a6383
IO branch 15 000000008000020c 1 1
AXI aw 16 01 80002000 0 3 0 00
AXI w 16 55 ff 1
AXI b 18 01 0
AXI mem 18 80002000 55
IO claim 20 10
AXI ar 20 01 0c201004 0 2 0
AXI r 21 01 0000000a00000000 1 0
AXI aw 22 01 0c201004 0 2 0 00
AXI w 22 0000000a00000000 f0 1
IO complete 23 10
AXI b 24 01 0
"""
        def run(text):
            return replay(text, "", io=io_check.Device("plic"))["io"]
        self.assertEqual(run(events)["read_cycle"], 20)
        for old, new in [("1004 1 1", "1004 0 1"), ("1004 1 1", "1004 1 0"),
                         ("decode 14", "decode 16"), ("020c 1 1", "020c 1 0"),
                         ("branch 15", "branch 18"), ("claim 20", "claim 19"),
                         ("claim 20 10", "claim 20 10\nIO claim 20 10"),
                         ("complete 23 10", "complete 23 11"), ("f0 1", "0f 1"),
                         ("0c201004 0 2", "0c201004 0 3"),
                         ("0a00000000 f0", "0b00000000 f0")]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                run(events.replace(old, new))

    def test_uart_side_effects(self):
        device = io_check.Device("uart")
        device.observed = [s.split() for s in [
            "attrs 0000000010000000 1 1", "tx 16 4b", "decode 17 000a4383",
            "branch 18 000000008000020c 1 1", "rx 20 a5", "tx 25 a5"]]
        device.marker = 19
        for cycle, offset, byte in [(1, 3, 0x83), (4, 0, 1), (7, 1, 0), (10, 3, 3),
                                    (15, 0, 0x4b), (24, 0, 0xa5)]:
            if cycle == 15:
                self.assertEqual(device.address("ar", io_check.UART+5, 0, 1, 0, 13), 0x61 << 40)
            if cycle == 24:
                self.assertEqual(device.address("ar", io_check.UART, 0, 1, 0, 20), 0xa5)
                self.assertEqual(device.address("ar", io_check.UART+5, 0, 1, 0, 22), 0x60 << 40)
            addr = io_check.UART + offset
            device.address("aw", addr, 0, 1, 0, cycle)
            device.write(addr, byte << (offset*8), 1 << offset, cycle)
        self.assertEqual(device.finish()["read_cycle"], 20)
        device.marker = 21
        with self.assertRaises(ValueError):
            device.finish()
        device.marker = 19
        device.observed[-1][-1] = "a4"
        with self.assertRaises(ValueError):
            device.finish()

    def test_wrong_path_never_retires(self):
        bus = {"snapshots": [0x55, 0xa5]}
        trace = [(1, BASE+0x200, 0x29663, None), (1, BASE+0x20c, 0x5500293, 0x55),
                 (1, BASE+0x218, 0xa4983, 0xa5)]
        self.assertEqual(io_check.check_commits("uart", trace, bus), [(3, 9)])
        trace.insert(1, (1, BASE+0x204, 0xa4383, 0xa5))
        with self.assertRaises(ValueError):
            io_check.check_commits("uart", trace, bus)
