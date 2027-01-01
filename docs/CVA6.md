# CVA6 run guide and results

[日本語](CVA6.ja.md) · [Plan](PLAN.md#cva6) · [Architecture](ARCHITECTURE.md#cva6)

## M7a-1 first fetch

Use Git, Python 3.12 and [kirimasim](https://github.com/kurochan001/kirimasim#building) on macOS or Linux. Set `KIRIMASIM` to the executable path if needed. Run `make m7a-1` or `python3 tools/cva6.py all`. The first fetch needs no firmware or cross compiler.

| Python action | Work under `build/cva6/` |
| --- | --- |
| `fetch` | Download the [pinned files](../rtl/cva6/sources.toml) to `source/` and verify SHA-256. |
| `build` | Copy the inputs into `design/`, apply the changes below and write `rtl.f` and `build.json`. |
| `run` | Check the prepared files, run kirimasim, and save `fetch/events.log`, `stderr.log` and `run.json`. The default host time limit is 180 seconds. |
| `check` | Verify hashes and the AXI read, then write `fetch/result.json`. |

The [testbench](../sim/cva6/fetch_tb.sv) starts hart 0 in the upstream [RV64 Linux configuration](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/config/target/fpga_linux_cv64a6/rtl_cfg_pkg.sv). It sets `FpgaEn=0` for simulation. The configuration includes M/S/U, Sv39, eight PMP entries, a 16 KiB I-cache and a 32 KiB D-cache. The harness uses behavioral SRAM and holds reset for eight clocks. It accepts the first read on the AXI address channel and stops before sending any data. The test requires a two-beat request with eight bytes per beat at `0x80000000` within 4,096 clocks. An initial write fails.

[Observed on 2027-01-01](results/cva6-m7a-1.json) with kirimasim 0.7.5, VM, four states, seed 0. The address handshake occurred at cycle 260 after reset release, with `ARLEN=1` and `ARSIZE=3`. This checks RTL elaboration and the initial request. Instruction retirement, RAM accesses and OS boots require separate tests. Warnings about constant comparisons, unreachable sequences and display formats remain in the simulator diagnostics.

A separate native run with seed 73 reached the 180-second host limit during compilation. Repeating with `python3 tools/cva6.py run --tier native --seed 73 --wall-limit 900` followed by `python3 tools/cva6.py check` took 336.5 seconds including compilation and produced the same event log as VM seed 0.

## Source selection and changes

- The [CVA6 list](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/Flist.cva6) and [HPDcache list](https://github.com/openhwgroup/cv-hpdcache/blob/84793b6b6729e889f042b9f96d8a3df907843029/rtl/hpdcache.Flist) give 241 RTL files. The lock also covers 13 headers, [CVFPU](https://github.com/openhwgroup/cvfpu/tree/355c388ed0899643d41194aed22d3bd2c09e84b3), its [division unit](https://github.com/pulp-platform/fpu_div_sqrt_mvp/tree/86e1f558b3c95e91577c41b2fc452c86b04e85ac) and the patch below. The upstream files retain their Solderpad and Apache notices and are downloaded separately.
- Apply the RTL portions of [CVA6’s HPDcache patch](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/verif/patches/hpdcache-bufferable-attribute.patch) to provide the bufferable attribute. Exclude its standalone testbench.
- Add the numeric finish argument 1 to `$fatal` in `utils_macros.svh` before its diagnostic string (IEEE 1800-2023 §20.10). The assertion still terminates the run.

## M7a-2 fixed RV64 test

Run `make m7a-2` or `python3 tools/cva6.py all --case hello64`. The `build`, `run` and `check` actions also accept `--case hello64`. Set `RISCV_CC` to a RISC-V ELF GCC with RV64I and LP64 support. The default search order is `riscv64-elf-gcc`, then `riscv64-unknown-elf-gcc`.

The [firmware](../firmware/cva6/hello64.S) uses shifts and additions to carry across bit 31. It stores `0x1234567800000001` at `0x80002000`, fences, loads the word back and checks both halves. The [AXI model](../sim/cva6/hello64_tb.sv) provides 64 KiB at `0x80000000`, one outstanding read burst and one aligned full-width single-beat write. The diagnostic console at `0x10000000` and exit register at `0x10000008` are specific to this test. The model waits for the exit write response. Partial stores, atomics and the platform UART are separate work.

[Three VM runs on 2027-01-01](results/cva6-m7a-2.json) used the same image, seed 0, four states, a single simulation thread and no waveform dump. All three had identical event and retirement logs under `build/cva6/hello64/`. The RAM store and load completed at cycles 304 and 311. After 46 M-mode instructions and `HELLO64` with a newline, exit code 0 arrived at cycle 484. The last retired PC was `0x800000b8`. Five property attempts were pending at shutdown. This short run does not establish assertion coverage.

| Run | RAM initialization | Execution | Cycles/s | Peak RSS in bytes |
| --- | ---: | ---: | ---: | ---: |
| 1 | 1.87 ms | 2.444 s | 198.05 | 382337024 |
| 2 | 1.38 ms | 2.783 s | 173.91 | 382418944 |
| 3 | 1.92 ms | 2.699 s | 179.31 | 382369792 |

Host timing uses a monotonic clock at flushed stdout markers around RAM loading, reset release and exit. Startup includes RTL preparation by the simulator. The JSON separates firmware build, startup, RAM loading, reset and execution. Pipe and scheduling latency affect the measurements. The median was 179.31 cycles/s on an Apple M5 Max with native compilation running concurrently. Use the same image and interval for M7a-7. This interval is too short to project an OS boot time.

## M7a-3 memory and AXI checks

The [host tests](../tests/test_cva6.py) exercise the [image placement helper](../tools/rv64.py) with adjacent regions, out-of-range data and overlaps including zero-filled tails. The fixed test still loads one executable segment into 64 KiB. On startup it checks the actual array size and the upstream configuration functions for execution and caching at the first and last RAM byte and at the two diagnostic register addresses. [The probe passed](results/cva6-memory.json) with the same payload and retirement trace as M7a-2. This checks the configured attributes at those addresses. It does not establish cache behavior or suppression of speculative MMIO reads.

The upstream cache patch is now applied outside parent Git worktree discovery. The runner verifies the resulting contents of all 11 patched RTL files to catch skipped hunks even when Git exits successfully.

Run `make m7a-3`, or run both cases separately. Each accepts `fetch`, `build`, `run` and `check` in place of `all`. Use an RV64IA-capable GCC for the CPU case.

```sh
python3 tools/cva6.py all --case burst
python3 tools/cva6.py all --case memory
```

The [test endpoint](../sim/cva6/axi_ram.svh) accepts one aligned INCR address transaction at a time and buffers one write beat independently. The [host reference](../tools/axi_check.py) reconstructs addresses and updates bytes from accepted transfers. It compares IDs, last flags, responses and RAM contents. It also checks the CPU's load and atomic results in the retirement log. The [RISC-V A extension, Zalrsc and Zaamo](https://docs.riscv.org/reference/isa/unpriv/a-st-ext.html) defines the SC status and the old value returned by AMOs. The [HPDcache adapter](https://github.com/openhwgroup/cv-hpdcache/blob/84793b6b6729e889f042b9f96d8a3df907843029/rtl/src/utils/hpdcache_mem_to_axi_write.sv#L68-L104) selects exclusive writes and AXI atomic operations.

[Results on 2027-01-01](results/cva6-m7a-3.json) used kirimasim 0.7.5, VM and four states. Seeds 0 and 73 gave identical events in each case.

- The [standalone test](../sim/cva6/burst_tb.sv) sent two four-beat writes with opposite address and data arrival orders, each followed by a four-beat read at the top of RAM. The second write used strobes `aa`, `81`, `00` and `3c`. Read and write responses held stable for a total of 20 and 6 stalled cycles respectively. The test finished at cycle 66.
- The [CPU program](../firmware/cva6/memory.S) modified byte, halfword and word lanes to obtain `0xdeadbeefbbccaa88`. The first SC returned 0 and stored `0x1ffffffff`. The bench revoked the second LR reservation. SC returned 1 and RAM retained its value. `amoadd.d` returned `0x1ffffffff` and stored `0x200000001`. `amoswap.d` returned that sum and restored the original mixed value. Exit code 0 arrived at cycle 607 after 70 retired instructions.

The endpoint models a single reservation, 64-bit atomic add and swap, and the transactions above. Other AMOs and multi-hart coherence remain untested. The upstream instruction tracer warned about an empty store address queue. We used the AXI handshakes and direct RAM snapshots for addresses and data, and the commit log for register results. Five property attempts were still pending at exit.

## M7a-4 privilege modes

Run `make m7a-4` for both cases. The [firmware](../firmware/cva6/privilege.S) first uses the same direct-mode entry for M and S traps, then separates the entries with the workaround below. It checks the previous privilege, cause and exception PC before continuing. The [host check](../tools/privilege_check.py) verifies the actual retirement modes, cause reads and AXI traffic. See the [Machine ISA sections on trap delegation and physical memory protection](https://docs.riscv.org/reference/isa/priv/machine.html) and [Supervisor ISA sections on trap CSRs and SRET](https://docs.riscv.org/reference/isa/priv/supervisor.html).

[Recorded on 2027-01-01](results/cva6-m7a-4.json) with kirimasim 0.7.5 in four-state VM mode. Seeds 0 and 73 produced matching event and commit logs for each case.

- **Shared entry passed** at cycle 980 after 189 instructions. MRET entered S and SRET entered U. The S read of `mstatus` and U read of `sstatus` each raised cause 2 in S. U could write and read `0x80002000`. A U load at `0x80004000` raised cause 5 in S with that address in `stval`. No AXI read touched the denied 4 KiB page. U and S environment calls reached S and M respectively with causes 8 and 9.
- **Separate entries failed without the workaround** in `python3 tools/cva6.py all --case split`. This changes only the `stvec` target by eight bytes. The last retired PC was `0x800000b8`, just before the S read of `mstatus`. The last RAM signature was `0x101` at cycle 450. Simulation stopped at 4,665 ns with `kirima-comb-not-converged`, component 23. The same checks apply to both cases.

Both runs ended with five pending property attempts.

### Trap vector selection

The [standalone example](../sim/cva6/vector_repro.sv) uses two combinational blocks. One can read the selected address to save it. The other writes the first address before optionally overriding it. With distinct addresses kirimasim 0.7.5 reports non-convergence at 2 ns even while saving is off. The second command selects the address with mutually exclusive branches and finishes at 4 ns.

```sh
kirimasim --single-unit --top=vector_repro --timescale=1ns/1ps --tier=vm --state=4 --seed=0 sim/cva6/vector_repro.sv
kirimasim --single-unit --top=vector_repro --timescale=1ns/1ps --tier=vm --state=4 --seed=0 +define+VECTOR_MUX sim/cva6/vector_repro.sv
```

`python3 tools/cva6.py all --case split --vector-mux` applies that change to the [direct trap base selection](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/csr_regfile.sv#L3159-L3166) in a private copy under the case directory. The runner checks the SHA-256 of the input and output and records the alternate file list. The debug and interrupt overrides remain in place. Without the flag the original CSR file is used. The simulator itself is unchanged.

[Both cases passed with the workaround](results/cva6-m7a-4-mux.json) for seeds 0 and 73. The shared case retained its original event and retirement logs. The split case retired 181 instructions, recorded causes 2, 2, 5, 8 and 9 and exited with code 0 at cycle 970. Use `--case privilege --vector-mux` to repeat the shared control.

## M7a-5 Sv39

`make m7a-5` runs the executable control followed by the instruction page fault test. Reproduce them separately with `python3 tools/cva6.py all --case mmu-exec` and `python3 tools/cva6.py all --case mmu`. See the [firmware](../firmware/cva6/mmu.S), [host checks](../tools/privilege_check.py) and the [Supervisor ISA sections on Sv39, SFENCE.VMA and scause](https://docs.riscv.org/reference/isa/priv/supervisor.html).

[Runs on 2027-01-01](results/cva6-m7a-5-cvxif.json) used kirimasim 0.7.5 in four-state VM mode. Seeds 0 and 73 gave identical event and retirement logs for each case. The two images differ only in the execute bit of the leaf for `0x40003000`.

- **Executable page passed** in 876 cycles with 113 instructions retired. The S-mode load at `0x40000000` read `0x1111` at physical address `0x80003000`. After replacing the leaf at `0x80008000` and executing `sfence.vma`, the same load read `0x2222` at `0x80004000`. An invalid page load and a read-only page store raised causes 13 and 15. The handler verified each fault address and PC. The CPU executed a return jump at `0x40003000` from physical address `0x80005000` and completed an S environment call. Five property attempts remained pending.
- **Execute disabled passed** at cycle 936 after 124 retired instructions. S-mode recorded causes 13, 15 and 12. For the instruction fault both `stval` and `sepc` held `0x40003000`. There was no AXI read from the denied physical page and no retirement at the target. SRET resumed at the recovery label, then the S environment call reached M. Five property attempts remained pending.

### Why the original test stalled

The [earlier run](results/cva6-m7a-5.json) reached the cycle limit. The frontend delivered cause 12 with zero instruction bits to decode. The [compressed interface driver](https://github.com/openhwfoundation/cva6/blob/2e664004967bc330dc93182ad428fe796c4d38f9/core/cvxif_compressed_if_driver.sv#L47-L57) waited for `compressed_ready`, which the bench held low. The [CV-X-IF compressed and issue interfaces](https://docs.openhwgroup.org/_/downloads/openhw-group-core-v-xif/en/latest/pdf/#page=21) distinguish completion of a request handshake from acceptance of the instruction. The [shared harness](../sim/cva6/core.svh) now signals readiness while rejecting all offloads. The firmware images, CPU configuration and pinned RTL stayed unchanged.

## M7a-6 reading time

Run `make m7a-6-time` or `python3 tools/cva6.py all --case rdtime`. This covers the time read portion of [M7a-6](PLAN.md#cva6). Timer interrupt forwarding, PLIC and UART require separate tests.

The bench uses a CLINT base of `0x02000000` and the `mtime` offset from the [ACLINT CLINT mapping and MTIMER registers](https://github.com/riscvarchive/riscv-aclint/blob/main/riscv-aclint.adoc). It accepts a single 64-bit read at `0x0200bff8`, samples on AXI address acceptance and holds that value through the response. The test counter starts at 2³² and advances once per clock. The 64 KiB timer region is uncached and marked non-idempotent. This case implements the read path only.

The [firmware](../firmware/cva6/rdtime.S) enables and reads back `mcounteren.TM` before entering S. See the [Machine ISA sections on counter enable and machine timer registers](https://docs.riscv.org/reference/isa/priv/machine.html). S brackets each `rdtime a0` with two MMIO reads. On an illegal instruction at this exact probe, M loads `mtime` into `a0`, advances `mepc` by four and executes MRET. The [checker](../tools/privilege_check.py) verifies the opcode in the image, six accepted reads against the retiring loads, the two RAM results and the PC after each return. The handler only emulates this fixed probe.

[Results on 2027-01-01](results/cva6-m7a-6-time.json) with kirimasim 0.7.5, four-state VM, seeds 0 and 73. Both reads trapped to M with cause 2 at `0x80000084` and resumed in S at `0x80000088`. The final S environment call reached M with cause 9. Both runs ended at cycle 625 after 92 retired instructions with five property attempts pending.

| Sample | S before | M returned | S after |
| --- | ---: | ---: | ---: |
| 1 | 4294967676 | 4294967736 | 4294967762 |
| 2 | 4294967794 | 4294967826 | 4294967848 |

With the upstream memory attributes, a control run had the same retirement log but one additional read at cycle 490. Marking the region non-idempotent removed that transfer. These observations do not identify the exact pipeline event that issued it.

## M7a-6 timer interrupt forwarding

Run `make m7a-6-timer` or `python3 tools/cva6.py all --case timer --vector-mux`. The [timer test](../firmware/cva6/timer.S) uses separate M and S handlers and the [trap vector workaround](#trap-vector-selection). The bench implements hart 0's 64-bit `mtimecmp` at `0x02004000` and resets it to all ones. The timer input is high when `mtime >= mtimecmp`. This model covers aligned single-beat reads of both registers and full-width writes to the comparator. Writing `mtime` is outside this test.

With `SstcEn=0`, M can set and clear STIP in `mip`. See the [Machine ISA sections on interrupt registers and the machine timer](https://docs.riscv.org/reference/isa/priv/machine.html). M schedules a deadline 240 ticks after its sample. On MTIP it checks the time, disarms the comparator and sets STIP. S records the interrupt and uses an environment call to ask M to clear STIP and rearm until three notifications have arrived. S verifies that STIP cleared before each SRET.

[Recorded on 2027-01-01](results/cva6-m7a-6-timer.json) in kirimasim 0.7.5, four-state VM. Seeds 0 and 73 produced identical AXI and retirement logs. The host reconstructed each deadline from the accepted transfers and checked all six timer input transitions, the interrupt causes, S-mode pending bits and RAM counts. Both runs retired 492 instructions and exited at cycle 1,645 with code 0. Five property attempts remained pending.

| Round | Compare active | MTIP asserted | M sampled time | MTIP cleared |
| --- | ---: | ---: | ---: | ---: |
| 1 | 420 | 648 | 684 | 699 |
| 2 | 844 | 1072 | 1094 | 1107 |
| 3 | 1214 | 1442 | 1464 | 1477 |

## M7a-6 PLIC, UART and speculative reads

Run `make m7a-6-io` for the two device tests or `make m7a-6` for all four M7a-6 cases. The device commands are `python3 tools/cva6.py all --case plic --vector-mux` and `python3 tools/cva6.py all --case uart`. The [firmware](../firmware/cva6/io.S) runs each probe in S mode. The [device models](../sim/cva6/io_devices.svh) cover a single source and S context, or a polled UART with one queued byte and immediate transmit. Serial bit timing, FIFOs and multi-source arbitration remain untested.

- **PLIC** uses base `0x0c000000`, source 10 and context 1. The threshold initially equals the priority, then falls to zero. The handler verifies external interrupt cause 9 with the interrupt bit set, claims ID 10 at `0x0c201004`, writes the same ID to complete and checks that SEIP cleared. See the [PLIC memory map](https://docs.riscv.org/reference/plic/plic-memory-map.html), [claim](https://docs.riscv.org/reference/plic/v1.0.0/plic-claims.html) and [completion](https://docs.riscv.org/reference/plic/plic-completion.html) sections.
- **UART** uses byte registers at `0x10000000` following the [TL16C550C register summary](https://www.ti.com/lit/ds/symlink/tl16c550c.pdf#page=23). The program sets divisor 1 and 8N1, transmits `0x4b`, reads `0xa5` once and echoes it. Line status changes from `0x61` to `0x60`.

The bench checks cache exclusion and the non-idempotent attribute separately at each consuming register. A taken branch at `0x80000200` skips a load at `0x80000204`. The [host](../tools/io_check.py) requires that load to reach decode, a real misprediction to `0x8000020c`, and no retirement of the skipped load. The correct path writes `0x55` to RAM and fences before the device read. The checker verifies its bus order, lane masks, side effects and load result. No claim or receive read preceded the marker.

[Measured on 2027-01-01](results/cva6-m7a-6-io.json) in kirimasim 0.7.5, four-state VM. Each case produced identical bus and retirement logs for seeds 0 and 73. Both exited with code 0 and five property attempts pending.

| Case | Wrong-path decode | Redirect | RAM marker | Device read | Exit | Retired |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PLIC | 535 | 536 | 560 | 570 | 666 | 90 |
| UART | 459 | 460 | 488 | 498 | 575 | 69 |

## M7a-7 shared platform timing

Run `make m7a-7` for three alternating pairs, or `python3 tools/cva6.py all --case platform` for one shared run. The [benchmark](../tools/cva6_perf.py) writes `build/cva6/performance.json`. It checks the [original image and retirement hashes](results/cva6-m7a-2.json), simulator, state mode, RTL revisions, seed and repeatability of each case's event log before calculating medians.

The [shared bench](../sim/cva6/platform_tb.sv) includes the AXI RAM, timer, PLIC and UART. All three peripheral windows are non-idempotent. The unchanged image uses full-width diagnostic stores at `0x10000000`. Byte accesses at that address still use UART registers. The peripheral functions are exercised separately in M7a-6. This measurement covers their presence during the fixed workload.

[Results on 2027-01-01](results/cva6-m7a-7.json) used an Apple M5 Max, macOS 27.3, kirimasim 0.7.5, four-state VM, seed 0, one simulation thread and no waveforms. Runs were sequential. All six printed `HELLO64`, retired the same 46 instructions and exited with code 0. The timing interval starts at reset release and ends at the diagnostic exit response. Each column below gives its own median of three runs.

| Configuration | Firmware build | RAM init | Cycles | Execution | Cycles/s | Peak RSS in bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Minimal | 37.13 ms | 1.77 ms | 484 | 0.649 s | 745.63 | 382500864 |
| Shared | 36.36 ms | 1.91 ms | 496 | 0.683 s | 726.65 | 381812736 |

The observed rates overlap (681.63–762.22 and 715.74–749.34 cycles/s). Host scheduling affects this short interval. The earlier M7a-2 record included concurrent native compilation. Use these paired observations for the configuration comparison. Neither measurement predicts a kernel boot time.
