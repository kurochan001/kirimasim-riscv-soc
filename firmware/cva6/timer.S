/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .text
.option norvc
.option norelax
.global _start
_start:
    li s0, 0x0200bff8
    li s1, 0x02004000
    li s2, 0x80002000
    li s3, 0
    li s4, 3
    li s5, 0x20
    la t0, machine
    csrw mtvec, t0
    la t0, supervisor_irq
    csrw stvec, t0
    csrw mideleg, s5
    csrw medeleg, zero
    li t0, -1
    csrw pmpaddr0, t0
    li t0, 0x1f
    csrw pmpcfg0, t0
    li t0, 0xa0
    csrw mie, t0
    li t0, 0x1800
    csrc mstatus, t0
    li t0, 0x800
    csrs mstatus, t0
    la t0, supervisor
    csrw mepc, t0
    ld t0, 0(s1)
    li t1, -1
    bne t0, t1, fail
    j arm

supervisor:
    csrsi sstatus, 2
wait_irq:
    bltu s3, s4, wait_irq
done:
    ecall
    j fail

.balign 4
supervisor_irq:
    csrr t0, scause
    li t1, 0x8000000000000005
    bne t0, t1, fail
    csrr t0, sip
    andi t0, t0, 0x20
    beqz t0, fail
    addi s3, s3, 1
    sd s3, 0(s2)
    fence iorw, iorw
ack:
    ecall
    csrr t0, sip
    andi t0, t0, 0x20
    bnez t0, fail
    sret

.balign 4
machine:
    csrr t0, mcause
    li t1, 9
    beq t0, t1, service
    li t1, 0x8000000000000007
    bne t0, t1, fail
    ld t0, 0(s0)
    bltu t0, s6, fail
    /* Deassert the hardware interrupt before forwarding STIP. */
    li t0, -1
    sd t0, 0(s1)
    fence iorw, iorw
    csrs mip, s5
    mret
service:
    csrr t0, mepc
    la t1, done
    beq t0, t1, finish
    la t1, ack
    bne t0, t1, fail
    csrc mip, s5
    addi t0, t0, 4
    csrw mepc, t0
    beq s3, s4, resume
arm:
    ld s6, 0(s0)
    addi s6, s6, 240
    sd s6, 0(s1)
    fence iorw, iorw
    ld t1, 0(s1)
    bne t1, s6, fail
resume:
    mret
finish:
    bne s3, s4, fail
    li a0, 0
    j exit
fail:
    li a0, 1
exit:
    li t0, 0x10000008
    sd a0, 0(t0)
    fence iorw, iorw
1:  j 1b
