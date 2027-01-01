# Running Ibex and reading the results

[日本語](IBEX.ja.md) · [Development plan](PLAN.md#ibex) · [Architecture](ARCHITECTURE.md#ibex)

## Reproduce M0

On macOS or Linux, use Python 3.12, [kirimasim](https://github.com/kurochan001/kirimasim#building), and a RISC-V ELF GCC toolchain with RV32I / ILP32 support and nm. Make is optional. The runner looks for `riscv64-elf-gcc` and then `riscv64-unknown-elf-gcc`. Set `KIRIMASIM` and `RISCV_CC` to absolute executable paths if needed.

```sh
make m0
# Equivalent Python command
python3 tools/ibex.py all
```

| Step | Make | Python | What happens |
| --- | --- | --- | --- |
| Fetch | `make fetch` | `python3 tools/ibex.py fetch` | Verify the 37 pinned RTL files by SHA-256. Fetch from GitHub on first use or set `IBEX_SOURCE` to a directory containing the Verilog files. |
| Build | `make build` | `python3 tools/ibex.py build` | Check ELF format, load ranges, entry and stack. Fill BSS with 0xa5 in the image to exercise startup clearing. |
| Run | `make run` | `python3 tools/ibex.py run` | Record logs for the bus test and three firmware images. |
| Check | `make check` | `python3 tools/ibex.py check` | Evaluate the previous run and return status 1 if any test fails. |

Look in `build/ibex/<case>/`. The runner records retired PCs, privilege modes, MMIO and traps in `events.log` and simulator diagnostics in `stderr.log`. The checker extracts just the console bytes into `console.log` and writes settings, image hashes, observations, verdict, wall time and peak RSS to `result.json`. Wall time includes simulator startup and compilation. Rerunning a case replaces its files.

To run just the loop test, use `python3 tools/ibex.py all --case spin --tier vm --seed 0 --cycles 2048`. The default host time limit is 180 seconds per case. Use `--wall-limit` to change it. A host timeout always fails the test.

## M0 observations

2027-01-01, macOS arm64, kirimasim 0.7.5 (6a1240968549), four-state, seed 0, GCC 16.2.0. The single Ibex hart had RV32M and the writeback stage disabled. Cycles start at reset release. The bus ran on the VM tier and the CPU on the native tier. [Run record](results/ibex-m0.json)

| Test | Observation | Verdict |
| --- | --- | --- |
| bus | Back-to-back requests on both ports, byte write, out-of-range errors and response to a fetch accepted alongside exit | PASS |
| hello | `HELLO` and a newline, exit code 0 at cycle 103 | PASS |
| nonzero | Exit code 7 at cycle 52 | PASS |
| spin | Loop still retiring at cycle 2047, stopped at 2048 | PASS |

All three CPU tests fetched `0x00100080` first, received `0x00040117` and passed the RAM self-test. [Negative tests](PLAN.md#negative-tests) require evidence of the intended failure.

## Sources

The [lock file](../rtl/ibex/sources.toml) uses the RTL entries from the [W2 manifest](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2-coremark.toml). The clock gate and core wiring follow the W2 testbench (kirimasim-bench Authors, Apache-2.0 WITH LLVM-exception). [OpenROAD’s snapshot](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/404977691e8496126a607dba4398b91b5a770326/flow/designs/src/ibex) is a Verilog conversion of Ibex 77d80100 by lowRISC contributors, licensed under [Apache-2.0](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/404977691e8496126a607dba4398b91b5a770326/flow/designs/src/ibex/LICENSE). The runner downloads unmodified RTL separately.
