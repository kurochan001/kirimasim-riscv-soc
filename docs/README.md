# Documentation

[Project overview](../README.md) · [日本語](README.ja.md)

Start with the [SoC architecture](ARCHITECTURE.md) to follow an instruction fetch and an interrupt. The [development plan](PLAN.md) explains how each milestone will be tested. See the [repository checks](CI.md) and run guides for [Ibex](IBEX.md) and [CVA6](CVA6.md).

| Task | Guide | What to look for |
| --- | --- | --- |
| Trace the first Ibex instruction | [RV32 platform](ARCHITECTURE.md#ibex) | How the ELF address maps to a RAM word and a fetch request |
| Check a FreeRTOS interrupt | [M2–M6](PLAN.md#freertos) | When a higher-priority task should resume while another task is running |
| Compare xv6 and Linux startup | [RV64 platform](ARCHITECTURE.md#cva6) | Direct M-mode startup and the path through OpenSBI |
| Inspect Linux kernel entry | [kirimasim run](LINUX.md#kernel-entry-in-kirimasim) | Handoff from OpenSBI, reason for stopping and warnings |
| Decide whether Linux booted | [M8–M10](PLAN.md#linux) | PID 1 self-test, shell replies and rejection of input echo |
| Diagnose a stall | [FAQ](FAQ.md) | Which signal or register to inspect after the last console message |
| Decode a term | [Glossary](GLOSSARY.md) | Where hart, Sv39, PLIC and DTB enter a verification plan |
| Interpret timings | [Performance](PLAN.md#performance) · [Linux run time](LINUX.md#expected-run-time) | What the published timings cover, RV64 speed, and the days and log space needed to reach the shell |
| Check which tools you may use | [Open-source tools](OPEN_SOURCE_TOOLS.md) | Approved uses, results that never count as a pass, and handling of source code |

Before submitting changes, see the [CI guide](CI.md), [AI policy](../AI_POLICY.md), [license](../LICENSE) and [reading copy](../LICENSE.md).
