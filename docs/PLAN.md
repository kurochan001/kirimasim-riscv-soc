# Development plan

[Overview](../README.md) · [日本語](PLAN.ja.md) · [Ibex](#ibex) · [FreeRTOS](#freertos) · [CVA6 and xv6](#cva6) · [Linux](#linux) · [Verification](#verification) · [Performance](#performance)

**The goal is to run CVA6 (RV64) in kirimasim from reset through Linux user space and operate a shell over UART.** The first working example runs FreeRTOS on Ibex (RV32). See the [M0–M6 run records](IBEX.md) and the [M7a-1 through M7a-7 results](CVA6.md) for observed behavior. The milestones below define the acceptance tests. We will record results from this project separately from the existing measurements linked below.

## Ibex

### M0 · From reset to the first line of output

The first deliverable is a small SoC that runs from a clean checkout, with tests that detect both success and failure. Start from [W2 in kirimasim-bench](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2/README.md).

1. Pin the Ibex source, commit and checksums from the [W2 RTL manifest](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2-coremark.toml). Record licenses and attribution. Build a separate top using the RAM and MMIO in the [testbench](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2/tb.sv) as a reference. Keep the original benchmark unchanged.
2. Follow the [W2 build script](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/tools/build_w2.py) to build RV32I firmware with the ILP32 ABI. Set up the stack, clear `.bss`, call `main` and report its exit code. Check the ELF layout and load 32-bit little-endian words with `$readmemh`. The initial core configuration disables hardware multiplication and division.
3. Release reset away from the sampling edge. On both instruction and data ports, return exactly one response on the clock after each accepted request. Test back-to-back requests and byte writes separately.
4. [W2](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2/tb.sv#L123-L134) calls `$finish` as soon as it accepts the exit store. In the dedicated top, latch the exit code and stop accepting new requests on both ports from the next clock. On that clock, check the response to the exit store and any fetch accepted alongside it. Check both ports for outstanding requests, duplicate responses and bus errors before deciding the result and ending simulation.
5. **The test passes** when the first fetch is at `0x00100080`, the RAM self-test passes, the console prints a line containing only `HELLO`, the firmware writes zero to the exit register and both ports pass the response checks. Use separate images for a nonzero exit and an infinite loop to exercise the [negative tests](#negative-tests).

| RV32 address | Purpose |
| --- | --- |
| `0x00100000–0x0013ffff` | 256 KiB RAM. Reserve the first 128 bytes for vectors and place `_start` at `0x00100080`. |
| `0x00020000` / `0x00020004` | Character output / exit code |
| `0x00020008` / `0x0002000c` | W2 cycle count / iteration count |
| `0x00020010` / `0x00020018` | M1 bases for `mtime` / `mtimecmp`. Access each 64-bit register in two 32-bit halves. |

See the [Ibex guide](IBEX.md) for the M5 UART registers at `0x00020020`, `0x00020024` and `0x00020028`.

### M1 · Interrupts and exception return

W2 ties `irq_timer_i` low. Drive it high while `mtime >= mtimecmp` and reset the compare value to its maximum. On RV32, read the high, low and high words of the timer and retry if the high words differ. To update the compare register, first write all ones to the low word, then write the new high and low words in that order. For the rollover test, have the testbench initialize the low word just before wraparound and record the starting value. Check that a rollover during the read triggers a retry and that updating the compare value causes no spurious interrupt.

Follow the [Ibex vector layout](https://ibex-core.readthedocs.io/en/latest/03_reference/exception_interrupts.html). Place a branch for synchronous exceptions at the 256-byte-aligned `mtvec` base and a timer interrupt branch at base + `0x1c`. Update the linker script and image generator together so the first 128 bytes that W2 zero-fills can hold vectors. Enable `Zicsr` in builds that use CSR instructions.

Verify the return address after `ecall`. A masked interrupt stays pending, the core takes it after unmasking and updating the compare value clears the request. After repeated timer interrupts and returns via `mret`, the interrupted calculation still produces the expected result.

## FreeRTOS

Start with one hart in M-mode, following the [official RISC-V porting guide](https://www.freertos.org/Using-FreeRTOS-on-RISC-V) and [trap handler](https://github.com/FreeRTOS/FreeRTOS-Kernel/blob/0218bddf1ed7eee464ebfa432f73781d2030312d/portable/GCC/RISC-V/portASM.S). Match `configMTIME_BASE_ADDRESS`, `configMTIMECMP_BASE_ADDRESS`, timer frequency, tick period and ISR stack to the implementation.

| Milestone | Implementation and pass criteria |
| --- | --- |
| M2 · Startup | Start the scheduler with one application task. The task runs, calls `vTaskDelay`, checks that the tick count advanced and exits the simulation. |
| M3 · Preemption | High-priority task A waits two ticks. Lower-priority task B increments a counter without yielding. A timer interrupt preempts B and resumes A. Repeat the test, checking B’s progress and A’s saved values each time. |
| M4 · Task communication | Test queue ordering and message counts, semaphore wakeup, mutual exclusion with mutexes and priority inheritance separately. Exercise timeout paths too. |
| M5 · UART | Keep MMIO character output for diagnostics. Add UART transmit, receive and external interrupts. Send a command from the testbench, check the reply from the task woken by the receive interrupt and verify recovery after overrun. |
| M6 · Verification | Use UVM monitors and a scoreboard to check bus and UART traffic. Use SVA to detect missing or duplicate responses. Drop one response deliberately to test detection. Save coverage for interrupt masks, priorities and wait states. |

The M3 [negative test](#negative-tests) blocks the timer interrupt line. After A starts waiting, verify that the timer reaches the compare value, B’s counter keeps advancing through the final observation window and A stays blocked until the cycle limit. The normal preemption test requires A to resume and verify its saved state and B’s progress.

## CVA6

### M7a · Shared RV64 platform

Start with the [upstream RV64 Linux configuration](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/config/target/fpga_linux_cv64a6/rtl_cfg_pkg.sv) as a candidate. Pin a single-hart RV64GC configuration with M/S/U modes, PMP, Sv39 and caches. Isolate FPGA clock and memory dependencies for simulation. Record the changes and the file list.

**After M1, start M7a-1 and M7a-2 alongside FreeRTOS development.** Use the smallest RV64 system to check elaboration and measure simulation speed early. The following steps make up M7a.

| Step | Checks before running an OS |
| --- | --- |
| M7a-1 · RTL elaboration | Compile and elaborate in kirimasim. Release reset and check the first fetch address. |
| M7a-2 · Minimal RV64 system | Try RAM at `0x80000000`. Check 64-bit arithmetic and loads and stores that exercise the upper 32 bits. Print `HELLO64` over diagnostic MMIO. Take the first [performance measurements](#performance) with a short, fixed workload. |
| M7a-3 · Memory and AXI | Check RAM capacity, image overlap, executable and cacheable regions, bursts, write strobes, successful and failed LR/SC sequences, AMO return values and memory contents after each update. |
| M7a-4 · Privilege modes | Check M→S→U transitions, trap delegation, CSR access rights and PMP denials. |
| M7a-5 · MMU | Check Sv39 translation, instruction and data page faults, and repeated access after a page table change and `sfence.vma`. |
| M7a-6 · Timer and peripherals | Test the CLINT-compatible timer, `rdtime`, S-mode PLIC claim and completion, and 16550-compatible UART transmit and receive separately. Include the MMIO and time checks below. |
| M7a-7 · Performance | Repeat the M7a-2 workload on the shared platform. Record cycles per second, RAM initialization time, peak RSS and configuration changes. |

Once M7a passes, **M7b and M8 can proceed in parallel**. The Linux boot path is independent of the xv6 disk port.

#### MMIO reads with side effects

The candidate sets every [NonIdempotentLength](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/config/target/fpga_linux_cv64a6/rtl_cfg_pkg.sv#L101-L109) to zero, which disables `NonIdemPotenceEn` [when building the configuration](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/include/build_config_pkg.sv#L183). Following the [privileged ISA, 20240411 §2.6.7](https://docs.riscv.org/reference/isa/v20240411/priv/machine.html), mark the regions containing the UART receive register and the [PLIC claim register (§7.1)](https://docs.riscv.org/reference/plic/v1.0.0/plic-claims.html) as non-idempotent. Check cache exclusion and [suppression of speculative reads](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/load_unit.sv#L314-L341) independently.

Test one queued UART byte and one pending PLIC interrupt. For each register, put a load on a mispredicted branch path. Verify that the core discarded that path and the device saw zero reads from it. On the correct path, retrieve the original byte and interrupt ID exactly once each and complete the interrupt with that ID.

#### Reading time and delivering interrupts

The candidate RTL’s [CSR read logic](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/csr_regfile.sv#L894-L910) has no dedicated `CSR_TIME` case. [Unhandled reads](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/csr_regfile.sv#L1186) raise an [illegal instruction exception](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/csr_regfile.sv#L3124-L3131). At M7a-6, execute `rdtime` in S-mode and record whether it traps, the cause and the handler. For the trap path, check that the M-mode handler reads MMIO `mtime`, returns the value and resumes at the next instruction. Compare repeated readings with `mtime` sampled before and after each read and verify that time advances. Test timer interrupt forwarding separately.

### M7b · Reaching the xv6 shell

- Run [xv6 startup](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/start.c) directly in M-mode. Match the UART, PLIC, interrupt IDs and `PHYSTOP` in the [fixed memory map](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/memlayout.h) to the simulated hardware.
- The CVA6 configuration reviewed here has `SstcEn=0`. Replace the `stimecmp` operations at startup and [when rearming the timer](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/trap.c) with an M-mode handler that forwards timer interrupts to S-mode. Use the time source tested in M7a-6. If M-mode emulates `rdtime`, adjust [xv6 trap delegation](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/start.c#L30-L33) and check that the exception reaches M-mode. Check that xv6 can rearm the timer and receive repeated interrupts without OpenSBI.
- The [page table walker](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/cva6_mmu/cva6_ptw.sv#L559-L598) faults when required A/D bits are clear. Set A on leaf PTEs and D on writable leaves in the xv6 port. Verify that permission violations still fault.
- Start with a RAM disk for `fs.img`. The [page allocator](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/kalloc.c#L27-L55) overwrites free pages during initialization. Reserve the page-aligned range `[PHYSTOP, RAM_END)` for the disk, where `RAM_END` is the exclusive upper bound of physical RAM. Check image size and overlap at build time. Map the reserved range read/write in the [kernel page table](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/vm.c#L39-L44). Require the hash of `fs.img` to match the original before and after `kinit()`. Check the same contents through the mapping after paging starts and before the first disk write.
- If using the upstream [virtio-mmio block v2 driver](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/virtio_disk.c), also check cache coherence during DMA and verify completion interrupts. Record all porting patches with each result.

After `init` starts `sh`, send `echo XV6_OK` over UART. Check for a separate line containing only `XV6_OK`, followed by the next prompt.

## Linux

The [January 1, 2027 run](LINUX.md#kernel-entry-in-kirimasim) traced the handoff from OpenSBI to the first Linux instruction in kirimasim. A run the next day [reached the same instruction](LINUX.md#expected-run-time) with the timer setting for Linux. The [M8 timer probe](LINUX.md#sbi-timer-probe-in-kirimasim) has also reached `SBI_TIMER_OK` in kirimasim and covered the M8 conditions below. The M9 PID 1 checks and the M10 shell exchange still need verification in kirimasim.

The [upstream CVA6 Linux guide](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/tutorials/software/linux.md) targets FPGAs. For simulation, preload RAM before releasing reset and run the entire boot sequence on the CPU RTL. Start with one hart and a minimal system that needs neither an SD card nor U-Boot.

### M8 · From OpenSBI to supervisor mode

1. Build the device tree from the same address and interrupt definitions as the RTL. Check the CPU ISA, MMU, RAM, `timebase-frequency`, timer, PLIC, UART and `/chosen/stdout-path` against driver requirements. Advertise only enabled extensions.
2. Bundle a small S-mode test with [OpenSBI Generic](https://github.com/riscv-software-src/opensbi/blob/fe80d69f84c27748957a0d1efc7a10239ce6a2f6/docs/platform/generic.md) using [FW_PAYLOAD](https://github.com/riscv-software-src/opensbi/blob/fe80d69f84c27748957a0d1efc7a10239ce6a2f6/docs/firmware/fw_payload.md). Reset code sets the hart ID and the physical address of the DTB and enters OpenSBI in M-mode.
3. **Acceptance checks** begin in S-mode. Read the DTB and query the SBI version. Verify that OpenSBI can obtain time from the MMIO timer and that S-mode `rdtime` advances, using [TIME CSR emulation](https://github.com/riscv-software-src/opensbi/blob/fe80d69f84c27748957a0d1efc7a10239ce6a2f6/lib/sbi/sbi_emulate_csr.c#L64-L73) when needed.
4. Take the first interrupt scheduled through SBI TIME and set the next deadline to a future absolute time. Check that rearming clears the pending bit with interrupts masked and unmasked, as required by [SBI v3.0 §6.1](https://docs.riscv.org/reference/sbi/_attachments/riscv-sbi.pdf#page=24). Require normal code to make progress with no early reentry. Take the second interrupt when due, clear it and return to normal execution. Record the last PC and privilege mode if the system stalls after the OpenSBI banner.

### M9 · Linux and its first user process

- Switch the payload to an RV64 Linux `Image`. Follow the [Linux boot protocol](https://docs.kernel.org/arch/riscv/boot.html). At kernel entry check S-mode, `a0` holding the hart ID, `a1` holding the DTB physical address, `satp=0` and 2 MiB alignment of the `Image`. Reserve resident firmware and PMP-protected regions. Reject kernel and DTB overlap at build time.
- Build the serial console, timer and interrupt controller drivers into the kernel. Observe the early console, Sv39 activation, handoff to the regular UART driver and timer operation separately. Verify that both the S-mode time source and the monotonic clock read by `/init` in U-mode advance. Size RAM from the image layout and the memory needed after unpacking.
- Put a statically linked `/init` and `/dev/console` in the [built-in initramfs](https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html). The program verifies `getpid() == 1` and checks that `uname` reports `Linux` and `riscv64`. Only then does it print `LINUX_PID1_OK` on its own line and wait. The kernel banner marks an intermediate step.

### M10 · The 64-bit Linux shell

Add a static RV64 BusyBox build to the initramfs. After the same checks as M9, `/init` starts `/bin/sh` on the console. The testbench checks the following sequence.

| Action | Required UART response |
| --- | --- |
| Run continuously from reset | `LINUX_PID1_OK` followed by a shell prompt. |
| Send `uname -m` | A line containing exactly `riscv64`, then another prompt. |
| Send `printf 'SOC_OK_%s\n' 4711` with a new number on each run | For this example, the exact line `SOC_OK_4711` followed by the next prompt. Input echo cannot satisfy this check. |

**Final acceptance** requires a repeatable build and a run from reset in kirimasim. Any panic, unexpected trap or timeout fails the run. The testbench ends simulation on success. Use QEMU for early software checks and Verilator with the same RTL and images to diagnose differences.

## Verification

### Reproducing runs and diagnosing failures

- Starting at M0, separate dependency retrieval, builds, execution and result checks. Expose the same tests through Make and Python. Record RTL, OS, toolchain and kirimasim versions, patches, build configuration, image hashes, commands and seed.
- Start automated regression with short M0–M3 tests. Time the RV64 component tests and M8 before adding them. Run full xv6 and Linux boots explicitly in a longer test window.
- Save a JSON result and console log for each run. Record the expected outcome in `expected`, the actual outcome in `observed` and the test verdict in `verdict`. Include the last event reached, cycle count, wall time and peak RSS.
- Leave full waveforms off by default. Keep recent retired PCs, privilege modes, trap causes, interrupts and MMIO events. On failure, replay the same inputs with waveforms around the event to find the last successful step and the first divergence.

### Negative tests

Classify each run as `PASS`, `FAIL` or `TIMEOUT`. A negative test expecting `TIMEOUT` must reach the specified cycle limit. Set the regression `verdict` to `PASS` only if the outcome matches the expectation, all required events occurred and there were no unexpected errors. Mark unexecuted tests `NOT_RUN` and exclude them from the pass count.

| Test | `expected` | Evidence required to pass |
| --- | --- | --- |
| [M0](#ibex) normal exit | `PASS` | First fetch, RAM self-test, `HELLO`, exit code zero and successful response checks on both ports |
| [M0](#ibex) nonzero exit | `FAIL` | The specific nonzero code, the exit store response and successful checks on both ports |
| [M0](#ibex) infinite loop | `TIMEOUT` | Execution reaches the intended loop and instructions still retire in that range near the cycle limit |
| [M3](#freertos) timer line blocked | `TIMEOUT` | A blocks and stays asleep past the timer deadline. Repeated samples near the cycle limit show B’s counter increasing. |

An early stall or a host timeout can also produce `observed` = `TIMEOUT` in the M3 negative test. Set `verdict` to `FAIL` if the run falls short of the cycle limit or B’s progress cannot be verified. This example shows part of the planned JSON for the expected behavior.

```json
{
  "test": "m3_timer_masked",
  "expected": "TIMEOUT",
  "observed": "TIMEOUT",
  "verdict": "PASS",
  "last_event": "task_b_running",
  "task_a_blocked": true,
  "timer_due": true,
  "cycle_limit_reached": true,
  "task_b_progress": true,
  "task_a_resumed": false
}
```

### Proposed integrations

| Tool | Use in this project |
| --- | --- |
| `kirima-lint` and `kirima-uvm` | Check RTL and testbench code statically and verify bus, interrupt and UART behavior. |
| `kirimasim-formal` and `kirimasim-unr` | Check response and interrupt properties. Distinguish potentially unreachable coverage points from missing stimulus. Preserve assumptions and inconclusive results. |
| `kirimasim-regress` | Compare runs with the same SoC configuration, image and execution settings. |
| `kirima-db` and `kirimasim-vscode` | Map PCs to ELF line information to follow C source, instructions, RTL waveforms and task switches on the same timeline. |

## Performance

These reference measurements are medians for one CoreMark iteration on an Apple M5 Max with kirimasim 0.7.5, `--tier=native` and four-state simulation. They exclude compilation.

| Existing workload | Cycles | Elapsed time | Effective rate |
| --- | ---: | ---: | ---: |
| [Ibex](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/BENCHMARKS.md#ibex-0-7-5) | 433,198 | 1.5546 s | ≈279,000 cycles/s |
| [CVA6 synthesis view](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/BENCHMARKS.md#cva6-0-7-5) | 1,051,805 | 44.793 s | ≈23,500 cycles/s |

**The measured CVA6 configuration is the 32-bit `cv32a65x`.** The SIR and RAM hashes in the [0.7.5 inputs](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-12-29/cva6-coremark-0.7.5.json#L53-L59) match the [earlier measurements](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-11-27/p4-coremark-profile.json#L3053-L3066). The [configuration record](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-11-27/p4-coremark-profile.json#L327-L368) identifies the [RTL with XLEN=32](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/a9adcf481395d3b1355afda40df1c8bde10a0e40/flow/designs/src/cva6/core/include/cv32a65x_config_pkg.sv#L12-L59). These numbers cannot predict RV64 Linux boot time. See the [expected Linux run time](LINUX.md#expected-run-time) for speeds measured on RV64.

Use the same RV64 image and measurement interval at M7a-2 and M7a-7. Keep host conditions, state mode and waveform settings consistent. Time the build, RAM initialization and execution after reset release separately. Divide the cycles in the measured interval by its wall time to obtain cycles per second. From M8 on, record cumulative cycles and wall time from reset release to OpenSBI, kernel entry, PID 1 and the shell response.

kirimasim 0.7.6 cannot resume a long run partway through. Checkpoints are at the proposal stage in the kirimasim plan. We requested periodic saves and a save on exit in [kirimasim#489](https://github.com/kurochan001/kirimasim/issues/489). Once checkpoints are available, compare the retired instruction trace, UART output and verdict after a restore with the corresponding portion of an uninterrupted short run before using checkpoints for diagnosis. Final M10 acceptance still requires a continuous run from reset.
