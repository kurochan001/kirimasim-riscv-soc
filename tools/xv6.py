#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Build a single-hart xv6 RAM image from a verified MIT archive."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen

from rv64 import BASE, place_images, require
from sim_common import ROOT, digest, hashes, save, version

REVISION = "fa2ddcb7ca87a77af579380a6eafd5aff163b44f"
URL = f"https://codeload.github.com/mit-pdos/xv6-riscv/tar.gz/{REVISION}"
ARCHIVE_SHA = "cb8d8c32b978adc5d6b46e00d95aa739ef87f4fd66e459e35dcf5a4034d8d2cd"
PORT = ROOT / "firmware/xv6"
BUILD = ROOT / "build/xv6"
WORK = ROOT / "build/cva6/xv6"
DISK_WORK = WORK.with_name("xv6-disk")
SHELL_WORK = WORK.with_name("xv6-shell")
FILL_INPUTS = [PORT / "fillpage.patch", PORT / "fillpage.S"]
DISK_INPUTS = [PORT / "disk_probe.patch", PORT / "disk_probe.S"]
PHYSTOP = BASE + 512 * 1024
RAM_END = BASE + 1024 * 1024
BSIZE = 1024
INPUTS = [ROOT / "tools/xv6.py", ROOT / "tools/rv64.py",
          *(PORT / name for name in ("LICENSE", "cva6.patch", "machine.S", "ramdisk.c"))]
PROGRAMS = ("init", "sh", "echo", "cat", "ls")


def fetch():
    BUILD.mkdir(parents=True, exist_ok=True)
    archive = BUILD / "xv6.tar.gz"
    if not archive.exists():
        with urlopen(URL, timeout=45) as reply:
            content = reply.read()
        require(sha256(content).hexdigest() == ARCHIVE_SHA, "bad xv6 archive")
        archive.write_bytes(content)
    require(digest(archive) == ARCHIVE_SHA, "modified xv6 archive")
    return archive


def unpack(archive, folder, probe=False, shell=False):
    prefix = "xv6-riscv-" + REVISION
    with tarfile.open(archive, "r:gz") as tar:
        for item in tar:
            path = Path(item.name)
            require(path.parts and path.parts[0] == prefix and ".." not in path.parts
                    and (item.isdir() or item.isfile()), "unexpected archive member")
            tar.extract(item, folder, filter="data")
    tree = folder / prefix
    require((tree / "LICENSE").read_bytes().rstrip() == (PORT / "LICENSE").read_bytes().rstrip(),
            "xv6 license changed")
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(folder))
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(key, None)
    subprocess.run(["git", "apply", "--no-index", str(PORT / "cva6.patch")],
                   cwd=tree, env=env, check=True)
    for name in ("ramdisk.c", "machine.S"):
        shutil.copyfile(PORT / name, tree / "kernel" / name)
    if probe or shell:
        subprocess.run(["git", "apply", "--no-index", str(PORT / "fillpage.patch")],
                       cwd=tree, env=env, check=True)
        with (tree / "kernel/machine.S").open("ab") as machine:
            machine.write((PORT / "fillpage.S").read_bytes())
    if shell:
        subprocess.run(["git", "apply", "--no-index", str(PORT / "copy.patch")],
                       cwd=tree, env=env, check=True)
    if probe:
        subprocess.run(["git", "apply", "--no-index", str(PORT / "disk_probe.patch")],
                       cwd=tree, env=env, check=True)
        with (tree / "kernel/machine.S").open("ab") as machine:
            machine.write((PORT / "disk_probe.S").read_bytes())
    return tree


