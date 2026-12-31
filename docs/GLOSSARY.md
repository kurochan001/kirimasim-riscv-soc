# Glossary

[Overview](../README.md) · [Development plan](PLAN.md) · [FAQ](FAQ.md) · [日本語](GLOSSARY.ja.md)

The terms below follow the [planned milestones](PLAN.md). Each table connects a concept to something the testbench or software can observe.

## CPU and memory

| Term | Meaning in this project |
| --- | --- |
| SoC / RTL | A system on chip combines a CPU, memory interfaces and peripherals. Register-transfer level describes how registers and logic implement their behavior. kirimasim simulates this hardware description. |
| Hart | A hardware thread with its own instruction stream and register state. A single hart can run several OS tasks by alternating between them. |
| RV32 / RV64 / XLEN | XLEN is the width of an integer register. Ibex uses 32 bits here. The Linux target uses a 64-bit CVA6 configuration. The core name alone does not identify XLEN. |
| ISA / ABI | The instruction set architecture defines the operations the core can execute. The application binary interface defines how compiled code passes values and calls functions. The first Ibex image targets RV32I and ILP32. |
| ELF / RAM image | ELF holds the executable and information about where to load it. The M0 testbench will read a word image derived from it. Check the byte order and offset between the RAM base and the first instruction. |
| PC / retirement | The program counter identifies an instruction address. A fetch can be discarded. Tracking instructions that retire shows which instructions actually completed. |
| MMIO | Memory-mapped I/O gives device registers addresses the CPU can read or write. In [M0](PLAN.md#ibex), writes to `0x00020000` print characters and writes to `0x00020004` report an exit code. |

## Interrupts and scheduling

| Term | Meaning in this project |
| --- | --- |
| Trap / CSR | A trap transfers control to a handler for an exception or interrupt. Control and status registers record information such as the cause and the return address. |
| `mtvec` | Machine trap-vector register. In the planned Ibex setup, synchronous exceptions enter at the base and machine timer interrupts enter at the base plus `0x1c`. |
| `mtime` / `mtimecmp` | Timer count and deadline. When the count reaches or exceeds the deadline, the timer requests an interrupt. The CPU also has to allow it. |
| Tick / preemption | A tick advances the scheduler’s time. A newly ready higher-priority task can take the CPU from a running task. [M3](PLAN.md#freertos) checks this by letting the lower-priority task run without yielding. |
| CLINT / PLIC | The planned CLINT-compatible block supplies a local timer. The platform-level interrupt controller routes external device interrupts, such as UART receive, to a hart. |
| Sstc / `stimecmp` | Sstc lets supervisor software set a deadline with `stimecmp`. The selected CVA6 candidate disables this extension. The xv6 port therefore plans to forward timer interrupts from M-mode. |
| UART | A serial transmitter and receiver. A successful command exchange exercises both directions. The early MMIO character output only tests the output path. |

## Privilege and address translation

| Term | Meaning in this project |
| --- | --- |
| M / S / U | Machine, supervisor and user privilege modes. The Linux path runs OpenSBI in M, the kernel in S and application code in U. |
| PMP | Physical memory protection limits access to physical address ranges. Check reserved firmware regions when a supervisor access fails. |
| MMU / Sv39 | The memory management unit translates virtual addresses to physical addresses. Sv39 is the planned [RV64](PLAN.md#cva6) scheme with 39-bit virtual addresses and three page-table levels. |
| PTE / A / D | A leaf page-table entry supplies a mapping and permissions. A marks an accessed page and D marks a dirty page. On the candidate CVA6, missing required bits can cause a page fault. |
| `satp` / `sfence.vma` | `satp` selects the translation mode and root page table. The planned Linux handoff starts with `satp=0`. After changing mappings, software uses `sfence.vma` to synchronize address translation. |

## Boot and verification

| Term | Meaning in this project |
| --- | --- |
| SBI / OpenSBI | The supervisor binary interface lets supervisor software request services such as timer programming. OpenSBI supplies those services in M-mode on the planned Linux path. |
| DTB | A device tree blob describes hardware to firmware and Linux. The memory ranges, interrupt wiring and UART settings must match the simulated SoC. |
| initramfs / PID 1 | The initial filesystem supplies `/init`. The [M9](PLAN.md#linux) program checks that it is the first user process and verifies the OS and machine names before printing `LINUX_PID1_OK`. |
| BusyBox | A single executable providing a shell and utilities. M10 uses them to prove that a new command sent over UART is executed in Linux user space. |
| UVM / scoreboard | The Universal Verification Methodology organizes stimulus and observations. A scoreboard checks observed transactions against independently derived expectations. |
| SVA | SystemVerilog Assertions describe properties over time. An example in M6 is checking that a request receives exactly one response. |
| Cycles / wall time / RSS | Cycles count simulated clocks. Wall time measures elapsed time on the host. Peak resident set size measures peak resident memory. Compare [performance](PLAN.md#performance) under consistent conditions. |
