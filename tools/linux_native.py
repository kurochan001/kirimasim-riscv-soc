#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Run the same Linux RAM on the native tier with an extendable host deadline."""

import argparse
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time

import cva6
from linux_rtl import TRACE, commands, require, stream_hash, verify
from sim_common import ROOT, digest, load, save, version

SOURCE = cva6.BUILD / "linux"
WORK = cva6.BUILD / "linux-native"
RESERVE = 25 * 1024**3


def deadline(work, seconds):
    require(seconds > 0, "use a positive total number of seconds")
    path = work / "limit"
    if path.exists():
        require(seconds > int(path.read_text()), "new deadline must be later")
    temp = work / "limit.tmp"
    temp.write_text(str(seconds) + "\n")
    temp.replace(path)


def prepare(work, seconds):
    run = load(SOURCE / "inputs.json")
    require(run["test"] == "linux" and "--tier=vm" in run["command"], "expected VM Linux inputs")
    for name, sha in run["inputs"].items():
        require(digest(ROOT / name) == sha, "changed input " + name)
    work.mkdir()
    deadline(work, seconds)
    for name in ("vector_mux.f", "csr_vector_mux.sv", "ram.hex"):
        shutil.copyfile(SOURCE / name, work / name)
        key = str((work / name).relative_to(ROOT))
        run["inputs"][key] = run["inputs"].pop(str((SOURCE / name).relative_to(ROOT)))
        require(digest(work / name) == run["inputs"][key], "copy changed " + name)
    run["inputs"].pop(str((SOURCE / "commands.hex").relative_to(ROOT)))
    token = str(100000 + secrets.randbelow(900000))
    expected = ("\n".join(commands(token)) + "\n").encode()
    require(len(expected) < 64, "input overflow")
    path = work / "commands.hex"
    path.write_text("".join(f"{v:02x}\n" for v in expected.ljust(64, b"\0")))
    run["inputs"][str(path.relative_to(ROOT))] = digest(path)
    run["inputs"]["tools/linux_native.py"] = digest(Path(__file__))
    run.update(token=token, test="linux-native", wall_limit=seconds)
    return run, expected


def run_native(seconds):
    exe = shutil.which(os.getenv("KIRIMASIM", "kirimasim"))
    require(exe, "set KIRIMASIM to the kirimasim executable")
    require(shutil.disk_usage(SOURCE).free >= RESERVE, "less than 25 GiB available")
    run, expected = prepare(WORK, seconds)
    args = ["--single-unit", "--top=linux_tb", "--timescale=1ns/1ps", "+define+SYNTHESIS",
            "+define+CVA6_TIMER", "+define+CVA6_IO", "+define+CVA6_PLATFORM", "--state=4",
            "--seed=0", "--tier=native", "--cache-dir=../cache", "-f", "vector_mux.f",
            "../../../sim/cva6/linux_tb.sv"]
    run.update(simulator=version(exe), command=["kirimasim", *args])
    save(WORK / "inputs.json", run)
    start = time.monotonic()
    with (WORK / "events.log").open("wb") as out, (WORK / "stderr.log").open("wb") as err:
        with subprocess.Popen([str(Path(exe).resolve()), *args], cwd=WORK, stdout=out, stderr=err,
                              start_new_session=True) as proc:
            try:
                while proc.poll() is None:
                    limit = int((WORK / "limit").read_text())
                    run["wall_limit"] = limit
                    if time.monotonic() - start >= limit:
                        run["host_timeout"] = True
                        break
                    if shutil.disk_usage(WORK).free < RESERVE:
                        run["disk_limit"] = True
                        break
                    time.sleep(1)
            finally:
                if proc.poll() is None:
                    os.killpg(proc.pid, 9)
                    proc.wait()
    run.setdefault("host_timeout", False)
    run.update(returncode=proc.returncode, wall_seconds=round(time.monotonic() - start, 3))
    run["outputs"] = {n: stream_hash(WORK / n) for n in ("events.log", "stderr.log", TRACE)
                      if (WORK / n).exists()}
    try:
        require(not run.get("disk_limit"), "stopped to retain 25 GiB free")
        run["uart_check"] = verify(WORK, run, expected)
        print(run["uart_check"])
    except (ValueError, OSError) as exc:
        run["error"] = str(exc)
        raise
    finally:
        save(WORK / "result.json", run)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wall-limit", type=int, default=604800)
    parser.add_argument("--extend-to", type=int, help="new total seconds from original start")
    args = parser.parse_args()
    try:
        if args.extend_to is not None:
            require((WORK / "inputs.json").exists() and not (WORK / "result.json").exists(),
                    "expected an unfinished native run")
            deadline(WORK, args.extend_to)
        else:
            run_native(args.wall_limit)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