def layout(elf, disk):
    require(len(disk) == RAM_END - PHYSTOP and (PHYSTOP | RAM_END) % 4096 == 0,
            "invalid disk reservation")
    require(struct.unpack_from("<II", disk, BSIZE) == (0x10203040, len(disk) // BSIZE),
            "invalid xv6 superblock")
    require(len(elf) >= 64, "short kernel ELF")
    ident, kind, machine, _, entry, phoff, _, _, _, stride, count, *_ = struct.unpack_from(
        "<16sHHIQQQIHHHHHH", elf)
    require(ident[:7] == b"\x7fELF\x02\x01\x01" and kind == 2 and machine == 243
            and entry == BASE and stride == 56 and 64 <= phoff <= len(elf) - count * stride,
            "expected a little-endian RV64 kernel at the boot address")
    regions, segments = [], []
    for index in range(count):
        typ, flags, pos, va, pa, length, span, _ = struct.unpack_from(
            "<IIQQQQQQ", elf, phoff + stride * index)
        if typ != 1:
            continue
        require(va == pa and BASE <= pa < pa + span <= PHYSTOP and length <= span
                and pos + length <= len(elf) and flags in (4, 5, 6), "invalid load segment")
        regions.append((f"kernel[{index}]", pa, elf[pos:pos + length], span))
        segments.append(dict(address=pa, file_bytes=length, memory_bytes=span, flags=flags))
    require(any(s["address"] == BASE and s["flags"] == 5 and s["file_bytes"] >= 4
                for s in segments), "no executable entry")
    end = max(s["address"] + s["memory_bytes"] for s in segments)
    pages = (PHYSTOP - end) // 4096
    require(pages > 0, "no free pages")
    regions.append(("fs.img", PHYSTOP, disk, len(disk)))
    data = place_images(regions, capacity=RAM_END - BASE)
    return data, dict(segments=segments, free_pages=pages, entry=entry, phystop=PHYSTOP,
                      ram_end=RAM_END, disk_bytes=len(disk))


def build(probe=False, *, shell=False):
    require(not (probe and shell), "choose either the disk probe or the shell")
    work = DISK_WORK if probe else SHELL_WORK if shell else WORK
    inputs = INPUTS + (FILL_INPUTS if probe or shell else [])
    inputs += DISK_INPUTS if probe else [PORT / "copy.patch"] if shell else []
    archive = fetch()
    cc = os.getenv("RISCV_CC") or shutil.which("riscv64-elf-gcc") or "riscv64-unknown-elf-gcc"
    require(cc.endswith("gcc") and shutil.which(cc), "set RISCV_CC to RISC-V ELF GCC")
    make = shutil.which("gmake") or "make"
    progs = " ".join("user/_" + name for name in PROGRAMS)
    # Upstream probes QEMU at makefile parse time, even for image-only builds.
    args = ["-s", "-j4", "QEMU=true", f"TOOLPREFIX={cc[:-3]}",
            f"UPROGS={progs}", "kernel/kernel", "fs.img"]
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
        tree = unpack(archive, Path(tmp), probe, shell)
        subprocess.run([make, *args], cwd=tree, check=True)
        kernel, disk = tree / "kernel/kernel", tree / "fs.img"
        data, memory = layout(kernel.read_bytes(), disk.read_bytes())
        for source, target in ((kernel, "kernel.elf"), (disk, "fs.img")):
            shutil.copyfile(source, work / target)
        image = work / "ram.hex"
        image.write_text("".join(f"{w:016x}\n" for w, in struct.iter_unpack("<Q", data)))
        labels = {}
        if probe:
            symbols = subprocess.check_output([cc[:-3] + "nm", kernel], text=True)
            for line in symbols.splitlines():
                if line.split()[-1] in ("kinit", "kvminithart", "disk_load", "read_disk", "snapshot"):
                    address, _, name = line.split()
                    labels[name] = int(address, 16)
        save(work / "build.json", {
            **({"probe_symbols": labels} if probe else {}),
            "source": URL, "revision": REVISION, "archive_sha256": digest(archive),
            "inputs": hashes(inputs),
            "target": "RV64GC, hart 0, 8 process slots", "layout": memory,
            "command": [Path(make).name, *(a.replace(cc[:-3], Path(cc).name[:-3]) for a in args)],
            "tools": {"gcc": version(cc), "ld": version(cc[:-3] + "ld"),
                      "host_cc": version("gcc"), "make": version(make)},
            "kernel_sha256": digest(kernel), "fs_sha256": digest(disk),
            "image_sha256": digest(image), "ram_sha256": sha256(data).hexdigest(),
        })
    print(f"xv6: {memory['free_pages']} free pages, {memory['disk_bytes']} disk bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fetch", "build"))
    try:
        {"fetch": fetch, "build": build}[parser.parse_args().action]()
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
