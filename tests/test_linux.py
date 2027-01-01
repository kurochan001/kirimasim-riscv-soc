# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Offline checks for the prebuilt RV64 payloads and UART verdict."""

from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import linux_boot as boot
import linux_image as image
import linux_qemu as qemu


class LinuxChecks(unittest.TestCase):
    def test_newc(self):
        data = image.initramfs(b"INIT", b"BUSYBOX")
        self.assertEqual(len(data) % 512, 0)
        self.assertEqual(data, image.initramfs(b"INIT", b"BUSYBOX"))
        entries = {}
        offset = 0
        while True:
            self.assertEqual(data[offset:offset+6], b"070701")
            header = [int(data[offset+n:offset+n+8], 16) for n in range(6, 110, 8)]
            offset += 110
            name = data[offset:offset+header[11]-1].decode()
            offset = (offset + header[11] + 3) & ~3
            if name == "TRAILER!!!":
                break
            entries[name] = (header[1], header[9:11], data[offset:offset+header[6]])
            offset = (offset + header[6] + 3) & ~3
        self.assertEqual(entries["dev/console"][:2], (0o20600, [5, 1]))
        self.assertEqual(entries["bin/busybox"][2], b"BUSYBOX")
        self.assertEqual(entries["init"], (0o100755, [0, 0], b"INIT"))
        for path in ("bin/sh", "bin/uname"):
            self.assertEqual(entries[path], (0o120777, [0, 0], b"busybox"))

    def test_boot_bounds(self):
        boot.validate_layout([(boot.BASE, 0x300000), (boot.RESET, 16), (boot.DTB, 2048)], 0x100000)
        for layout in [[(boot.DTB, 0x1000), (boot.DTB+8, 16)], [(boot.END-8, 16)], [(boot.BASE, 0)]]:
            with self.assertRaises(ValueError):
                boot.validate_layout(layout, 0x100000)
        with self.assertRaises(ValueError):
            boot.validate_layout([(boot.BASE, 4096)], boot.RESET-boot.PAYLOAD+1)

    def test_wrong_image(self):
        data = bytearray(64)
        data[48:60] = b"RISCV\0\0\0RSC\x05"
        struct.pack_into("<QQQ", data, 8, 0x200000, 4096, 0)
        config = "\n".join("CONFIG_" + name + "=y" for name in (
            "MMU", "RISCV_SBI", "RISCV_INTC", "SIFIVE_PLIC", "SERIAL_8250",
            "SERIAL_8250_CONSOLE", "SERIAL_OF_PLATFORM", "BLK_DEV_INITRD", "64BIT"))
        self.assertEqual(image.validate(data, config), 4096)
        with self.assertRaises(ValueError):
            image.validate(data, config.replace("MMU=y", "MMU=m"))
        for pos in (8, 24, 48, 56):
            bad = data.copy()
            bad[pos] ^= 1
            with self.assertRaises(ValueError):
                image.validate(bad, config)

    def test_no_echo_only_pass(self):
        token = "681264"
        a, b = qemu.commands(token)
        text = f"Linux version 6\nLINUX_PID1_OK\n# {a}\nriscv64\n# {b}\nSOC_OK_{token}\n# "
        self.assertIn(token, qemu.validate(text, token))
        for bad in (text.replace("riscv64", "riscv32"), text[:-2], text.replace("LINUX_PID1_OK", ""),
                    text.replace("SOC_OK_681264", ""), "Kernel panic\n"+text):
            with self.assertRaises(ValueError):
                qemu.validate(bad, token)
        with self.assertRaises(ValueError):
            qemu.validate(text, "123456")
        self.assertEqual(qemu.validate("OpenSBI\nSBI_TIMER_OK\n", None), "SBI_TIMER_OK")

    def test_split_cursor_query(self):
        first = b"Linux version 6\r\nLINUX_PID1_OK\r\n# "
        self.assertTrue(qemu.prompt_ready(qemu.terminal_text(first), 0))
        for partial in (b"\x1b", b"\x1b[6", b"\x1b[6n"):
            self.assertFalse(qemu.prompt_ready(qemu.terminal_text(first + partial), 1))
        second = first + b"\x1b[6nuname -m\r\nriscv64\r\n# \x1b[6n"
        self.assertTrue(qemu.prompt_ready(qemu.terminal_text(second), 1))
        self.assertFalse(qemu.prompt_ready(qemu.terminal_text(second), 2))
