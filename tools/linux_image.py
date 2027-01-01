#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Assemble a pinned RV64 Linux Image and separate initramfs from binary packages."""

import gzip
from hashlib import sha256
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tarfile
from urllib.request import urlopen

from rv64 import require
from sim_common import ROOT, digest, hashes, save, version

WORK = ROOT / "build/linux"
CACHE = WORK / "cache"
INIT = ROOT / "firmware/linux/init.c"
URL = "https://dl-cdn.alpinelinux.org/alpine/v3.23/main/riscv64/"
PACKAGES = {
    "linux-lts-6.18.71-r0.apk": "19e19dfb4510ef0fbc04d459aa646ed05525a117e0e00ef24e51efb906a24d73",
    "busybox-static-1.37.0-r34.apk": "a7a1cafb3e4c6d1ac86f5c0a9c2a5370369fde6870b71228bb07c7dc50953e73",
}


def fetch(url, path, expected):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with urlopen(url, timeout=90) as resp:
            data = resp.read()
        require(sha256(data).hexdigest() == expected, "download checksum: " + path.name)
        path.write_bytes(data)
    require(digest(path) == expected, "changed cache: " + path.name)
    return path


def member(package, name):
    with tarfile.open(package, "r:gz", ignore_zeros=True) as tar:
        item = tar.getmember(name)
        require(item.isfile(), "expected a regular binary package member")
        return tar.extractfile(item).read()


def initramfs(init, busybox):
    """Emit deterministic newc, including a real console node without host mknod."""
    data = bytearray()
    entries = [("dev", 0o40755, b""), ("bin", 0o40755, b""),
               ("dev/console", 0o20600, b""), ("dev/null", 0o20666, b""),
               ("init", 0o100755, init), ("bin/busybox", 0o100755, busybox),
               ("bin/sh", 0o120777, b"busybox"), ("bin/uname", 0o120777, b"busybox"),
               ("TRAILER!!!", 0, b"")]
    for ino, (name, mode, blob) in enumerate(entries, 1):
        major, minor = {"dev/console": (5, 1), "dev/null": (1, 3)}.get(name, (0, 0))
        fields = [ino, mode, 0, 0, 2 if mode == 0o40755 else 1, 0, len(blob), 0, 0,
                  major, minor, len(name) + 1, 0]
        data.extend(("070701" + "".join(f"{v:08x}" for v in fields) + name + "\0").encode())
        data.extend(bytes(-len(data) % 4))
        data.extend(blob)
        data.extend(bytes(-len(data) % 4))
    data.extend(bytes(-len(data) % 512))
    return data


def validate(image, config):
    require(len(image) >= 64 and image[48:56] == b"RISCV\0\0\0" and
            image[56:60] == b"RSC\x05", "invalid RISC-V Image")
    offset, size, flags = struct.unpack_from("<QQQ", image, 8)
    require(offset == 0x200000 and size >= len(image) and flags & 1 == 0,
            "wrong kernel alignment, span or byte order")
    for feature in ("MMU", "RISCV_SBI", "RISCV_INTC", "SIFIVE_PLIC", "SERIAL_8250",
                    "SERIAL_8250_CONSOLE", "SERIAL_OF_PLATFORM", "BLK_DEV_INITRD", "64BIT"):
        require(f"CONFIG_{feature}=y" in config.splitlines(), "missing " + feature)
    return size


def build():
    kernel, shell = [fetch(URL + n, CACHE / n, h) for n, h in PACKAGES.items()]
    config = member(kernel, "boot/config-6.18.71-0-lts")
    image = gzip.decompress(member(kernel, "boot/vmlinuz-lts"))
    span = validate(image, config.decode())
    busybox = member(shell, "bin/busybox.static")
    cc = os.getenv("RISCV_CC") or shutil.which("riscv64-elf-gcc") or "riscv64-unknown-elf-gcc"
    args = ["-march=rv64imac", "-mabi=lp64", "-Os", "-ffreestanding", "-fno-pie", "-no-pie",
            "-fno-stack-protector", "-nostdlib", "-mno-relax", "-Wl,-e,_start,-s",
            "../../firmware/linux/init.c", "-o", "init"]
    subprocess.run([cc, *args], cwd=WORK, check=True)
    init = (WORK / "init").read_bytes()
    for exe in (init, busybox):
        require(exe.startswith(b"\x7fELF\x02\x01") and exe[18:20] == b"\xf3\x00", "expected RV64 ELF")
    (WORK / "Image").write_bytes(image)
    (WORK / "kernel.config").write_bytes(config)
    (WORK / "initramfs.cpio").write_bytes(initramfs(init, busybox))
    save(WORK / "build.json", {
        "source": URL, "packages": PACKAGES, "compiler": version(cc),
        "command": [Path(cc).name, *args], "kernel_span": span,
        "inputs": hashes([INIT, ROOT / "tools/linux_image.py"]),
        "outputs": hashes(WORK / n for n in ("Image", "kernel.config", "init", "initramfs.cpio")),
        "busybox_sha256": sha256(busybox).hexdigest(), "initramfs": "external newc",
    })
    print(f"RV64 Linux Image: {len(image)} bytes, memory span {span} bytes")


if __name__ == "__main__":
    build()
