# Frequently asked questions

[Overview](../README.md) · [Development plan](PLAN.md) · [Glossary](GLOSSARY.md) · [日本語](FAQ.ja.md)

## Getting started

### Can I boot an OS from this repository today?

Yes. [Run `make m2 m3`](IBEX.md) to start FreeRTOS on Ibex and exercise timer preemption. On CVA6, kirimasim reached the [xv6 banner](XV6.md) and the [first Linux instruction](LINUX.md#kernel-entry-in-kirimasim). Both shells remain unverified in kirimasim. To try the Linux shell in QEMU, run `make linux-console`.

### What will kirimasim actually simulate?

kirimasim will simulate the CPU RTL, its connections to memory and peripherals, and the testbench. The simulated CPU will fetch and execute the firmware. The testbench will preload RAM, release reset, observe bus transactions and check the console output. At M0 a write to a fixed address prints a character. At M5 the testbench will also exercise the UART receive and transmit paths.

### Why start with Ibex if the goal is Linux?

Ibex lets us test reset, RAM, timers and task switching in a small RV32 system. The RV64 CVA6 configuration adds the privilege modes and address translation needed for the [Linux path](PLAN.md#linux). The test strategy carries over, while memory maps and firmware builds are specific to each target.

## Deciding what passed

### What does a line of text prove?

| Observation | What to check next |
| --- | --- |
| `HELLO` | At M0, verify the first fetch address, RAM self-test, zero exit code and responses on both ports, including the final store. |
| OpenSBI banner | At M8, check the S-mode DTB read and SBI query, advancing time, the pending bit clearing on rearm and delivery of the second interrupt. |
| Linux banner | At M9, look for `LINUX_PID1_OK` from `/init` after it checks its PID, OS name and architecture. |
| Shell prompt | At M10, send `uname -m` and check for `riscv64` on its own line. Then test a fresh command and the return to the prompt. |

For example, send `printf 'SOC_OK_%s\n' 4711`. The command echo contains the format string and the number separately. Only the exact response line `SOC_OK_4711` matches this check. Vary the number on each run to catch stale output.

### How does the FreeRTOS test distinguish preemption from a voluntary switch?

In [M3](PLAN.md#freertos), high-priority task A waits for two ticks. Task B counts continuously without yielding. After a timer interrupt, A must resume with its saved state intact and observe that B made progress. Repeat the sequence. With the interrupt line blocked in a separate test, A should remain asleep until the cycle limit. If it still wakes, investigate another wakeup source or the checker.

### When can a timeout pass a negative test?

The [negative tests](PLAN.md#negative-tests) check what happened up to the cycle limit. In M3, A must block, the timer deadline must pass with the interrupt line blocked, and B’s counter must still advance near the end. If boot stalls immediately, `observed` can be `TIMEOUT` while `verdict` is `FAIL`.

### Must xv6 reach its shell before Linux work starts?

Both paths depend on [M7a](PLAN.md#cva6). After that they can proceed independently. The xv6 port starts in M-mode and needs a disk for `fs.img`. The [Linux test](LINUX.md) entered S-mode through OpenSBI and passed the location of an external initramfs in the device tree. A delay in the xv6 disk driver need not block the OpenSBI test.

## Debugging and timing

### Where should I start if a run stalls?

Start at the last confirmed event. The following checks narrow the search without assuming a cause.

| Symptom | First observations to compare |
| --- | --- |
| No `HELLO` | Compare the first accepted fetch with `0x00100080`. Check image padding and one response per accepted request on each port. |
| Timer fires once | Inspect `mtime`, the low–high–low write sequence for the 64-bit RV32 timer compare register, and the interrupt line as the new deadline takes effect. |
| xv6 faults as paging starts | Check the faulting virtual address, leaf PTE permissions and A/D bits against the selected CVA6 configuration. |
| Linux goes quiet after early output | Compare the UART address, interrupt routing and console selection in the DTB with the RTL as the regular driver takes over. |
| Prompt appears but no command succeeds | Follow the received byte through the UART and interrupt handler. Separate input echo from command output. |

### Can I use the CoreMark figure to budget a Linux boot?

The [published CoreMark timing](PLAN.md#performance) used a 32-bit configuration. The [RV64 kernel entry run](LINUX.md#kernel-entry-in-kirimasim) took about 2 h 26 min including compilation and shutdown. We have no kirimasim timing for reaching PID 1 or the shell. From the speed during OpenSBI, we expect the shell exchange to take [about 2.3 days in native mode](LINUX.md#expected-run-time).

### What makes a failure reproducible?

Follow the [verification plan](PLAN.md#verification). Record the core configuration and word size, revisions, image hashes, simulator flags, command and seed. Include the last confirmed event, the next expected event and the observed outcome. Distinguish a failed check (`FAIL`), an exhausted time budget (`TIMEOUT`) and an unexecuted test (`NOT_RUN`). Report QEMU software checks and Verilator comparisons separately from kirimasim runs.
