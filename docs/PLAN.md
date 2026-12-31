# Development plan

[Overview](../README.md) · [日本語](PLAN.ja.md) · [Ibex](#ibex) · [FreeRTOS](#freertos) · [CVA6 and xv6](#cva6) · [Linux](#linux) · [Verification](#verification) · [Performance](#performance)

**The goal is to run CVA6 (RV64) in kirimasim from reset through Linux user space and operate a shell over UART.** Our first working example will run FreeRTOS on Ibex (RV32). All milestones are open. We will record results from this project separately from the existing measurements linked below.

## Ibex

### M0 · From reset to the first line of output

The first deliverable is a small SoC that runs from a clean checkout, with tests that detect both success and failure. Start from [W2 in kirimasim-bench](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2/README.md).

1. Pin the Ibex source, commit and checksums from the [W2 RTL manifest](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2-coremark.toml). Record licenses and attribution. Build a separate top using the RAM and MMIO in the [testbench](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/workloads/w2/tb.sv) as a reference. Keep the original benchmark unchanged.
2. Follow the [W2 build script](https://github.com/kurochan001/kirimasim-bench/blob/b7fa802500d20eff0cac44a2159b1ba0537c25d2/tools/build_w2.py) to build RV32I firmware with the ILP32 ABI. Set up the stack, clear `.bss`, call `main` and report its exit code. Check the ELF layout and load 32-bit little-endian words with `$readmemh`. The initial core configuration disables hardware multiplication and division.
3. Release reset away from the sampling edge. On both instruction and data ports, return exactly one response on the clock after each accepted request. Test back-to-back requests and byte writes separately.
4. **The test passes** when the first fetch is at `0x00100080`, the RAM self-test passes, the console prints a line containing only `HELLO` and the firmware writes zero to the exit register. Use separate images with a nonzero exit and an infinite loop to verify that the runner distinguishes failure from timeout.

| RV32 address | Purpose |
| --- | --- |
| `0x00100000–0x0013ffff` | 256 KiB RAM. Reserve the first 128 bytes for vectors and place `_start` at `0x00100080`. |
| `0x00020000` / `0x00020004` | Character output / exit code |
| `0x00020008` / `0x0002000c` | W2 cycle count / iteration count |
| `0x00020010` / `0x00020018` | Proposed M1 bases for `mtime` / `mtimecmp`. Access each 64-bit register in two 32-bit halves. |

### M1 · Interrupts and exception return

W2 ties `irq_timer_i` low. Drive it high while `mtime >= mtimecmp` and reset the compare value to its maximum. On RV32, read the high, low and high words of the timer and retry if the high words differ. To update the compare register, first write all ones to the low word, then write the new high and low words in that order. Test low-word rollover and check for spurious interrupts during updates.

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

The M3 regression also blocks the interrupt line in a negative test. Stop at the cycle limit if A never resumes. Only a run that shows A resuming can pass the preemption check.

## CVA6

### M7a · Shared RV64 platform

Start with the [upstream RV64 Linux configuration](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/config/target/fpga_linux_cv64a6/rtl_cfg_pkg.sv) as a candidate. Pin a single-hart RV64GC configuration with M/S/U modes, PMP, Sv39 and caches. Isolate FPGA clock and memory dependencies for simulation. Record the changes and the file list.

| Area | Checks before running an OS |
| --- | --- |
| Core and bus | Elaborate the RTL and release reset. Check 64-bit arithmetic, loads and stores that exercise the upper 32 bits, LR/SC, AMOs, bursts and write strobes against expected results. |
| Privilege and MMU | Check M→S→U transitions, trap delegation, PMP denials, Sv39 translation, instruction and data page faults, and repeated access after `sfence.vma`. |
| Time and interrupts | Test the CLINT-compatible timer, the `rdtime` read path, S-mode PLIC claim and completion, and 16550-compatible UART transmit and receive independently. |
| Memory | Try RAM starting at `0x80000000`. Check capacity, executable and cacheable regions, and image overlap. Measure initialization time and host memory use. |

Once M7a passes, **M7b and M8 can proceed in parallel**. The Linux boot path is independent of the xv6 disk port.

### M7b · Reaching the xv6 shell

- Run [xv6 startup](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/start.c) directly in M-mode. Match the UART, PLIC, interrupt IDs and `PHYSTOP` in the [fixed memory map](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/memlayout.h) to the simulated hardware.
- The CVA6 configuration reviewed here has `SstcEn=0`. Replace the `stimecmp` operations at startup and [when rearming the timer](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/trap.c) with an M-mode handler that forwards timer interrupts to S-mode. The [page table walker](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/cva6_mmu/cva6_ptw.sv#L559-L598) faults when required A/D bits are clear. Set A on leaf PTEs and D on writable leaves in the xv6 port. Verify that permission violations still fault.
- Start with a RAM disk driver backed by `fs.img`. If using the upstream [virtio-mmio block v2 driver](https://github.com/mit-pdos/xv6-riscv/blob/fa2ddcb7ca87a77af579380a6eafd5aff163b44f/kernel/virtio_disk.c), also check cache coherence during DMA and verify completion interrupts. Record all porting patches with each result.

After `init` starts `sh`, send `echo XV6_OK` over UART. Check for a separate line containing only `XV6_OK`, followed by the next prompt.

## Linux

The [upstream CVA6 Linux guide](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/tutorials/software/linux.md) targets FPGAs. For simulation, preload RAM before releasing reset and run the entire boot sequence on the CPU RTL. Start with one hart and a minimal system that needs neither an SD card nor U-Boot.

### M8 · From OpenSBI to supervisor mode

1. Build the device tree from the same address and interrupt definitions as the RTL. Check the CPU ISA, MMU, RAM, `timebase-frequency`, timer, PLIC, UART and `/chosen/stdout-path` against driver requirements. Advertise only enabled extensions.
2. Bundle a small S-mode test with [OpenSBI Generic](https://github.com/riscv-software-src/opensbi/blob/fe80d69f84c27748957a0d1efc7a10239ce6a2f6/docs/platform/generic.md) using [FW_PAYLOAD](https://github.com/riscv-software-src/opensbi/blob/fe80d69f84c27748957a0d1efc7a10239ce6a2f6/docs/firmware/fw_payload.md). Reset code sets the hart ID and the physical address of the DTB and enters OpenSBI in M-mode.
3. **The test passes** when the S-mode test reads the DTB, queries the SBI version, takes an interrupt scheduled through SBI TIME, rearms the timer and resumes execution. Record the last PC and privilege mode if the system stalls after printing the OpenSBI banner.

### M9 · Linux and its first user process

- Switch the payload to an RV64 Linux `Image`. Follow the [Linux boot protocol](https://docs.kernel.org/arch/riscv/boot.html). At kernel entry check S-mode, `a0` holding the hart ID, `a1` holding the DTB physical address, `satp=0` and 2 MiB alignment of the `Image`. Reserve resident firmware and PMP-protected regions. Reject kernel and DTB overlap at build time.
- Build the serial console, timer and interrupt controller drivers into the kernel. Observe the early console, Sv39 activation, handoff to the regular UART driver and timer operation separately. Size RAM from the image layout and the memory needed after unpacking.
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
- Start automated regression with short M0–M3 tests. Time the RV64 component tests and M8 before adding them. Run full xv6 and Linux boots explicitly in a longer test window. Label unexecuted cases `NOT_RUN`.
- Save a JSON result and console log for each run. Distinguish `PASS`, `FAIL` and `TIMEOUT`. Record the last milestone reached, cycle count, wall time and peak RSS. Require all expected observations alongside the exit status.
- Leave full waveforms off by default. Keep recent retired PCs, privilege modes, trap causes, interrupts and MMIO events. On failure, replay the same inputs with waveforms around the event to find the last successful step and the first divergence.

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

**The measured CVA6 configuration is the 32-bit `cv32a65x`.** The SIR and RAM hashes in the [0.7.5 inputs](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-12-29/cva6-coremark-0.7.5.json#L53-L59) match the [earlier measurements](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-11-27/p4-coremark-profile.json#L3053-L3066). The [configuration record](https://github.com/kurochan001/kirimasim/blob/ae8da52db880ebe3291d71e5735296683cb8374c/docs/measurements/2026-11-27/p4-coremark-profile.json#L327-L368) identifies the [RTL with XLEN=32](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/a9adcf481395d3b1355afda40df1c8bde10a0e40/flow/designs/src/cva6/core/include/cv32a65x_config_pkg.sv#L12-L59). These numbers cannot predict RV64 Linux boot time.

Measure a short, fixed RV64 workload at M7a. From M8 on, record cumulative cycles and wall time to OpenSBI, kernel entry, PID 1 and shell response. Account for build time separately and keep waveform settings, state mode and host conditions consistent across comparisons.
