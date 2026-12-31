# RISC-V SoC architecture

[Overview](../README.md) · [日本語](ARCHITECTURE.ja.md) · [Development plan](PLAN.md) · [Glossary](GLOSSARY.md)

**Design proposal.** This guide follows a memory access, an interrupt and a boot through the planned RTL. The repository has no SoC simulation results yet. The [development plan](PLAN.md) defines the acceptance tests.

| Boundary | Ibex, M0–M6 | CVA6, M7–M10 |
| --- | --- | --- |
| CPU | One RV32 hart, M-mode FreeRTOS | One RV64 hart, M/S/U modes, Sv39 |
| Memory | Separate instruction and data ports to one 256 KiB RAM | Cached memory, burst transfers, byte strobes and atomic operations |
| Time | A memory-mapped comparator drives `irq_timer_i` | A machine timer with an S-mode delivery path chosen for each OS |
| Console | MMIO character output and exit register, then a UART at M5 | 16550-compatible UART and external interrupts through the PLIC |

## Ibex

The testbench will load memory before releasing reset. The arrows show requests and interrupt delivery. Read data and completion signals return to the requesting port.

```mermaid
flowchart TD
    CPU["Ibex RV32"] --> I["Instruction port"]
    CPU --> D["Data port"]
    I --> RAM["Shared RAM"]
    D --> RAM
    D --> OUT["Character and exit registers"]
    D --> T["Machine timer"]
    D --> U["UART from M5"]
    T --> CPU
    U --> CPU
```

### Follow the first fetch

The proposed [RV32 memory map](PLAN.md#ibex) puts the first instruction 128 bytes after the start of RAM. The testbench can check three representations of that one instruction.

| Representation | Expected location |
| --- | --- |
| ELF | `_start` at `0x00100080` |
| RAM image | Word index `(0x00100080 - 0x00100000) / 4 = 32` |
| Instruction port | An accepted fetch at `0x00100080` and its response on the next clock |

Compare the returned word with the image before investigating the decoder. For two consecutive accepted requests, expect two consecutive responses on that port. Keep the instruction and data counts separate.

For an isolated RAM test, initialize a word to `0x44332211`. A byte store of `0xaa` at offset 1 should select lane 1 and leave `0x4433aa11` in little-endian memory. Reading back the whole word also tests that the other lanes stayed intact.

### Follow a missed FreeRTOS tick

Suppose task A calls `vTaskDelay(2)`, task B keeps counting and A never resumes in [M3](PLAN.md#freertos). Work through the following observations in order.

1. Check that `mtime` advances and reaches `mtimecmp`. Compare the programmed interval with the timer frequency and tick rate.
2. Check `irq_timer_i`, the timer enable in `mie` and the global interrupt enable in `mstatus` while B runs in M-mode. With a vector base of `0x00100000`, the timer branch belongs at `0x0010001c`. Inspect the image there if the PC enters an unexpected trap.
3. Check the handler's next compare value, the interrupt deassertion and the kernel tick count. Once the delay expires, compare A's restored registers and stack pointer with its saved context. Record B's counter to show it ran during the wait.

## CVA6

The proposed [M7a platform](PLAN.md#cva6) separates memory, time and external interrupts. The timer has its own route to the hart. For a UART receive interrupt, follow the device request to the PLIC, then check the S-mode claim, the receive register read and the matching completion.

```mermaid
flowchart TD
    C["CVA6 RV64"] --> B["Bus and address decode"]
    B --> R["RAM and page tables"]
    B --> T["Machine timer"]
    B --> U["UART"]
    B --> P["PLIC"]
    U --> P
    T --> C
    P --> C
```

### Two boot paths

These are separate runs on the same proposed platform. Select the reset image before starting each simulation.

```mermaid
flowchart TD
    R["Reset in M mode"] --> X["xv6 startup"]
    X --> K["xv6 kernel in S mode"]
    F["RAM disk with fs.img"] --> K
    K --> Q["xv6 shell"]
    R --> O["OpenSBI"]
    D["Device tree"] --> O
    O --> L["Linux in S mode"]
    L --> A["initramfs and PID 1"]
    A --> H["BusyBox shell"]
```

| Checkpoint | What to inspect |
| --- | --- |
| xv6 startup | Match the fixed memory map and RAM limit to the SoC. The candidate has `SstcEn=0`, so the port needs a timer path that avoids direct `stimecmp` access. |
| OpenSBI handoff | First exercise SBI TIME with the small M8 payload. On the Linux run, check S-mode, hart ID in `a0`, the physical DTB address in `a1`, `satp=0` and a 2 MiB aligned kernel image. |
| Sv39 activation | On a fault, capture the virtual address, access type and page table entries. Inspect permissions, the accessed bit and, for stores, the dirty bit. Check the physical range against RAM and reserved firmware. |
| Linux console | If early output stops, compare the DTB's UART address, clock and interrupt routing with the RTL. Locate the last retired instruction to distinguish a quiet console from a stalled CPU. |

## What to keep from a run

For [M10](PLAN.md#linux), record UART input and output separately. After the PID 1 check and `uname -m`, inject a command containing a fresh number. For example, `printf 'SOC_OK_%s\n' 4711` should produce the complete line `SOC_OK_4711` followed by the next prompt. Capturing direction and line boundaries prevents an echoed command from passing the test.

Keep the image hashes, configuration, last verified event and cycle count alongside the console log. Correlate recent retired PCs, privilege changes, traps and MMIO transfers by cycle. A fetch can be discarded before retirement. Use the retired PC when identifying the last completed instruction. See [reproduction and failure analysis](PLAN.md#verification).
