#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Run the single-hart CVA6 AXI bring-up under kirimasim."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tomllib

import axi_check
import rv64
from sim_common import ROOT, digest, hashes, load, pinned_files, relative, run_sim, save, version

PIN = ROOT / "rtl/cva6/sources.toml"
LOCK = tomllib.loads(PIN.read_text())
BUILD = ROOT / "build/cva6"
SOURCE = BUILD / "source"
DESIGN = BUILD / "design"
SIM = ROOT / "sim/cva6"
PATCH = "cv/verif/patches/hpdcache-bufferable-attribute.patch"
MACROS = "cv/core/include/utils_macros.svh"
CSR = "cv/core/csr_regfile.sv"
MUX_SHA256 = "1d4ade580be35fa12faa6197f14a4bc0058de1c267881289f97e72dc32b5324b"


def sources(download=False):
    for prefix, repo in LOCK["repositories"].items():
        items = [{"path": path.split("/", 1)[1], "sha256": sha}
                 for path, sha in LOCK["hashes"].items() if path.startswith(prefix + "/")]
        pinned_files(dict(repo, files=items), "files", SOURCE / prefix, download)


PATCHED_RTL_SHA256 = "3455221854b3df8e54bd657a4787e68c1a95b96e226908423eea46a5d4f0065d"


def patch_verified():
    # git apply can silently filter paths if a source archive sits below another
    # Git worktree. Pin the resulting RTL in addition to the downloaded patch.
    files = [line[6:] for line in (DESIGN / PATCH).read_text().splitlines()
             if line.startswith("+++ b/rtl/") and "/tb/" not in line]
    content = b"".join((DESIGN / "hp" / path).read_bytes() for path in files)
    return sha256(content).hexdigest() == PATCHED_RTL_SHA256


def prepare():
    sources()
    metadata = DESIGN / "build.json"
    if metadata.exists():
        prepared = load(metadata)
        if prepared["inputs"] == hashes([PIN]) and all(
                (ROOT / path).is_file() and digest(ROOT / path) == sha
                for path, sha in prepared["design"].items()) and patch_verified():
            print("verified prepared RTL")
            return
    if DESIGN.exists():
        shutil.rmtree(DESIGN)
    files = []
    for name in LOCK["hashes"]:
        target = DESIGN / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / name, target)
        if target.suffix in (".v", ".sv"):
            files.append(name)
    # Apply CVA6's pinned HPDcache patch to RTL only. Its separate testbench is unused.
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(DESIGN))
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(key, None)
    subprocess.run(["git", "apply", "--no-index", "--exclude=rtl/tb/*", str(DESIGN / PATCH)],
                   cwd=DESIGN / "hp", env=env, check=True)
    if not patch_verified():
        raise ValueError("HPDcache patch did not produce the expected RTL")
    # IEEE 1800-2023 §20.10 requires a numeric finish_number before the message.
    path = DESIGN / MACROS
    text = path.read_text()
    if text.count('$fatal("') != 1:
        raise ValueError("unexpected ASSERT_FATAL macro")
    path.write_text(text.replace('$fatal("', '$fatal(1, "'))
    entries = ["+incdir+../design/" + d for d in LOCK["include_dirs"]]
    entries.extend("../design/" + name for name in files)
    (DESIGN / "rtl.f").write_text("\n".join(entries) + "\n")
    save(DESIGN / "build.json", {"inputs": hashes([PIN]), "design": design_hashes()})
    print(f"prepared {len(files)} RTL files")


def design_hashes():
    return hashes([DESIGN / "rtl.f", *(DESIGN / name for name in LOCK["hashes"])])


def vector_mux_files(work):
    """Select the direct trap base once, preserving the later debug and interrupt overrides."""
    source = DESIGN / CSR
    if digest(source) != LOCK["hashes"][CSR]:
        raise ValueError("unexpected CVA6 CSR source")
    text = source.read_text()
    start = text.index("    trap_vector_base_o = {mtvec_q")
    end = text.index("    // if we are in debug mode jump", start)
    # Reuse both upstream RHS expressions verbatim. Keep procedural if
    # semantics for an unknown selector rather than merging values with ?:.
    machine, _, _, _, supervisor, *_ = text[start:end].splitlines()
    replacement = ("    if (CVA6Cfg.RVS && trap_to_priv_lvl == riscv::PRIV_LVL_S) begin\n"
                   f"      {supervisor.strip()}\n    end else begin\n"
                   f"      {machine.strip()}\n    end\n\n")
    patched = work / "csr_vector_mux.sv"
    patched.write_text(text[:start] + replacement + text[end:])
    if digest(patched) != MUX_SHA256:
        raise ValueError("unexpected trap vector rewrite")
    entries = (DESIGN / "rtl.f").read_text().splitlines()
    original = relative(source, work)
    if entries.count(original) != 1:
        raise ValueError("expected one CSR source in rtl.f")
    entries[entries.index(original)] = patched.name
    listing = work / "vector_mux.f"
    listing.write_text("\n".join(entries) + "\n")
    return listing, patched


