# RV64 Linux console

[日本語](LINUX.ja.md) · [Acceptance criteria](PLAN.md#linux) · [QEMU runs](results/linux-qemu.json)

## Software check on the host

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

Set `KIRIMASIM` as in the [CVA6 instructions](CVA6.md). Run from the repository root.

| Command | Function | Default host limit |
| --- | --- | --- |
| `make rtl-sbi` | OpenSBI and supervisor timer probe | 24 hours |
| `make rtl-linux` | OpenSBI, Linux, PID 1 and shell commands | 72 hours |
| `make linux-status` | Read both live traces and the latest UART lines | Read only |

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
The single-hart CLINT advances once per clock. A minimal 16550-compatible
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
write acknowledgement at cycle 4,436,455. The Linux diagnostic entered
S-mode at `0x80200000` at cycle 4,405,865 and printed its early kernel
messages. These counts belong to Verilator. The tracer and testbench
counters differ by one cycle at reset.

### Extending the native run

Once `build/cva6/linux/inputs.json` exists, `make rtl-linux-native` checks
the prepared inputs and starts an independent native run in
`build/cva6/linux-native/`. The RAM and seed stay the same. It chooses a
fresh shell challenge and refuses to overwrite an existing run. The default
limit is seven days including compilation. Use `NATIVE_LINUX_SECONDS` to
set a different initial value. The native runner stops if free disk space
drops below 25 GiB. Check progress with `make linux-status`.

For a running native test, `python3 tools/linux_native.py --extend-to 864000`
sets the **total** limit to ten days from the original start. The monitor
reads the updated limit without resetting the core. It accepts extensions
only. This leaves the cycle limit and the separate VM runs unchanged.
