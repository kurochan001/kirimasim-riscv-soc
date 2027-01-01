#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Build OpenSBI FW_PAYLOAD and load identical physical images in each backend."""

import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

import linux_image
from linux_image import CACHE, WORK
from rv64 import BASE, require
from sim_common import ROOT, digest, hashes, load, save, version

PORT = ROOT / "firmware/linux"
SBI_REV = "fe80d69f84c27748957a0d1efc7a10239ce6a2f6"
SBI_URL = "https://codeload.github.com/riscv-software-src/opensbi/tar.gz/" + SBI_REV
SBI_HASH = "3b7a5e78c65f751c38a37e4b97b2cf79ad9cd72bbcd8796a06fbecf335368c79"
PAYLOAD = BASE + 0x200000
RESET = BASE + 0x2100000
DTB = BASE + 0x2200000
INITRD = BASE + 0x4000000
END = BASE + 0x8000000


def regions(work, linux):
    entries = [(BASE, "firmware.bin"), (RESET, "reset.bin"), (DTB, "virt.dtb")]
    if linux:
        entries.append((INITRD, "initramfs.cpio"))
    return [(addr, work / name) for addr, name in entries]


def validate_layout(layout, size):
    require(PAYLOAD % 0x200000 == 0 and 0 < size <= RESET - PAYLOAD, "invalid payload span")
    last = BASE
    for addr, length in layout:
        require(last <= addr < addr + length <= END and addr % 8 == 0, "overlap or invalid RAM range")
        last = addr + length


def assemble(work, source, address, cc):
    name = source.stem
    cmd = [cc, "-march=rv64imac_zicsr", "-mabi=lp64", "-mno-relax", "-nostdlib",
           f"-Wl,-Ttext={hex(address)}", str(source), "-o", name + ".elf"]
    subprocess.run(cmd, cwd=work, check=True)
    subprocess.run([cc[:-3] + "objcopy", "-O", "binary", name + ".elf", name + ".bin"],
                   cwd=work, check=True)


def build(linux):
    work = WORK if linux else WORK / "sbi-test"
    work.mkdir(parents=True, exist_ok=True)
    cc = os.getenv("RISCV_CC") or shutil.which("riscv64-elf-gcc") or "riscv64-unknown-elf-gcc"
    require(cc.endswith("gcc") and shutil.which(cc), "set RISCV_CC to RISC-V ELF GCC")
    assemble(work, PORT / "reset.S", RESET, cc)
    dts = (PORT / "virt.dts").read_text()
    inputs = [PORT / "reset.S", PORT / "virt.dts", ROOT / "tools/linux_boot.py"]
    if linux:
        linux_image.build()
        image = work / "Image"
        size = load(work / "build.json")["kernel_span"]
        end = INITRD + (work / "initramfs.cpio").stat().st_size
        dts = dts.replace("INITRD_END", hex(end))
        inputs.append(work / "build.json")
    else:
        assemble(work, PORT / "sbi.S", PAYLOAD, cc)
        image = work / "sbi.bin"
        size = image.stat().st_size
        inputs.append(PORT / "sbi.S")
        dts = "\n".join(s for s in dts.splitlines() if "linux,initrd-" not in s)
    subprocess.run(["dtc", "-I", "dts", "-O", "dtb", "-p", "8192", "-o", "virt.dtb", "-"],
                   input=dts, cwd=work, text=True, check=True)
    archive = linux_image.fetch(SBI_URL, CACHE / "opensbi.tar.gz", SBI_HASH)
    env = dict(os.environ)
    if os.uname().sysname == "Darwin":
        env["PATH"] = "/opt/homebrew/opt/llvm/bin:/opt/homebrew/opt/lld/bin:" + env["PATH"]
    make = shutil.which("gmake") or "make"
    flags = ["LLVM=1", "PLATFORM=generic", "PLATFORM_RISCV_XLEN=64",
             "PLATFORM_RISCV_ISA=rv64imafdc_zicsr_zifencei", "REPRODUCIBLE=y",
             "FW_DYNAMIC=n", "FW_JUMP=n", "FW_PAYLOAD=y", f"FW_TEXT_START={hex(BASE)}",
             f"FW_PAYLOAD_OFFSET={hex(PAYLOAD - BASE)}", f"FW_PAYLOAD_FDT_OFFSET={hex(DTB - BASE)}"]
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        with tarfile.open(archive, "r:gz") as tar:
            tar.extractall(tmp, filter="data")
        tree = Path(tmp) / ("opensbi-" + SBI_REV)
        env["GIT_CEILING_DIRECTORIES"] = tmp
        subprocess.run([make, "-s", "-j6", *flags, "FW_PAYLOAD_PATH=" + str(image)],
                       env=env, cwd=tree, check=True)
        binary = tree / "build/platform/generic/firmware/fw_payload.bin"
        require(binary.read_bytes()[PAYLOAD - BASE:] == image.read_bytes(), "unexpected payload placement")
        shutil.copyfile(binary, work / "firmware.bin")
    files = regions(work, linux)
    layout = [(a, p.stat().st_size) for a, p in files]
    validate_layout(layout, size)
    save(work / "boot.json", {
        "test": "linux" if linux else "sbi", "opensbi": SBI_URL, "archive_sha256": SBI_HASH,
        "flags": flags + ["FW_PAYLOAD_PATH=" + image.name], "inputs": hashes(inputs),
        "regions": {p.name: hex(a) for a, p in files}, "outputs": hashes(p for _, p in files),
        "payload_sha256": digest(image), "payload_span": size,
        "tools": {"gcc": version(cc), "dtc": version("dtc"),
                  **{tool: version(shutil.which(tool, path=env["PATH"])) for tool in ("clang", "ld.lld")}},
    })
    return work