def run(work, args):
    work.mkdir(parents=True, exist_ok=True)
    for name in ("run.json", "result.json"):
        (work / name).unlink(missing_ok=True)
    prepared = load(DESIGN / "build.json")
    if prepared["inputs"] != hashes([PIN]) or prepared["design"] != design_hashes() or not patch_verified():
        raise ValueError("design changed, rebuild it")
    top = "firmware_tb" if work.name in rv64.PRIVILEGED else work.name + "_tb"
    tb = SIM / (top + ".sv")
    inputs = [PIN, tb, DESIGN / "build.json", SIM / "config.svh"]
    markers = None
    if work.name in ("burst", "memory", "platform", *rv64.PRIVILEGED):
        inputs.append(SIM / "axi_ram.svh")
    if work.name != "burst":
        inputs.append(SIM / "core.svh")
    if work.name in rv64.ISA:
        source = rv64.source_for(work.name)
        fw = load(work / "build.json")
        if (fw.get("case", work.name) != work.name or fw["image_sha256"] != digest(work / "ram.hex") or
                fw["elf_sha256"] != digest(work / "firmware.elf") or
                fw["source_sha256"] != hashes([source])):
            raise ValueError("stale RV64 firmware")
        inputs.extend([work / "build.json", work / "ram.hex", source])
        (work / rv64.TRACE).unlink(missing_ok=True)
        if work.name == "platform":
            baseline = ROOT / "docs/results/cva6-m7a-2.json"
            if fw["image_sha256"] != load(baseline)["firmware"]["image_sha256"]:
                raise ValueError("M7a-7 requires the recorded M7a-2 image")
            inputs.append(baseline)
        if work.name in rv64.TIMED:
            markers = dict.fromkeys(["init", "loaded", "release", "exit"], 0)
    listing = DESIGN / "rtl.f"
    if args.vector_mux:
        listing, csr = vector_mux_files(work)
        inputs.extend([listing, csr])
    exe = shutil.which(args.sim)
    if not exe:
        raise ValueError("set KIRIMASIM to the kirimasim executable")
    exe = str(Path(exe).resolve())
    cmd = [exe, "--single-unit", f"--top={top}", "--timescale=1ns/1ps", "+define+SYNTHESIS",
           "--state=4", f"--seed={args.seed}", f"--tier={args.tier}", "--cache-dir=../cache",
           "-f", relative(listing, work), relative(tb, work)]
    if work.name in ("rdtime", "timer", "platform"):
        cmd.insert(5, "+define+CVA6_TIMER")
    if work.name in (*rv64.IO, "platform"):
        cmd.insert(5, "+define+CVA6_IO")
        if work.name == "plic":
            cmd.insert(6, "+define+CVA6_PLIC")
        inputs.append(SIM / "io_devices.svh")
    if work.name == "platform":
        cmd.insert(5, "+define+CVA6_PLATFORM")
    record = {"test": work.name, "configuration": "fpga_linux_cv64a6, RV64, FpgaEn=0, hart 0",
              "revisions": {key: v["revision"] for key, v in LOCK["repositories"].items()},
              "simulator": version(exe), "command": ["kirimasim", *cmd[1:]], "seed": args.seed,
              "inputs": hashes(inputs)}
    if work.name in ("rdtime", "timer", "platform"):
        record["configuration"] += ", mtime at 0x0200bff8, one tick per clock, non-idempotent 0x02000000-0x0200ffff"
    if work.name in (*rv64.IO, "platform"):
        record["configuration"] += ", non-idempotent PLIC and UART, device=" + work.name
    if args.vector_mux:
        record["configuration"] += ", direct trap base selected with if/else"
    record.update(run_sim(cmd, work, args.wall_limit, markers))
    if work.name in rv64.ISA:
        trace = work / rv64.TRACE
        record.update(firmware=fw, timing_ns=markers,
                      commit_sha256=digest(trace) if trace.exists() else None)
    if work.name == "burst":
        record["configuration"] = "AXI RAM unit, 64-bit, fpga_linux_cv64a6 channel types"
    record["events_sha256"] = digest(work / "events.log")
    save(work / "run.json", record)


