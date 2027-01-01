/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .text
.option norvc
.option norelax
.global _start
_start:
    li s0, 0x0200bff8
    li s1, 0x80002000
    li s2, 0x10000008
    li s3, 0
    li s4, 2
    la t0, machine
    csrw mtvec, t0
    csrw medeleg, zero
    li t0, -1
    csrw pmpaddr0, t0
    li t0, 0x1f
    csrw pmpcfg0, t0
    /* Permit S to read time before probing whether the CSR exists. */
    li t0, 2
    csrw mcounteren, t0
    csrr t1, mcounteren
    bne t0, t1, fail
    la t0, supervisor
    csrw mepc, t0
    li t0, 0x1800
    csrc mstatus, t0
    li t0, 0x800
    csrs mstatus, t0
    mret

supervisor:
    ld s5, 0(s0)
    fence iorw, iorw
probe:
    rdtime a0
    fence iorw, iorw
    ld s6, 0(s0)
    bltu a0, s5, fail
    bltu s6, a0, fail
    bgeu s3, a0, fail
    mv s3, a0
    sd a0, 0(s1)
    fence iorw, iorw
    addi s4, s4, -1
    bnez s4, supervisor
done:
    ecall
    j fail

.balign 4
machine:
    csrr t0, mcause
    csrr t1, mepc
    li t2, 9
    beq t0, t2, finish
    li t2, 2
    bne t0, t2, fail
    la t2, probe
    bne t1, t2, fail
    /* This exact probe has a fixed, uncompressed instruction and rd = a0. */
    ld a0, 0(s0)
    addi t1, t1, 4
    csrw mepc, t1
    mret
finish:
    la t2, done
    bne t1, t2, fail
    bnez s4, fail
    li a0, 0
    j exit
fail:
    li a0, 1
exit:
    sd a0, 0(s2)
    fence iorw, iorw
1:  j 1b
