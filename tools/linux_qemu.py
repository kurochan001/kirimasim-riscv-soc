#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Software-only preflight of the RV64 payloads. No RTL verdict is produced."""

import argparse
import os
import secrets
import select
import subprocess
import sys
import time

from linux_boot import build, regions
from linux_image import WORK
from rv64 import require
from sim_common import ROOT, digest, hashes, load, save, version


def commands(token):
    require(token.isdecimal() and token.isascii(), "expected a decimal challenge")
    return ("uname -m", f"printf 'SOC_OK_%s\\n' {token}")


def terminal_text(output):
    # BusyBox may send a cursor-position query separately after its prompt.
    return output.decode(errors="replace").replace("\r", "").replace("\x1b[6n", "")


def prompt_ready(text, sent):
    if "\nLINUX_PID1_OK\n" not in text:
        return False
    tail = text.split("LINUX_PID1_OK", 1)[1]
    return tail.endswith("\n# ") and tail.count("\n# ") == sent + 1


def validate(text, token):
    require("Kernel panic" not in text and "FAILED" not in text, "guest failure")
    if token is None:
        require("\nSBI_TIMER_OK\n" in text and "SBI_TIMER_FAIL" not in text, "timer probe failed")
        return "SBI_TIMER_OK"
    uname, marker = commands(token)
    require("Linux version " in text, "missing kernel log")
    require(text.count("\nLINUX_PID1_OK\n") == 1, "missing or repeated PID 1")
    tail = text.split("\nLINUX_PID1_OK\n")[1]
    expected = f"\n# {uname}\nriscv64\n# {marker}\nSOC_OK_{token}\n# "
    require(("\n" + tail).endswith(expected), "missing command, result line or prompt")
    return f"SOC_OK_{token} and next prompt"


def command(work, linux, interactive=False):
    cmd = ["qemu-system-riscv64", "-machine", "virt", "-m", "128M", "-smp", "1",
           "-nographic", "-nic", "none", "-bios", "none"]
    if not interactive:
        cmd.extend(["-monitor", "none", "-serial", "stdio"])
    files = regions(work, linux)
    for addr, path in sorted(files, key=lambda item: item[1].name == "reset.bin"):
        cpu = ",cpu-num=0" if path.name == "reset.bin" else ""
        cmd.extend(["-device", f"loader,file={path.name},addr={hex(addr)}{cpu},force-raw=on"])
    return cmd


def run(linux=True, interactive=False, rebuild=True):
    work = build(linux) if rebuild else WORK if linux else WORK / "sbi-test"
    boot = load(work / "boot.json")
    require(boot["outputs"] == hashes(p for _, p in regions(work, linux)), "stale boot images")
    cmd = command(work, linux, interactive)
    if interactive:
        print("Exit QEMU with Ctrl-A then X.", flush=True)
        os.chdir(work)
        os.execvp(cmd[0], cmd)
    token = str(100000 + secrets.randbelow(900000)) if linux else None
    pending = list(commands(token)) if linux else []
    log = bytearray()
    deadline = time.monotonic() + 90
    result = {"backend": "QEMU software preflight", "qemu": version(cmd[0]), "command": cmd,
              "boot": boot, "token": token, "verdict": "FAIL", "runner": digest(ROOT / "tools/linux_qemu.py")}
    if linux:
        result["images"] = load(work / "build.json")
    with subprocess.Popen(cmd, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as guest:
        try:
            while True:
                remaining = deadline - time.monotonic()
                require(remaining > 0 and select.select([guest.stdout], [], [], remaining)[0], "QEMU timeout")
                chunk = os.read(guest.stdout.fileno(), 4096)
                require(chunk, "guest exited before the expected output")
                log.extend(chunk)
                text = terminal_text(log)
                require("Kernel panic" not in text and "_FAIL" not in text, "guest error")
                if not linux and "\nSBI_TIMER_OK\n" in text:
                    break
                if linux and prompt_ready(text, 2 - len(pending)):
                    if not pending:
                        break
                    guest.stdin.write((pending.pop(0) + "\n").encode())
                    guest.stdin.flush()
            result.update(last_event=validate(text, token), verdict="PASS")
        except ValueError as exc:
            result["error"] = str(exc)
        finally:
            if guest.poll() is None:
                guest.terminate()
                try:
                    guest.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    guest.kill()
    path = work / "qemu.log"
    path.write_bytes(bytes(log).replace(b"\r", b""))
    result["transcript_sha256"] = digest(path)
    save(work / "qemu.json", result)
    print(path.read_text(errors="replace")[-320:])
    require(result["verdict"] == "PASS", result.get("error", "preflight failed"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sbi", action="store_true")
    parser.add_argument("--interactive", action="store_true")
    parser.add_argument("--reuse", action="store_true")
    args = parser.parse_args()
    try:
        run(not args.sbi, args.interactive, not args.reuse)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