def evaluate(record, text, trace="", image=""):
    errors = []
    events = [line.split()[1:] for line in text.splitlines() if line.startswith("CVA6 ")]
    if record["host_timeout"] or record["returncode"]:
        errors.append("simulation failed or timed out")
    if record.get("test") in ("burst", *rv64.ISA):
        if record["test"] in rv64.TIMED:
            result = rv64.evaluate(events, trace, record["timing_ns"])
        else:
            result = axi_check.evaluate(record["test"], text, trace, image)
        result["errors"].extend(errors)
        result["verdict"] = "FAIL" if result["errors"] else "PASS"
        result["last_event"] = " ".join(events[-1]) if events else "start"
        if record["test"] in rv64.PRIVILEGED and result["errors"]:
            transfers = [line for line in text.splitlines() if line.startswith("AXI ")]
            if transfers:
                result["last_event"] = transfers[-1]
            if trace.split():
                result["last_commit"] = trace.splitlines()[-1]
        return result
    if len(events) != 1 or len(events[0]) != 5 or events[0][0] != "fetch":
        errors.append("expected exactly one AXI read")
    else:
        _, cycle, addr, length, size = events[0]
        if not cycle.isdecimal() or not 1 <= int(cycle) <= 4096:
            errors.append("invalid fetch cycle")
        if (addr, length, size) != ("0000000080000000", "1", "3"):
            errors.append("expected two 64-bit beats from the boot address")
    return {"last_event": " ".join(events[-1]) if events else "start",
            "verdict": "FAIL" if errors else "PASS", "errors": errors}


def check(work):
    (work / "result.json").unlink(missing_ok=True)
    record = load(work / "run.json")
    if record["inputs"] != hashes(ROOT / p for p in record["inputs"]):
        raise ValueError("inputs changed since simulation")
    events = work / "events.log"
    if digest(events) != record["events_sha256"]:
        raise ValueError("event log changed since simulation")
    if record["test"] != work.name:
        raise ValueError("test mismatch")
    trace = work / rv64.TRACE
    if record.get("commit_sha256") and record["commit_sha256"] != digest(trace):
        raise ValueError("commit trace changed since simulation")
    image = (work / "ram.hex").read_text() if work.name in ("memory", *rv64.PRIVILEGED) else ""
    result = evaluate(record, events.read_text(), trace.read_text() if record.get("commit_sha256") else "", image)
    result.update(expected="PASS", observed="TIMEOUT" if record["host_timeout"] else result["verdict"])
    save(work / "result.json", {**record, **result})
    print(f"{record['test']}: {result['verdict']} ({result['last_event']})")
    if result["errors"]:
        print(f"see {work}/result.json and stderr.log", file=sys.stderr)
    return int(bool(result["errors"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fetch", "build", "run", "check", "all"))
    parser.add_argument("--case", choices=("fetch", "burst", *rv64.ISA), default="fetch")
    parser.add_argument("--cc", default=os.getenv("RISCV_CC") or
                        ("riscv64-elf-gcc" if shutil.which("riscv64-elf-gcc") else "riscv64-unknown-elf-gcc"))
    parser.add_argument("--sim", default=os.getenv("KIRIMASIM", "kirimasim"))
    parser.add_argument("--tier", choices=("vm", "native"), default="vm")
    parser.add_argument("--vector-mux", action="store_true",
                        help="use a private CSR copy with one direct trap base assignment (run/all)")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--wall-limit", type=int, default=180)
    args = parser.parse_args()
    if args.vector_mux and (args.action not in ("run", "all") or args.case == "burst"):
        parser.error("--vector-mux requires a CPU simulation (run or all)")
    if args.wall_limit <= 0:
        parser.error("invalid wall limit")
    work = BUILD / args.case
    if args.action in ("fetch", "all"):
        sources(True)
    if args.action in ("build", "all"):
        prepare()
        if args.case in rv64.ISA:
            rv64.build(work, args.cc)
    if args.action in ("run", "all"):
        run(work, args)
    if args.action in ("check", "all"):
        return check(work)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError, KeyError, struct.error) as exc:
        sys.exit(f"cva6: {exc}")
