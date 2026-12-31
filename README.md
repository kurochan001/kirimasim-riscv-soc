# kirimasim-riscv-soc

[Development plan](docs/PLAN.md) · [日本語](README.ja.md) · [開発計画](docs/PLAN.ja.md)

The goal is to boot **64-bit Linux on CVA6 RTL in [kirimasim](https://github.com/kurochan001/kirimasim)** and run commands over a simulated UART. We will start with a smaller system where a timer interrupt preempts a running FreeRTOS task on Ibex.

**Status — planning.** No SoC, firmware builds or boot results are available in this repository yet. All milestones below are open.

## What will count as a successful run?

| Stage | Observable result |
| --- | --- |
| [M0–M1 · Ibex](docs/PLAN.md#ibex) | Firmware prints `HELLO` and exits. A second test handles timer interrupts and returns to the interrupted code. |
| [M2–M6 · FreeRTOS](docs/PLAN.md#freertos) | The scheduler preempts a task, tasks exchange data and the UART responds under verification. |
| [M7 · CVA6 and xv6](docs/PLAN.md#cva6) | A single RV64 hart passes privilege and paging tests. The xv6 shell executes a command. |
| [M8–M10 · Linux](docs/PLAN.md#linux) | OpenSBI starts Linux. PID 1 runs from an initramfs. A BusyBox shell reports `riscv64` and answers a fresh UART request. |

## Dependencies

```mermaid
flowchart TD
    I["M0–M1 · Ibex RV32"] --> F["M2–M5 · FreeRTOS"]
    F --> V["M6 · UVM / SVA"]
    I --> C["M7a · CVA6 RV64 + Sv39"]
    C --> X["M7b · xv6"]
    C --> S["M8 · OpenSBI"]
    S --> K["M9 · Linux kernel"]
    K --> B["M10 · BusyBox shell"]
```

The numbers give the intended development order. Once the RV64 platform passes M7a, xv6 and Linux can proceed independently. The Linux image will carry its own initial filesystem.

Start with the [M0 bring-up checklist](docs/PLAN.md#ibex). See [how runs are checked](docs/PLAN.md#verification) and [what the existing measurements cover](docs/PLAN.md#performance).
