/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
/* A private single-hart interface. Only the S ecall at rearm is a service. */
.section .text
.equ MTIME,    0x0200bff8
.equ MTIMECMP, 0x02004000
.equ TICK,     1000000
.global timerinit
timerinit:
    la t0, scratch
    csrw mscratch, t0
    la t0, machine
    csrw mtvec, t0
    li t0, 128
    csrs mie, t0
    li t0, MTIME
    ld t0, 0(t0)
    li t1, TICK
    add t0, t0, t1
    li t1, MTIMECMP
    sd t0, 0(t1)
    fence iorw, iorw
    ret

.global timer_rearm
timer_rearm:
    ecall
    ret

.balign 4
machine:
    csrrw t0, mscratch, t0
    sd t1, 0(t0)
    sd t2, 8(t0)
    csrr t1, mcause
    li t2, 0x8000000000000007
    beq t1, t2, forward
    li t2, 9
    bne t1, t2, unexpected
    csrr t1, mepc
    la t2, timer_rearm
    bne t1, t2, unexpected
    addi t1, t1, 4
    csrw mepc, t1
    li t1, 32
    csrc mip, t1
    li t1, MTIME
    ld t1, 0(t1)
    li t2, TICK
    add t1, t1, t2
    li t2, MTIMECMP
    sd t1, 0(t2)
    fence iorw, iorw
    j resume
forward:
    li t1, -1
    li t2, MTIMECMP
    sd t1, 0(t2)
    fence iorw, iorw
    li t1, 32
    csrs mip, t1
resume:
    ld t1, 0(t0)
    ld t2, 8(t0)
    csrrw t0, mscratch, t0
    mret
unexpected:
    li t1, 0x10000008
    li t2, 1
    sd t2, 0(t1)
    j unexpected

.section .bss
.balign 8
scratch:
    .space 16
