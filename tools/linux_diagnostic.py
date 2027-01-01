#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Cross-check a prepared kirimasim run with Verilator in a separate directory."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys

import cva6
from linux_rtl import commands, defines, serial, stream_hash, validate
from rv64 import require
from sim_common import ROOT, digest, load, save, version

BASE = cva6.BUILD / "diagnostic"


def build_command(name):
    return ["verilator", "--binary", "-j", "6", "--top-module", "linux_tb",
            "--timescale", "1ns/1ps", *("-D" + macro for macro in defines(name == "linux")),
            "-Wno-fatal", "-I../../../sim/cva6", "-f", "vector_mux.f",
            "../../../sim/cva6/linux_tb.sv"]


def prepare(name):
    source = cva6.BUILD / name
    work = BASE / name
    work.mkdir(parents=True, exist_ok=True)
    run = load(source / "inputs.json")
    require(run["test"] == name, "unexpected input set")
    for key, sha in run["inputs"].items():
        require(digest(ROOT / key) == sha, "changed input " + key)
    for file in ("vector_mux.f", "csr_vector_mux.sv"):
        shutil.copyfile(source / file, BASE / file)
    for file in ("ram.hex", "commands.hex", "inputs.json"):
        shutil.copyfile(source / file, work / file)
    with (BASE / "build.log").open("wb") as log:
        subprocess.run(build_command(name), cwd=BASE, stdout=log, stderr=subprocess.STDOUT, check=True)
    with (work / "events.log").open("wb") as log, (work / "stderr.log").open("wb") as err:
        subprocess.run(["../obj_dir/Vlinux_tb"], cwd=work, stdout=log, stderr=err,
                       timeout=run["wall_limit"], check=True)


def check(name):
    work = BASE / name
    run = load(work / "inputs.json")
    files = {"vector_mux.f": BASE, "csr_vector_mux.sv": BASE, "ram.hex": work, "commands.hex": work}
    for key, sha in run["inputs"].items():
        path = Path(key)
        if path.name in files:
            path = files[path.name] / path.name
        else:
            path = ROOT / key
        require(digest(path) == sha, "changed diagnostic input " + key)
    text, rx, stop = serial(work)
    token = run["token"]
    require(stop and "OpenSBI v" in text, "no completed boot test")
    expected = ("\n".join(commands(token)) + "\n").encode() if token else b""
    require(rx == expected, "UART input mismatch")
    marker = validate(text, token)
    events = (work / "events.log").read_text().splitlines()
    timer = [s.split()[1:3] for s in events if s.startswith("MTIP ")]
    if name == "sbi":
        require([v for _, v in timer] == ["1", "0", "1", "0"], "missing timer edges")
    points = {}
    with (work / "trace_hart_0.dasm").open() as trace:
        for label, prefix in [("reset", "0x82100000 M "), ("OpenSBI", "0x80000000 M "),
                              ("payload", "0x80200000 S ")]:
            for line in trace:
                fields = line.split(None, 1)
                if len(fields) == 2 and fields[1].startswith(prefix):
                    points[label] = int(fields[0])
                    break
            require(label in points, "missing " + label)
    points["stop"] = int(next(s.split()[-1] for s in events if s.startswith("RV64 stop ")))
    result = {"backend": version("verilator"), "build": build_command(name), "run": "../obj_dir/Vlinux_tb",
              "revisions": run["revisions"], "configuration": run["configuration"],
              "image": run["boot"], "source_run_inputs": run["inputs"],
              "checker_sha256": digest(Path(__file__)), "cycles": points,
              "timer_edges": len(timer), "last_event": marker, "token": token,
              "outputs": {f: stream_hash(work / f) for f in ("events.log", "trace_hart_0.dasm")}}
    save(work / "diagnostic.json", result)
    print("Verilator", name, points, marker)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=["sbi", "linux"])
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    try:
        if not args.check_only:
            prepare(args.name)
        check(args.name)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
