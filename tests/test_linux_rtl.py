# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Exercise Linux RAM layout and fail-closed serial checks offline."""

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from linux_rtl import BASE, TRACE, commands, defines, ram_hex, verify
from linux_status import recent_pc


class LinuxPlatform(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def test_gap_and_partial_word(self):
        data = self.work / "data"
        data.write_bytes(b"\x12\x34")
        target = self.work / "ram.hex"
        ram_hex(target, [(BASE + 8, data), (BASE + 24, data)], BASE + 40)
        self.assertEqual(target.read_text(), "0\n3412\n0\n3412\n0\n")
        for bad in (BASE - 8, BASE + 1, BASE + 40):
            with self.assertRaises(ValueError):
                ram_hex(target, [(bad, data)], BASE + 40)

    def test_only_linux_divides_the_timer(self):
        from linux_diagnostic import build_command
        self.assertEqual(set(defines(True)) - set(defines(False)), {"CVA6_TIMER_DIV10"})
        self.assertIn("-DCVA6_TIMER_DIV10", build_command("linux"))
        self.assertNotIn("-DCVA6_TIMER_DIV10", build_command("sbi"))

    def test_sbi_or_shell(self):
        trace = self.work / TRACE
        stages = ["3 0x0000000082100000 ", "3 0x0000000080000000 ",
                  "1 0x0000000080200000 ", "0 0x1234 "]
        trace.write_text("\n".join(stages))
        events = self.work / "events.log"

        def report(tag, data):
            return "".join(f"UART {tag} {n} {b:02x}\n" for n, b in enumerate(data))

        run = dict(host_timeout=False, returncode=0, token=None)
        start = report("tx", b"OpenSBI v1.10\r\n")
        stop = "RV64 stop 300\n"
        events.write_text(start + report("tx", b"SBI_TIMER_OK\n") + stop)
        self.assertEqual(verify(self.work, run, b""), "SBI_TIMER_OK")
        token = run["token"] = "907164"
        a, b = commands(token)
        rx = f"{a}\n{b}\n".encode()
        uart = f"Linux version 6\nLINUX_PID1_OK\n# {a}\nriscv64\n# {b}\nSOC_OK_{token}\n# "
        good = start + report("rx", rx) + report("tx", uart.encode())
        events.write_text(good + stop)
        self.assertIn(token, verify(self.work, run, rx))
        for failure in (dict(returncode=1), dict(host_timeout=True)):
            with self.assertRaises(ValueError):
                verify(self.work, run | failure, rx)
        for text in (good, good.replace("UART rx 0 75\n", "") + stop):
            events.write_text(text)
            with self.assertRaises(ValueError):
                verify(self.work, run, rx)
        events.write_text(good + stop)
        for stage in stages:
            trace.write_text("\n".join(x for x in stages if x != stage))
            with self.assertRaises(ValueError):
                verify(self.work, run, rx)

    def test_partial_live_trace(self):
        trace = self.work / "trace"
        trace.write_text("   100ns 93 M 0000000080000100 1\n   101ns 94 S 800")
        self.assertEqual(recent_pc(trace, False), (93, "M", 0x80000100))
        trace.write_text("  4310000 0x80200000 S (0x00005a4d)\n")
        self.assertEqual(recent_pc(trace, True), (4310000, "S", 0x80200000))

    def test_live_extension(self):
        from linux_native import deadline
        deadline(self.work, 72 * 3600)
        deadline(self.work, 7 * 86400)
        for limit in (0, -1, 7 * 86400, 72 * 3600):
            with self.assertRaises(ValueError):
                deadline(self.work, limit)
        self.assertEqual((self.work / "limit").read_text(), "604800\n")
