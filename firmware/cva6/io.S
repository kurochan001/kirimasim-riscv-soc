/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .text
.option norvc
.option norelax
.global _start
_start:
    li s0, 0x80002000
    li s1, 0x80003000
    li s2, 0x10000008
    li s3, 0
    la t0, machine
    csrw mtvec, t0
    csrw medeleg, zero
    li t0, -1
    csrw pmpaddr0, t0
    li t0, 0x1f
    csrw pmpcfg0, t0
#ifdef PLIC
    li s4, 0x0c201004
    li s5, 0x0c000028
    li s6, 0x0c002080
    li t0, 0x200
    csrw mideleg, t0
    la t0, external
    csrw stvec, t0
#else
    li s4, 0x10000000
#endif
    la t0, supervisor
    csrw mepc, t0
    li t0, 0x1800
    csrc mstatus, t0
    li t0, 0x800
    csrs mstatus, t0
    mret

supervisor:
#ifdef PLIC
    li t0, 1
    sw t0, -4(s4)
    sw t0, 0(s5)
    li t0, 0x400
    sw t0, 0(s6)
    fence iorw, iorw
    csrr t0, sip
    andi t0, t0, 0x200
    bnez t0, fail
    sw zero, -4(s4)
    fence iorw, iorw
    li t0, 0x200
    csrs sie, t0
    csrsi sstatus, 2
wait_irq:
    beqz s3, wait_irq
    j done
external:
    csrr t0, scause
    li t1, 0x8000000000000009
    bne t0, t1, fail
    csrr t0, sip
    andi t0, t0, 0x200
    beqz t0, fail
#else
    li t0, 0x83
    sb t0, 3(s4)
    li t0, 1
    sb t0, 0(s4)
    sb zero, 1(s4)
    li t0, 3
    sb t0, 3(s4)
    fence iorw, iorw
    lbu t0, 5(s4)
    li t1, 0x61
    bne t0, t1, fail
    li t0, 0x4b
    sb t0, 0(s4)
    fence iorw, iorw
#endif
    j prepare

/* Delay resolution on a cold data load. PC and target are
   checked against the actual branch and decode signals in the bench. */
.org 0x1f8
prepare:
    nop
    ld t0, 0(s1)
    bnez t0, correct
#ifdef PLIC
    lwu t2, 0(s4)
#else
    lbu t2, 0(s4)
#endif
    j fail
correct:
    li t0, 0x55
    sd t0, 0(s0)
    fence iorw, iorw
#ifdef PLIC
    lwu s3, 0(s4)
    li t1, 10
    bne s3, t1, fail
    sw s3, 0(s4)
    fence iorw, iorw
    csrr t0, sip
    andi t0, t0, 0x200
    bnez t0, fail
    sret
#else
    lbu s3, 0(s4)
    li t1, 0xa5
    bne s3, t1, fail
    lbu t0, 5(s4)
    li t1, 0x60
    bne t0, t1, fail
    sb s3, 0(s4)
    fence iorw, iorw
#endif
done:
    sd s3, 0(s0)
    fence rw, rw
success:
    ecall
    j fail

.balign 4
machine:
    csrr t0, mcause
    li t1, 9
    bne t0, t1, fail
    csrr t0, mepc
    la t1, success
    bne t0, t1, fail
    li a0, 0
    j exit
fail:
    li a0, 1
exit:
    sd a0, 0(s2)
    fence iorw, iorw
1:  j 1b
.org 0x3000
    .dword 1
