/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .text
.option norvc
.option norelax
.global _start
.macro report value
    li t6, \value
    sd t6, 0(s0)
    fence rw, rw
.endm

_start:
    li s0, 0x80002000
    li s1, 0x80004000
    li s2, 0x10000008
    la t0, dispatch
    csrw mtvec, t0
#ifdef SPLIT_VECTORS
    la t0, supervisor_trap
#else
    la t0, dispatch
#endif
    csrw stvec, t0
    /* Deny S/U the 4 KiB page at 0x80004000, permit other regions. */
    li t0, 0x200011ff
    csrw pmpaddr0, t0
    li t0, -1
    csrw pmpaddr1, t0
    li t0, 0x1f18
    csrw pmpcfg0, t0
    csrr t1, pmpcfg0
    bne t0, t1, fail
    /* Delegate illegal instructions, load access faults and U ecalls. */
    li t0, 0x124
    csrw medeleg, t0
    csrr t1, medeleg
    bne t0, t1, fail
    la t0, supervisor_entry
    csrw mepc, t0
    li t0, 0x1800
    csrc mstatus, t0
    li t0, 0x800
    csrs mstatus, t0
    li s3, 0
    report 0x301
    mret

.balign 4
supervisor_entry:
    csrr t0, sstatus
    report 0x101
    li s3, 1
s_illegal:
    csrr s4, mstatus
    li t0, 2
    bne s3, t0, fail
    la t0, user_entry
    csrw sepc, t0
    li t0, 0x100
    csrc sstatus, t0
    sret

user_entry:
    report 0x01
    ld t0, 0(s0)
    li t1, 1
    bne t0, t1, fail
    li s4, 0x55
u_illegal:
    csrr s4, sstatus
    li t0, 0x55
    bne s4, t0, fail
    li t0, 3
    bne s3, t0, fail
u_denied:
    ld s4, 0(s1)
    li t0, 0x55
    bne s4, t0, fail
    li t0, 4
    bne s3, t0, fail
u_ecall:
    ecall
    j fail

.balign 4
dispatch:
    /* The S ecall is the only trap expected in M mode. */
    li t3, 5
    beq s3, t3, machine_trap
supervisor_trap:
    csrr t0, scause
    csrr t1, sepc
    csrr t2, sstatus
    andi t2, t2, 0x100
    li t3, 1
    beq s3, t3, from_supervisor
    bnez t2, fail
    li t3, 2
    beq s3, t3, user_csr
    li t3, 3
    beq s3, t3, user_pmp
    li t3, 4
    bne s3, t3, fail
    li t3, 8
    bne t0, t3, fail
    la t3, u_ecall
    bne t1, t3, fail
    report 0x108
    li s3, 5
s_ecall:
    ecall
    j fail

from_supervisor:
    beqz t2, fail
    li t3, 2
    bne t0, t3, fail
    la t3, s_illegal
    bne t1, t3, fail
    report 0x112
    j resume
user_csr:
    li t3, 2
    bne t0, t3, fail
    la t3, u_illegal
    bne t1, t3, fail
    report 0x102
    j resume
user_pmp:
    li t3, 5
    bne t0, t3, fail
    la t3, u_denied
    bne t1, t3, fail
    csrr t3, stval
    bne t3, s1, fail
    report 0x105
resume:
    addi s3, s3, 1
    addi t1, t1, 4
    csrw sepc, t1
    sret

.balign 4
machine_trap:
    li t3, 5
    bne s3, t3, fail
    csrr t0, mcause
    li t1, 9
    bne t0, t1, fail
    csrr t0, mepc
    la t1, s_ecall
    bne t0, t1, fail
    csrr t0, mstatus
    srli t0, t0, 11
    andi t0, t0, 3
    li t1, 1
    bne t0, t1, fail
    report 0x309
    li a0, 0
    j exit
fail:
    li a0, 1
exit:
    sd a0, 0(s2)
    fence iorw, iorw
1:  j 1b
