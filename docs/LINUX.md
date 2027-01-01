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
