# xv6 on CVA6

[日本語](XV6.ja.md) · [Plan](PLAN.md#cva6) · [Platform](CVA6.md)

## Image build

Run `make m7b-build` with Python 3.12, Git, GNU Make, Perl, a host C compiler named `gcc` and a RISC-V ELF GCC toolchain with RV64GC support. Set `PYTHON` and `RISCV_CC` as needed. The [builder](../tools/xv6.py) verifies the archive of [xv6-riscv at fa2ddcb](https://github.com/mit-pdos/xv6-riscv/tree/fa2ddcb7ca87a77af579380a6eafd5aff163b44f) and its [MIT license](../firmware/xv6/LICENSE). The first build downloads the archive to `build/xv6`. Each build starts from a fresh extraction. QEMU is unnecessary.

Two clean builds with the [recorded tools](results/xv6-build.json) produced identical kernel, filesystem and RAM image hashes. Inspect `build/cva6/xv6/{kernel.elf,fs.img,ram.hex,build.json}`. The image has 107 whole free pages before allocation. The disk contains the xv6 README and five programs, `init`, `sh`, `echo`, `cat` and `ls`.

| Physical range, end excluded | Use |
| --- | --- |
| `0x80000000–0x80080000` | Hart 0 boots at the first byte. Separate RX and RW ELF segments, zero-filled tails and free pages below PHYSTOP. |
| `0x80080000–0x80100000` | 512 blocks of 1024 bytes. The [synchronous driver](../firmware/xv6/ramdisk.c) uses the kernel's identity mapping. |

The [port](../firmware/xv6/cva6.patch) uses eight process slots, enables only UART source 10 at the PLIC and sets A on leaf PTEs and D on writable leaves. The [M-mode handler](../firmware/xv6/machine.S) reads the M7a-6 memory-mapped clock directly, disarms MTIP and forwards STIP. Only an S ecall at the rearm routine can clear STIP and schedule the next tick. U ecalls remain with xv6.

The [offline tests](../tests/test_xv6.py) check placement, overlap including BSS, entry permissions, disk size and the superblock. Runtime checks still include repeated timers, page permissions, disk contents before and after allocator setup and through the live mapping, and the interactive shell test.

## First UART output

Set `KIRIMASIM` as in the [CVA6 guide](CVA6.md). Run `make m7b-banner` and repeat with `python3 tools/xv6_run.py --seed 73`. The [two VM runs](results/xv6-banner.json) used the M7a direct-vector workaround. Both retired 3,830 instructions with identical commit and event logs. Hart 0 started at `0x80000000`, programmed the first timer deadline for 1,000,000 ticks after the MMIO sample, and entered S-mode at `0x80000e60` via MRET. The kernel configured the UART with divisor 3. The [bench](../sim/cva6/xv6_tb.sv) saw the final response for all 24 bytes of `\nxv6 kernel is booting\n\n` at cycle 6,443. This probe stops before `kinit()`. It exercises the UART setup and polling path. UART interrupts and shell input remain unverified.

## Disk integrity probe

`make m7b-disk` runs a separate instrumented kernel. Allow up to 7,200 seconds of host time and three million simulated cycles. The [patch](../firmware/xv6/disk_probe.patch) puts ordered writes to the test register at `0x10000010` around the real `kinit()`. It uses [aligned word stores](../firmware/xv6/fillpage.S) to fill whole pages with the requested byte, including xv6's poison values. The testbench saves the upper half of RAM at each checkpoint. The kernel then builds its page tables, enables paging, reads `satp`, loads every 64-bit word of the disk into register t0, and exits before starting any processes. This target stops at the audit and never writes the disk.

Inspect `build/cva6/xv6-disk/events.log` for the snapshot markers. Once `run.json` is present, `make m7b-disk-check` repeats the [host checks](../tools/xv6_disk_check.py) without launching the simulator. They require the right order of kernel calls, a live Sv39 root, sequential addresses and S-mode loads, three matching SHA-256 hashes, no AXI writes to the reservation and a zero exit. An early snapshot alone does not establish disk integrity after paging.

The [physical snapshots](results/xv6-kinit.json) from cycles 6,700 and 258,690 both match all 524,288 bytes of the original filesystem. The retired S-mode calls bracketed `kinit()`, with no AXI write to the disk through the second marker. Once both snapshots exist, `python3 tools/xv6_disk_check.py --snapshots-only` verifies this phase even while later stages run. It leaves the mapped check and the overall verdict open.

The [completed disk probe](results/xv6-disk.json) read all 65,536 words through the Sv39 mapping in S-mode with `satp=0x800000000008007f`. The 524,288 bytes matched `fs.img` and both snapshots. No AXI write entered the reserved range. The probe exited with code 0 at cycle 670,746 after 3,547 seconds of host time. It stopped before `init`.

## Isolated kernel probes

Run `make m7b-timer` and `make m7b-permissions`. To repeat a case with a different seed, run `python3 tools/xv6_probe.py timer --seed 73` followed by `python3 tools/xv6_probe_check.py timer`. Substitute `permissions` for both case names. Each probe uses a fresh xv6 tree, a filesystem with no user executables, and the same direct-vector workaround as the banner test. These probes stop before the scheduler.

The [timer patch](../firmware/xv6/timer_probe.patch) shortens the interval from 1,000,000 to 4,096 ticks, initializes the process table, traps and PLIC, then waits for three interrupts. The checker requires each MTIP edge, compare disarm, entry through `kernelvec`, `kerneltrap`, `clockintr` and `wakeup`, the tick counter write and an S ecall from the designated rearm address. A first attempt with WFI resumed at the wait instruction after the third SRET and waited for a fourth interrupt. It exited with STIP set. The probe now polls the counter and still requires exactly three increments and a cleared STIP.

The [permission probe](../firmware/xv6/permissions.c) replaces the kernel entry in `main.c` and supplies empty intermediate tables in BSS. The port's `mappages()` and `walk()` construct and check the leaves for text, data, MMIO and two aliases. The [S-mode fault handler](../firmware/xv6/permissions.S) checks `scause`, `stval` and `sepc`. An attempted store through the read-only alias at `0x80071000` must fault and leave the original word unchanged. An instruction fetch from the writable, non-executable page at `0x80070000` must fault too.

The [kirimasim VM results](results/xv6-probes.json) for seeds 0 and 73 agree on each case’s commit and event hashes. The timer probe exited at cycle 21,363 with ticks 1, 2 and 3, the pending bit clear, and source 10 enabled with priority 1 and threshold 0. The permission probe exited at cycle 6,901 after the store and instruction page faults (causes 15 and 12). These checks exercise the S-mode memory access allowed by the startup PMP rule. They do not exercise user process creation.

## UART shell criterion

The [console checker](../tools/xv6_console.py) reads accepted UART events from a log. Run `python3 tools/xv6_console.py events.log`. It requires the banner, the init announcement and the first prompt before the UART receives `echo XV6_OK` and a newline. The command echo must follow the corresponding input bytes. A separate `XV6_OK` line and a new prompt must then appear. The [synthetic fixtures](../tests/test_xv6_console.py) exercise this criterion. The banner-only RTL log is rejected. A live shell transcript remains to be collected.

Run `make m7b-shell` with a 24-hour host limit (override with `XV6_SHELL_SECONDS`) and a six-million-cycle simulation limit. The kernel uses the [page fill](../firmware/xv6/fillpage.patch) and an [aligned copy path](../firmware/xv6/copy.patch) for disjoint buffers. The [UART model](../sim/cva6/xv6_serial.svh) raises receive and transmit interrupts through PLIC source 10. It offers the command after the first prompt. Check `build/cva6/xv6-shell/events.log` during execution and `result.json` once the run ends. Use `make m7b-shell-check` to replay the verdict, which also requires user-mode execution and acknowledgement of the final prompt.

### How far the stopped run got

The 2027-01-01 shell run was stopped by request while `init` was opening the console. It was still making progress at that point. See the [run record](results/xv6-shell-progress.json).

| Trace cycle | Activity in `init` |
| ---: | --- |
| 1,341,071 | First user-mode instruction |
| 1,341,118–1,627,081 | `open("console")` failed because the device file did not exist yet |
| 1,627,136–2,348,180 | `mknod` created the device file in about 721,000 cycles |
| 2,348,214 | Second `open("console")` began |
| 2,392,865 | Last complete trace line |

The `init: starting sh` message, the start of `sh` and the command response remain unverified. The run advanced about 225 cycles per second, so the six-million-cycle limit corresponds to about 7.4 hours. Whether the shell exchange fits within that limit is also unverified.
