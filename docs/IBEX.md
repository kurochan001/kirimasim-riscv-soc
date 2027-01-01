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

## M1 interrupts

Run `make m1` or `python3 tools/ibex.py all --suite m1` in the same environment. For separate steps, pass `--suite m1` to the Python `build`, `run` and `check` commands. The firmware targets RV32I + Zicsr and ILP32.

- `timer_bus` checks the reset compare value, low-word rollover, the cycles just before, at and after the deadline, and the interrupt line during rearming. The timer advances by one each clock. A write to either word of `mtime` takes priority over the increment.
- `timer` places the vectors in the first 128 bytes and checks return to the instruction following `ecall`. It sets the low word of `mtime` to `0xfffffffb` and retries a high-low-high read across rollover. The first deadline arrives while interrupts are masked. After enabling delivery, the firmware services three timer interrupts and verifies that the sum of 1 through 150 is 11325.

[Both tests passed on 2027-01-01](results/ibex-m1.json) using the M0 tools, four-state simulation and seed 0. The timer asserted at cycle 183, interrupts were unmasked at 237 and the core accepted timer interrupts at 240, 403 and 566. The final `mret` occurred at 626. The firmware printed `TIMER_OK` and a newline, then exited with code 0 at 1270. A second CPU run with VM seed 73 produced the same event log as native seed 0. The checker tests the event order and allows cycle counts to vary.

## M2 and M3 on FreeRTOS

Run `make m2 m3`. In Python, run `python3 tools/ibex.py all --suite m2` and repeat with `--suite m3`. The short regression `make regress` runs all nine M0–M3 tests. The repository checks in `make ci` work offline.

The first run downloads the MIT license and unmodified [FreeRTOS-Kernel](https://github.com/FreeRTOS/FreeRTOS-Kernel/tree/0218bddf1ed7eee464ebfa432f73781d2030312d) sources according to the [lock file](../firmware/ibex/freertos/sources.toml). See `build/ibex/kernel/<revision>/LICENSE.md` for terms. The [configuration](../firmware/ibex/freertos/FreeRTOSConfig.h) uses one M-mode hart, RV32I + Zicsr, ILP32, static allocation and a 256-word ISR stack. A 1 MHz timer and 500 Hz tick put deadlines 2,000 cycles apart.

[Results on 2027-01-01](results/ibex-m2-m3.json) used the M0 tools, native tier, four states and seed 0.

| Test | Observations and verdict |
| --- | --- |
| M2 `task` | The first task checked tick progress after `vTaskDelay(2)`, printed `TASK_OK` and a newline and exited successfully at cycle 19,282. |
| M3 `preempt` | A at priority 2 waited two ticks at a time. B at priority 1 incremented its counter without yielding. A resumed at cycles 21,680, 25,679 and 29,679 and checked its saved value and B’s progress each time. It printed `PREEMPT_OK` and a newline and exited successfully at 29,793. |
| M3 `blocked` | With the same RAM image and timer delivery blocked, the timer asserted at 19,298. A never resumed. B’s counter reached 6,009 before the expected cycle limit of 60,000. |

M3 compares the two RAM image hashes. The negative test requires A to block, the timer to assert and B to keep making progress near the limit. A host timeout fails the test.

## M4 inter-task communication

Run `make m4` or `python3 tools/ibex.py all --suite m4`. The [firmware](../firmware/ibex/freertos/ipc.c) checks API results and shared data. The host matches retired PCs to ELF symbols to check the order of operations between tasks and the `ecall` traps at context switches.

[Results on 2027-01-01](results/ibex-m4.json) used the M3 environment. All three tests exited with code 0.

| Test | Checks | Exit cycle |
| --- | --- | ---: |
| `queue` | A three-slot queue accepted three distinct values and rejected a fourth send. The receiver checked FIFO order and the remaining count after each read, then timed out on an empty queue after two ticks. | 24,527 |
| `semaphore` | The receiver blocked on an empty binary semaphore, woke when the sender signaled, checked the payload and failed to acquire it again. | 19,328 |
| `mutex` | While the lower-priority task held the lock, the higher-priority task failed to acquire it immediately and blocked. The owner inherited priority 2 and returned to priority 1 after release. The tasks checked that ownership intervals were exclusive. | 23,784 |

## M5 UART and external interrupts

Run `make m5` or `python3 tools/ibex.py all --suite m5`. The [UART](../rtl/ibex/uart.sv) uses 8N1, least significant bit first, with eight clocks per bit. The [driver](../sim/ibex/uart_driver.svh) sends and decodes serial frames at the pins. The diagnostic character register stays at `0x20000`.

| Full-word access | Meaning |
| --- | --- |
| `0x20020` | Read the pending byte or write the TX byte. Empty reads and busy writes return errors. |
| `0x20024` | Bit 0 indicates an unread byte, bit 1 TX ready. Write ones to clear overrun (bit 2) or framing error (bit 3). |
| `0x20028` | Bit 0 enables the RX interrupt. Reading the byte deasserts the interrupt. |

[Both tests passed on 2027-01-01](results/ibex-m5.json). The bus test covers a short glitch, a missing stop bit, selective error clearing and invalid accesses. In the CPU test the [ISR](../firmware/ibex/freertos/uart.c) queued a byte, requested an immediate switch and woke a blocked task. It answered `P` with `OK` and a newline. With RX interrupts disabled, `!` and `#` arrived back to back. The receiver retained `!`, discarded `#` and cleared the overrun flag. After rearming, it answered `?` with `A` and a newline. External traps occurred at cycles 18,760 and 21,686. Exit code 0 arrived at 22,771. Native seed 0 and VM seed 73 produced identical CPU event logs.

## M6 UVM, assertions and coverage

Run `make m6` or `python3 tools/ibex.py all --suite m6`. The [download step](../tools/uvm_source.py) verifies the SHA-256 of [Accellera UVM 2020.3.1](https://github.com/accellera-official/uvm-core/tree/78c06547a2a0a29b3dc9dcafae62b75b2ff61544) and extracts the SystemVerilog sources and Apache-2.0 license under `build/uvm/`. The three cases use a single FreeRTOS image and the VM tier with `UVM_NO_DPI`.

The [passive UVM monitors and scoreboard](../sim/ibex/verification.svh) compare serial transfers with writes and read responses at the UART data register. The testbench controls reset and completion. Four assertions check each port on the next clock after both accepted and absent requests (IEEE 1800-2023 §16.12). The fault injector alters the response valid signal seen by the CPU. An independent procedural monitor checks the same interface.

[Results on 2027-01-01](results/ibex-m6.json) used four states and seed 0.

| Case | Required evidence | Observation |
| --- | --- | --- |
| `verify` | M5 behavior, matching bus counts, scoreboard and coverage | 21,555 instruction and 3,819 data responses, 5 TX bytes, 3 RX bytes, 1 overrun, no mismatch. Exit 0 at cycle 22,774. |
| `drop` | Suppress one data response | Both monitors flagged the missing response at cycle 12. Only `d_response` failed, once. |
| `duplicate` | Repeat one data response in an idle slot | Both monitors flagged the extra response at cycle 13. Only `d_idle` failed, once. |

The two negative cases require exactly the specified fault. Each case saves `coverage.json` under `build/ibex/<case>/`. In `verify` the testbench sampled RX interrupt enable, priority and receiver wait state at three retired firmware markers. The tasks check their priorities and the worker verifies the receiver is blocked. Each of the six bins was hit. This covers the selected states only. Two next-clock property attempts remained pending at shutdown, with all accepted requests accounted for.
