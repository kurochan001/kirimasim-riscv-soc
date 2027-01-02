# kirimasim-riscv-soc

We use AI to assist development. People decide specifications and acceptance. [AI policy 1.1](AI_POLICY.md)

[Documentation](docs/README.md) · [Architecture](docs/ARCHITECTURE.md) · [Development plan](docs/PLAN.md) · [CI guide](docs/CI.md) · [FAQ](docs/FAQ.md) · [Glossary](docs/GLOSSARY.md) · [日本語](README.ja.md)

[![CI](https://github.com/kurochan001/kirimasim-riscv-soc/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/kurochan001/kirimasim-riscv-soc/actions/workflows/ci.yml?query=branch%3Amain)
[![AI policy](https://github.com/kurochan001/kirimasim-riscv-soc/actions/workflows/ai-policy.yml/badge.svg?branch=main)](https://github.com/kurochan001/kirimasim-riscv-soc/actions/workflows/ai-policy.yml?query=branch%3Amain)
[![Apache-2.0 WITH LLVM-exception](https://img.shields.io/badge/license-Apache--2.0%20WITH%20LLVM--exception-blue)](LICENSE)

[![Ibex M0–M6 verified](https://img.shields.io/badge/Ibex-M0--M6%20verified-276749)](docs/PLAN.md)
[![RV64 Linux kernel entry observed](https://img.shields.io/badge/RV64%20Linux-kernel%20entry%20observed-276749)](docs/LINUX.md#kernel-entry-in-kirimasim)
[![Target simulator · kirimasim](https://img.shields.io/badge/simulator-kirimasim-1f497d)](https://github.com/kurochan001/kirimasim)
[![Ibex RV32 target · FreeRTOS](https://img.shields.io/badge/Ibex%20RV32%20target-FreeRTOS-276749)](docs/PLAN.md#freertos)
[![CVA6 RV64 targets · xv6 and Linux](https://img.shields.io/badge/CVA6%20RV64%20targets-xv6%20%2B%20Linux-1f497d)](docs/PLAN.md#linux)

### Use of commercial simulators and other commercial EDA tools

Commercial software licenses may restrict reverse engineering, use of a product to develop competing products, and publication of comparisons and evaluation results.

To avoid license violations, keep development independent and make verification reproducible, this project prohibits the following activities regardless of the license terms of any individual product.

- Running commercial simulators or other commercial electronic design automation (EDA) tools for the purpose of development, investigation, comparison, or verification within this project
- Comparing behavior, performance or results with those of these products
- Reverse engineering these products or investigating how they work internally
- Asking a third party to perform any of the above activities
- Using or posting output or diagnostics from these products

This prohibition also covers third-party results, anonymized excerpts and summaries. Sharing this material through file attachments or external links is also prohibited.

Base implementation and verification on published standards and specifications, minimal examples you create to reproduce the behavior, analytical solutions, independent reference models and [open-source tools approved by the project](docs/OPEN_SOURCE_TOOLS.md).

## Project overview

The goal is to boot **64-bit Linux on CVA6 RTL in [kirimasim](https://github.com/kurochan001/kirimasim)** and run commands over a simulated UART.

**CVA6 executed the first instruction of Linux 6.18.71 in kirimasim.** On January 1, 2027, OpenSBI handed control to the kernel. CVA6 retired the instruction at `0x80200000` in S-mode at cycle 4,405,866. We requested a stop at kernel entry. Completion of kernel initialization, PID 1 and the shell remain unverified in kirimasim. [Run details and warnings](docs/LINUX.md#kernel-entry-in-kirimasim) · [Trace excerpts and settings](docs/results/linux-kernel-entry.json)

On January 2, 2027, CVA6 reached the same instruction at the same cycle with the [timer setting for Linux](docs/LINUX.md#timer-interrupts-stall-the-linux-diagnostic). We expect the shell exchange to take [about 2.3 days in native mode](docs/LINUX.md#expected-run-time). That estimate assumes no other heavy work on the Mac and the [kirimasim#486](https://github.com/kurochan001/kirimasim/issues/486) fix, which is not in 0.7.6. With the same RTL and RAM contents, Verilator [completed the shell exchange](docs/LINUX.md#linux-reaches-the-shell-in-verilator). That result does not count as a pass.

We verified Ibex M0–M6 and CVA6 M7a-1 through M7a-7 in kirimasim. On Ibex, FreeRTOS handled interrupts, exchanged data and recovered from a UART overrun. UVM and SVA checked responses. CVA6 stored and loaded a 64-bit value and printed `HELLO64`. The [xv6 kernel](docs/XV6.md) printed its boot banner. The xv6 shell remains unverified.

- Follow the [Ibex run guide](docs/IBEX.md) and run `make regress` for M0–M3, then `make m4 m5 m6` for communication and fault injection.
- Follow the [CVA6 run guide](docs/CVA6.md) and run `make m7a-1` for the first fetch and `make m7a-2` for the fixed RV64 test. Run `make m7a-3` for AXI bursts, byte enables and atomic operations. Run `make m7a-4` for privilege transitions and PMP. Separate trap entries use a [simulation workaround](docs/CVA6.md#trap-vector-selection). Run `make m7a-5` for Sv39 remapping and instruction, load and store page faults. Run `make m7a-6` for time reads, timer forwarding, PLIC and UART tests. Compare the two platforms with `make m7a-7`.
- Run `make m7b-build` to create the [xv6 kernel and RAM disk](docs/XV6.md). Run `make m7b-banner` to check the first xv6 UART output in kirimasim. The isolated kernel tests are `make m7b-timer` and `make m7b-permissions`.

### 64-bit Linux boot progress

**The OpenSBI timer probe (M8) printed `SBI_TIMER_OK` on CVA6 in kirimasim 0.7.6.** It took two timer interrupts and returned to the interrupted code each time. Setting a new deadline also cleared the pending bit while the timer interrupt was masked.

<img src="docs/images/kirimasim-rv64-sbi-timer.png" width="640" alt="Excerpt of the kirimasim 0.7.6 UART output showing the OpenSBI v1.10 banner, SBI 3.0, next address 0x80200000 in S-mode and a final SBI_TIMER_OK">

This image renders an excerpt from the [saved UART output](docs/results/linux-sbi-kirimasim-uart.txt) in a terminal style. The run did not load Linux. [What was checked](docs/LINUX.md#sbi-timer-probe-in-kirimasim) · [Run record](docs/results/linux-sbi-kirimasim.json)

Linux itself has reached the following stages.

| kirimasim · Kernel entry on CVA6 RTL | QEMU · Commands in the BusyBox shell |
| --- | --- |
| ![kirimasim UART excerpt showing OpenSBI v1.10 announcing 0x80200000 and S-mode](docs/images/kirimasim-rv64-opensbi.svg) | ![QEMU console showing the BusyBox shell reporting riscv64, Linux 6.18.71-0-lts and PID 1, followed by SOC_OK_786632 and a fresh prompt](docs/images/qemu-rv64-linux-shell.png) |
| This rendering shows an excerpt from the [saved UART output](docs/results/linux-kirimasim-uart.txt). The [commit trace](docs/results/linux-kernel-entry.json) confirms that CVA6 executed the first Linux instruction at the address OpenSBI announced. | This screenshot shows the virtual serial console during the [QEMU boot test](docs/LINUX.md#software-check-in-qemu). The shell returned `riscv64` for `uname -m` and displayed the next `#` prompt. |

Run `make linux-console` to try the QEMU shell locally.

## Run the repository checks

With Git and Python 3.12, run this from the repository root.

```sh
python3 tools/local_ci.py
```

CI checks links in both languages, the license, the AI policy, milestones and the [Ibex worked examples](docs/ARCHITECTURE.md#ibex). CI also tests image generation and result checking. Run the RTL simulation separately. See the [CI guide](docs/CI.md) for the checks and how to diagnose failures.

## What will count as a successful run?

| Stage | Observable result |
| --- | --- |
| [M0–M1 · Ibex](docs/PLAN.md#ibex) | Firmware prints `HELLO` and exits. A second test handles timer interrupts and returns to the interrupted code. |
| [M2–M6 · FreeRTOS](docs/PLAN.md#freertos) | The scheduler preempts a task, tasks exchange data and the UART responds under verification. |
| [M7 · CVA6 and xv6](docs/PLAN.md#cva6) | A single RV64 hart passes privilege and paging tests. The xv6 shell executes a command. |
| [M8–M10 · Linux](docs/PLAN.md#linux) | OpenSBI starts Linux. PID 1 runs from an initramfs. A BusyBox shell reports `riscv64` and answers a fresh UART request. |

## Dependencies

Colors show what has been verified in kirimasim. Green stages are verified, brown stages are partly verified and the gray dashed stage is not verified yet. Still open are the shell response for M7b and everything from kernel initialization to PID 1 for M9. QEMU and Verilator results are not counted.

```mermaid
flowchart TD
    I["M0–M1 · Ibex RV32<br/>✓ verified"] --> F["M2–M5 · FreeRTOS<br/>✓ verified"]
    F --> V["M6 · UVM / SVA<br/>✓ verified"]
    I --> R["M7a-1 to 2 · Minimal RV64 and first timing<br/>✓ verified"]
    R --> C["M7a-3 to 7 · Shared RV64 platform and repeat timing<br/>✓ verified"]
    C --> X["M7b · xv6<br/>partly verified"]
    C --> S["M8 · OpenSBI<br/>✓ verified"]
    S --> K["M9 · Linux kernel<br/>partly verified"]
    K --> B["M10 · BusyBox shell<br/>not verified"]
    classDef done fill:#276749,stroke:#1c4532,color:#ffffff
    classDef partial fill:#975a16,stroke:#5f370e,color:#ffffff
    classDef todo fill:#4a5568,stroke:#a0aec0,color:#ffffff,stroke-dasharray:5 3
    class I,F,V,R,C,S done
    class X,K partial
    class B todo
```

The [M7a RV64 platform](docs/PLAN.md#cva6) supports independent xv6 and Linux tests. This Linux run passed an external initramfs through the device tree. The planned built-in initramfs remains unverified.

Start with the [Ibex run guide](docs/IBEX.md). See [how runs are checked](docs/PLAN.md#verification) and [what the existing measurements cover](docs/PLAN.md#performance).

## License

The original code and documentation in this project use [Apache-2.0 WITH LLVM-exception](LICENSE). See the [reading copy](LICENSE.md) and [unofficial Japanese translation](LICENSE.ja.md). External CPU RTL, operating systems, tools and images retain their own licenses.
