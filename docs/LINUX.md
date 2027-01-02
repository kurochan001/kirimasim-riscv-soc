# RV64 Linux boot and console

[日本語](LINUX.ja.md) · [Acceptance criteria](PLAN.md#linux) · [QEMU runs](results/linux-qemu.json)

## Kernel entry in kirimasim

**On January 1, 2027, CVA6 executed the first instruction of Linux 6.18.71 in S-mode.**
We matched the address printed by OpenSBI v1.10 against the CVA6 instruction
and commit traces. The [run record](results/linux-kernel-entry.json) includes
the settings, trace excerpts and SHA-256 hashes.

The [full UART transcript](results/linux-kirimasim-uart.txt) preserves the
`UART tx` bytes from `events.log` in order, with line endings normalized to LF.
The [README illustration](images/kirimasim-rv64-opensbi.svg) renders lines
2–10, 12 and 46–48 of that transcript.

| Observation | Cycle | Evidence |
| --- | ---: | --- |
| First UART byte | 1,751,665 | The `OpenSBI v1.10` banner followed. |
| Return from OpenSBI | 4,405,852 | CVA6 executed `mret` at `0x8000644a` in M-mode. |
| First Linux instruction | 4,405,866 | CVA6 retired `0x5a4d` at `0x80200000` in S-mode. It matches the first two bytes of the loaded `Image`. |
| Last complete instruction trace line | 4,405,998 | The trace continued for 132 cycles after entry. |

Just before the handoff, OpenSBI cleared `satp`, set `a0` to hart ID 0 and
loaded the DTB physical address `0x82200000` into `a1`. The kernel entry
address is aligned to 2 MiB.

The monitor sent **SIGTERM** when it detected kernel entry at 16:00:36 JST.
Buffered trace output accounts for the delay between entry and detection.
The shell runner recorded `simulation error or timeout` in `result.json`
because the process exited with code `-15`. The run recorded
`host_timeout=false` and no fatal diagnostic before the requested stop.

Kernel initialization, the `LINUX_PID1_OK` marker
from PID 1 and the shell exchange remain unverified in kirimasim. The
supervisor timer has a [separate probe](#sbi-timer-probe-in-kirimasim). The
[M9 and M10 checks](PLAN.md#linux) need further evidence.

### Run settings and warnings

- On an Apple M5 Max running macOS, kirimasim 0.7.5 (`6a1240968549`) ran
  in native mode with four-state logic and seed 0. Wall time including
  compilation and shutdown was 8,781.4 seconds (about 2 h 26 min).
- The single-hart `fpga_linux_cv64a6` configuration used RV64, `FpgaEn=0`,
  128 MiB of RAM, one timer tick per clock and the
  [trap vector workaround](CVA6.md#trap-vector-selection). With the current
  setting of one tick every ten clocks, CVA6 [reached the same instruction at
  the same cycle](#expected-run-time).
- The tracer warned once about an empty store address queue. We also
  checked the commit trace for the handoff. Other warnings covered five
  assertion sequences that cannot match, one comparison that is always
  false and 42 format flags.

A local monitor stopped this trial. The standard `make rtl-linux-native`
target continues toward the shell. To inspect the first Linux
instruction and the four preceding instructions in the saved logs, run the
following command.

```sh
grep -B 4 -m 1 '^1 0x0000000080200000 ' build/cva6/linux-native/trace_hart_0_commit.log
```

## SBI timer probe in kirimasim

**On January 2, 2027, `make rtl-sbi` completed in kirimasim 0.7.6.** OpenSBI
entered the S-mode [probe](../firmware/linux/sbi.S), which handled two timer
interrupts, checked rearming with the timer masked and printed `SBI_TIMER_OK`.
The table covers every [M8 condition in the plan](PLAN.md#m8--from-opensbi-to-supervisor-mode).
This test does not load Linux. See the
[run record](results/linux-sbi-kirimasim.json) and the
[full UART transcript](results/linux-sbi-kirimasim-uart.txt).

| M8 check | Evidence in the instruction trace |
| --- | --- |
| Entry to S-mode | `0x80200000` executed at cycle 4,327,880 with `a0=0`, `a1=0x82200000` and `satp=0` |
| DTB read | The first four bytes match the DTB magic number |
| SBI version | `0x03000000` (3.0) |
| Time advances | Two consecutive `rdtime` reads, emulated by OpenSBI, returned `0x10042105c` and `0x100421396` |
| First interrupt | Deadline `0x10042d9fe`, time in the handler `0x10042dfdc` |
| Second interrupt | Deadline `0x10043a61e`, time in the handler `0x10043ab62` |
| Pending bit cleared | The timer bit in `sip` read 0 right after each of the six timer calls |
| Timer masked | After the deadline `0x1004475f6` the timer bit in `sip` read 1 and S-mode took no interrupt. The next timer call cleared the bit |
| Return to normal code | The normal loop ran 16,178 and 16,239 times before the interrupts and once after the last return |

The timer calls covered different interrupt masks. The first three ran with
S-mode interrupts disabled globally (`sstatus.SIE=0`) and the timer interrupt
enabled (`sie.STIE=1`). The other three ran with the timer interrupt itself
masked (`sie.STIE=0`).

The verdict rests on the probe's own checks and the instruction trace evidence
in the table. The Verilator comparison is additional and does not decide it.
All 3,801,355 retired instructions match the
[Verilator run](results/linux-sbi-verilator-masked.json) in privilege mode, address and
encoding. The 2,866 UART bytes, the six changes of the timer interrupt line and
the final cycle, 4,491,947, also match. OpenSBI raised nine exceptions at startup
while probing for CSRs and semihosting.

The run used the four-state VM with seed 0 on an Apple M5 Max. Wall time
including compilation was 13,359.3 seconds (about 3 h 43 min). An
[earlier run that day](https://github.com/kurochan001/kirimasim-riscv-soc/blob/1b6c1810cb14a0a75cb757e86de162c49fcec6f4/docs/results/linux-sbi-kirimasim.json),
before the masked check was added, covered 4,436,455 cycles in 9,803.4 seconds.
Other work was running during both. The warnings
covered one instruction tracer queue, five assertion sequences that cannot
match, one comparison that is always false and 42 format flags.

## Software check in QEMU

The QEMU `virt` machine booted Linux 6.18.71 and started a static BusyBox 1.37 shell.
Two builds produced identical hashes for all four loaded regions. The two shell
tests used different numbers. QEMU verifies the software path only. M8–M10
require separate evidence from kirimasim.

Use Python 3.12+, GNU Make, a RISC-V bare-metal GCC with objcopy, LLVM with
LLD and the device tree compiler. For this check also install
`qemu-system-riscv64`. On Apple Silicon the build checks Homebrew's
`llvm` and `lld` paths. Set `PYTHON` and `RISCV_CC` to override the defaults.

```sh
make qemu-sbi
make qemu-linux
make linux-console
```

The first command exercises an S-mode timer payload. The second checks
the kernel banner, the PID 1 marker, two commands, their exact result lines
and the prompt after each. The third leaves a local interactive shell open.
Try `uname -m`. Press Ctrl-A followed by X to exit QEMU. No network or host
disk is attached. For an already built image use
`python3 tools/linux_qemu.py --interactive --reuse`.

## Image layout

| Physical address | Contents |
| --- | --- |
| `0x80000000` | OpenSBI v1.10 Generic FW_PAYLOAD in 128 MiB of RAM |
| `0x80200000` | S-mode probe or 2 MiB aligned Linux Image |
| `0x82100000` | Reset stub setting a0 to the hart ID and a1 to the DTB |
| `0x82200000` | DTB for one RV64 hart, Sv39, 10 MHz timebase, CLINT, PLIC and UART |
| `0x84000000` | Linux only, external newc initramfs |

The [RISC-V boot protocol](https://docs.kernel.org/arch/riscv/boot.html)
defines the entry registers and alignment. The [initramfs](https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html)
is passed via the device tree so the published kernel binary can remain
unchanged. This leaves the plan's built-in initramfs variant unverified.
The local `/init` requires PID 1, Linux, riscv64 and advancing monotonic time
before printing `LINUX_PID1_OK` and executing `/bin/sh -i`.

The first build downloads pinned OpenSBI and the Alpine v3.23 riscv64
binary packages for linux-lts and busybox-static. Checksums are enforced on
every use. Keep downloads and generated binaries in ignored `build/linux/`.
The exact origins, flags, tools and hashes are saved in `build.json`,
`boot.json` and `qemu.json`. The UART transcript is in `qemu.log`.
The timer probe has a separate `sbi-test/` directory. Use the same cached
packages if the upstream mirror rotates old versions.

## Long RTL runs

**Linux runs advance `mtime` once every ten clocks.** With the earlier setting
of one clock per tick, the [Verilator diagnostic stopped making progress](#timer-interrupts-stall-the-linux-diagnostic).
The simulated clock runs at 100 MHz, so the new rate matches the 10 MHz
timebase in the DTB. `make rtl-sbi` keeps one clock per tick.

The native runner rejects `build/cva6/linux/` inputs prepared with the earlier
setting. Move that directory aside and prepare new inputs with `make rtl-linux`.

Set `KIRIMASIM` as in the [CVA6 instructions](CVA6.md). Run from the repository root.

| Command | Function | Default host limit |
| --- | --- | --- |
| `make rtl-sbi` | OpenSBI and supervisor timer probe | 24 hours |
| `make rtl-linux` | OpenSBI, Linux, PID 1 and shell commands | 72 hours |
| `make linux-status` | Read both live traces and the latest UART lines | Read only |
| `make linux-watch` | Show the progress of the native run on a full screen | Read only |

Set `SBI_RTL_SECONDS` or `LINUX_RTL_SECONDS` when starting a test.
For example, `make rtl-linux LINUX_RTL_SECONDS=604800` gives the host a week.
The independent simulation ceiling is one billion cycles. Allow space for
instruction traces. Each command reuses its own directory under
`build/cva6/{sbi,linux}`. Avoid starting the same test again while it runs.
For a live view run `python3 tools/linux_status.py --follow`. Ctrl-C in
the viewer stops only the viewer. A timestamp shows when the trace changed.
The initial host deadline is approximate. The first UART byte may arrive
well after reset.

Both tests use the M7a direct trap vector rewrite, the four-state VM, seed 0
and a dedicated AXI endpoint. RAM accepts aligned bursts and 32/64-bit atomics.
The single-hart CLINT advances once every ten clocks for Linux and once per
clock for the SBI probe. A minimal 16550-compatible
register model and a PLIC with UART source 10 provide console I/O. These
models cover this board's boot path only. The testbench supplies the two
input lines after separate prompts. The runner checks the completed UART
write, the actual RX bytes, the transcript and the sequence of privilege
modes. `inputs.json` records the inputs and `result.json` records the outcome.
A UART check alone leaves the full [milestone criteria](PLAN.md#linux) open,
including entry register state, timer behavior and unexpected traps.

## Replaying a diagnostic

After preparing a kirimasim run, use `python3 tools/linux_diagnostic.py sbi`
or `python3 tools/linux_diagnostic.py linux`. Each copies that run's exact RAM
and UART bytes and checks hashes in a separate Verilator workspace. Run
one diagnostic at a time because the executable is shared. Read the
output with `python3 tools/linux_status.py --verilator`.

[Verilator 5.054](results/linux-sbi-verilator.json) executed the S payload at
cycle 4,327,879. Two MTIP pulses preceded `SBI_TIMER_OK` and the final
write acknowledgement at cycle 4,436,455. The
[current probe](results/linux-sbi-verilator-masked.json), which also masks the
timer, produced three MTIP pulses and stopped at cycle 4,491,947. The Linux diagnostic entered
S-mode at `0x80200000` at cycle 4,405,865 and printed its early kernel
messages. These counts belong to Verilator. The tracer and testbench
counters differ by one cycle at reset.

### Linux reaches the shell in Verilator

**On January 1, 2027, Linux in Verilator ran from reset to the shell
responses.** With `mtime` advancing once every ten clocks, PID 1 printed
`LINUX_PID1_OK` and the BusyBox shell answered both commands sent over the
UART. The RTL and RAM were those prepared for kirimasim. This is a Verilator
result and does not count toward [M8 through M10](PLAN.md#linux). See the
[record](results/linux-verilator.json).

| Observation | Cycle |
| --- | ---: |
| `0x80200000` executed in S-mode | 4,405,865 |
| `Linux version` printed | 8,036,120 |
| `SCSI subsystem initialized` printed | 151,760,778 |
| `Key type .fscrypt registered` printed | 580,719,978 |
| First user-mode instruction | 585,710,525 |
| `LINUX_PID1_OK` printed | 585,885,466 |
| `riscv64` printed in answer to `uname -m` | 590,616,368 |
| `SOC_OK_237134` printed | 592,915,568 |
| Last prompt write acknowledged, run ended | 593,075,197 |

The simulation took 8,150 seconds (about 2 hours 16 minutes) on a Mac that was
also running other work. Of the 4,984 timer interrupts, one had a deadline that
was already past when it was programmed, by 33 ticks (3.3 µs). The run passed
the check in `tools/linux_diagnostic.py`. Register state at kernel entry and the
absence of unexpected traps were not checked for this run.

The instruction trace expands to about 26 GB, so it is stored compressed as
`trace_hart_0.dasm.zst`. Repeating the check with `--check-only` needs the
expanded `trace_hart_0.dasm`.

### Timer interrupts stall the Linux diagnostic

**With one timer tick per clock, Linux in Verilator never got out of timer
interrupt handling.** With the same RAM and `mtime` advancing once every ten
clocks, the boot went further. Both runs in the table ended partway and neither
executed a user-mode instruction. The
[record](results/linux-verilator-timer.json) covers both.

| Observation (cycle) | One clock per tick | Ten clocks per tick |
| --- | ---: | ---: |
| `Linux version` printed | 8,036,120 | 8,036,120 |
| `VFS: Disk quotas` printed | 97,911,258 | 92,576,766 |
| `SCSI subsystem initialized` printed | 209,038,084 | 151,760,778 |
| `Initialise system trusted keyrings` printed | No | 197,492,944 |
| End of the instruction trace | 365,675,926 | 270,215,359 |

The kernel asks for a timer interrupt every 1 ms. The DTB declares a 10 MHz
timebase, so one tick per clock leaves 10,000 clocks between interrupts. The
measured spacing grew to about 30,600 clocks because handling took longer
than the period.

- No new address was executed after cycle 222,462,445. Of the 4,133 timer
  interrupts since then, 2,636 had a deadline that was already past when it
  was programmed.
- From cycle 240,000,000, all but 10 of the 37,654,809 instructions executed in
  S-mode belonged to interrupt handling. With ten clocks per tick,
  20,143,011 of 21,377,011 were ordinary work.

Linux runs now use the ten-clock setting. The
[shared configuration](../sim/cva6/config.svh) enables it only when
`CVA6_TIMER_DIV10` is defined, so the SBI, M7a and xv6 tests are unchanged.
The preprocessed source matches the one used for the ten-clock run above. A
small testbench in kirimasim confirmed one tick every ten clocks. Verilator has
since [reached the shell](#linux-reaches-the-shell-in-verilator) with this
setting. Its UART and timer events match the experiment in the table through
cycle 270 million. kirimasim has [reached the kernel entry](#expected-run-time)
with this setting. The rest of the boot remains unverified there.

### Expected run time

**Native mode with the [kirimasim#486](https://github.com/kurochan001/kirimasim/issues/486)
fix should finish the shell exchange in about 2.3 days.** This assumes an Apple
M5 Max with no other builds or simulations and fits the default limit of seven
days. We have not timed the kernel itself, so the real figure may differ.

On January 2, 2027, we timed 40,000 cycles of OpenSBI startup before and after
the fix, with and without concurrent assertions. Each speed is the median of
five runs without compilation and startup. Standard output and the commit trace
matched in all four conditions. See the [measurements](results/linux-native-speed.json).

| Condition | Cycles per second | Relative to A | Shell at this speed |
| --- | ---: | ---: | ---: |
| A · before the fix, with assertions | 2,609 | 1.00 | 2.6 days |
| B · after the fix, with assertions | 3,738 | 1.43 | 1.8 days |
| C · before the fix, no assertions | 3,977 | 1.52 | 1.7 days |
| D · after the fix, no assertions | 7,142 | 2.74 | 1.0 day |

One run in condition B then continued to the kernel entry. The first
instruction, `0x5a4d`, retired in S-mode at cycle 4,405,866 with `a0=0`,
`a1=0x82200000` and `satp=0`. The UART output matches the
[earlier record](results/linux-kirimasim-uart.txt) and no concurrent assertion failed.

- **Speed behind the estimate.** The run averaged about 3,010 cycles per second
  through cycle 2.44 million. That is slower than the short measurement, so the
  estimate of 2.3 days uses it.
- **With other work running.** Another test suite then started and the average
  fell to about 680 cycles per second. At that speed the shell exchange would
  take about 10 days and exceed the limit.

The two instruction logs took about 730 MB for 4.41 million cycles. At the
same density, reaching the end of the shell exchange would need about 98 GB.
The native runner stops when free space drops below 25 GiB, so start with about
120 GiB free unless the logs are compressed.

The VM in kirimasim 0.7.6 averaged about 450 and 340 cycles per second including
compilation in two runs of the [SBI timer probe](#sbi-timer-probe-in-kirimasim),
both with other work running. At those rates the default 72 hours covers about
87 to 117 million cycles and the shell exchange would take about 15 to 20 days.

The earlier estimate of 14 days in native mode came from kirimasim 0.7.5 at about
500 cycles per second with other tests running.

### Extending the native run

Once `build/cva6/linux/inputs.json` exists, `make rtl-linux-native` checks
the prepared inputs and starts an independent native run in
`build/cva6/linux-native/`. The RAM and seed stay the same. It chooses a
fresh shell challenge and refuses to overwrite an existing run. The default
limit is seven days including compilation. Use `NATIVE_LINUX_SECONDS` to
set a different initial value. The native runner stops if free disk space
drops below 25 GiB. Check progress with `make linux-status`.

Run `make linux-watch` in another terminal for a progress bar, speed, time
left, stages reached and UART output, refreshed every two seconds. Ctrl-C closes
the view and leaves the test running. The [viewer](../tools/linux_watch.py)
reads only the event log. The bar and the time left take the cycle count of the
[Verilator run](#linux-reaches-the-shell-in-verilator) as 100%. They are a guide
and play no part in the verdict. To play back a finished log in 60 seconds, run
`python3 tools/linux_watch.py <events.log> --replay 60`. Add `--lang ja` for
Japanese labels.

For a running native test, `python3 tools/linux_native.py --extend-to 864000`
sets the **total** limit to ten days from the original start. The monitor
reads the updated limit without resetting the core. It accepts extensions
only. This leaves the cycle limit and the separate VM runs unchanged.
