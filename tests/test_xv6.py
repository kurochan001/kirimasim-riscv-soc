# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Exercise xv6 image placement without a compiler, network or simulator."""

from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import xv6


def kernel(second=xv6.BASE + 4096, flags=5, span=24, length=4):
    header = struct.pack("<16sHHIQQQIHHHHHH", b"\x7fELF\x02\x01\x01", 2, 243, 1,
                         xv6.BASE, 64, 0, 0, 64, 56, 2, 0, 0, 0)
    code = struct.pack("<IIQQQQQQ", 1, flags, 176, xv6.BASE, xv6.BASE, 4, 16, 8)
    data = struct.pack("<IIQQQQQQ", 1, 6, 180, second, second, length, span, 4)
    return header + code + data + b"codedata"


class Xv6Layout(unittest.TestCase):
    def setUp(self):
        self.disk = bytearray(xv6.RAM_END - xv6.PHYSTOP)
        struct.pack_into("<II", self.disk, 1024, 0x10203040, len(self.disk) // 1024)
        self.disk[-1] = 31

    def test_load_bss_and_disk(self):
        data, record = xv6.layout(kernel(), self.disk)
        self.assertEqual(data[:16], b"code" + bytes(12))
        self.assertEqual(data[4096:4120], b"data" + bytes(20))
        self.assertEqual(record["free_pages"], 126)
        self.assertEqual(data[xv6.PHYSTOP - xv6.BASE:], self.disk)

    def test_rejects_overlaps_and_unusable_kernel(self):
        for image in [kernel(xv6.BASE + 8), kernel(xv6.PHYSTOP - 8),
                      kernel(xv6.PHYSTOP - 24), kernel(flags=7), kernel(flags=4),
                      kernel(length=6), kernel(span=3), kernel()[:170], b""]:
            with self.subTest(image=image[:70]), self.assertRaises(ValueError):
                xv6.layout(image, self.disk)

    def test_rejects_wrong_disk_length_and_superblock(self):
        for disk in [self.disk[:-1], self.disk + b"\0", bytes(len(self.disk))]:
            with self.assertRaises(ValueError):
                xv6.layout(kernel(), disk)
        self.disk[1029] ^= 1
        with self.assertRaises(ValueError):
            xv6.layout(kernel(), self.disk)


class Xv6Banner(unittest.TestCase):
    def setUp(self):
        import xv6_run
        self.check = xv6_run.check_banner
        self.trace = ("3 0x0000000080000000 (0x00008117)\n"
                      "3 0x0000000080000086 (0x30200073)\n"
                      "1 0x0000000080000e60 (0x1141)\n")
        self.events = ("XV6 release 0000000080000000 1048576\n"
                       "XV6 timer 444 00000001000001ae 00000001000f43ee\n")
        self.events += "".join(f"IO tx {500 + i} {byte:02x}\n"
                               for i, byte in enumerate(b"\nxv6 kernel is booting\n\n"))
        self.events += "XV6 banner 524\n"

    def test_acknowledged_bytes(self):
        self.assertEqual(self.check(self.events, self.trace)["cycles"], 524)
        for events in (self.events.replace("501 78", "501 79"),
                       self.events.replace("0f43ee", "0f43ef"),
                       self.events.replace("banner 524", "banner 523"),
                       self.events.split("XV6 banner")[0], self.events + "CVA6 exit 525 1\n"):
            with self.assertRaises(ValueError):
                self.check(events, self.trace)

    def test_requires_supervisor_entry(self):
        for trace in ("", self.trace.replace("30200073", "00000073"),
                      self.trace.replace("1 0x", "3 0x")):
            with self.assertRaises(ValueError):
                self.check(self.events, trace)
