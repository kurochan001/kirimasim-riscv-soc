# Open-source tools approved for kirimasim-riscv-soc

[日本語](OPEN_SOURCE_TOOLS.ja.md) · [README](../README.md) · [AI policy](../AI_POLICY.md)

Verdicts come from RTL behavior observed in kirimasim and from host-side checks. Expected behavior follows the published ISA and privileged specifications, the documented OS boot flow and our own test programs. Output from other simulators or emulators is never an expected value.

The table separates minimum requirements (≥), pinned versions and tested examples. Use each tool only for the purpose listed.

| Tool | Approved use | Conditions and limits | Basis |
| --- | --- | --- | --- |
| kirimasim | Run the Ibex and CVA6 RTL with firmware, xv6 and Linux images and decide M0–M10 verdicts. | Record the kirimasim version, run mode, seed, input hashes and command in the result. The run records use releases 0.7.5 and 0.7.6, and a development build (`5b50a2ec9`) for the speed measurements. These are tested examples, not pins. | [Ibex guide](IBEX.md) · [CVA6 guide](CVA6.md) · [Linux record](LINUX.md#kernel-entry-in-kirimasim) |
| Accellera UVM | Compare UART responses with UVM monitors and a scoreboard in M6. | Verify the SHA-256 of the pinned 2020.3.1 release (`78c06547`), extract it under `build/uvm/` and leave the sources unchanged. | [M6 guide](IBEX.md#m6-uvm-assertions-and-coverage) · [uvm_source.py](../tools/uvm_source.py) |
| QEMU (`qemu-system-riscv64`) | Boot OpenSBI, Linux and a BusyBox shell on the `virt` machine to check the software path before RTL runs. | Attach no network or host disk. Results do not count toward M8–M10 and are never expected values for kirimasim. | [QEMU check](LINUX.md#software-check-in-qemu) · [record](results/linux-qemu.json) |
| Verilator | Replay a Linux boot with the same RAM and UART input prepared for kirimasim to locate where a run stalls. | Check input hashes and run in a separate workspace. Results do not count toward M8–M10 and are never expected values for kirimasim. Version 5.054 in the records is a tested example. | [Replaying a diagnostic](LINUX.md#replaying-a-diagnostic) |
| RISC-V GCC, nm and objcopy, LLVM and LLD, dtc, GNU Make, Perl, host gcc | Build firmware, FreeRTOS, xv6 and Linux images and the DTB. | Pin versions and hashes of the fetched RTL, operating systems and packages. Linux image builds record their sources and tool versions and hashes in `build.json`. | [Ibex](IBEX.md#reproduce-m0) · [xv6](XV6.md#image-build) · [Linux](LINUX.md#software-check-in-qemu) |
| Python ≥ 3.12, unittest, Git | Run the local CI, fetch pinned inputs, decide verdicts and run unit tests. | Unit tests check the verdict logic with synthetic input. They do not replace RTL runs. | [CI guide](CI.md) · [local_ci.py](../tools/local_ci.py) |

## Unlisted uses and source code

Before using an unlisted tool or purpose, [ask the maintainer](https://github.com/kurochan001/kirimasim-riscv-soc/issues/new) and give its name, version, purpose and the evidence it would provide. Use in CI alone does not make its output a basis for expected values.

Permission to run a tool does not include permission to read or port its source. Linux and BusyBox come from the distributor's binary packages, and GPL or LGPL sources are never given to implementers. Follow the [restrictions and approval process for commercial EDA tools](../AI_POLICY.md).
