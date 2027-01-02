/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
/* Enter in S with hart ID in a0 and the DTB pointer in a1. */
.section .text
.option norvc
.globl _start
_start:
    bnez a0, fail
    beqz a1, fail
    lwu t0, 0(a1)
    li t1, 0xedfe0dd0
    bne t0, t1, fail
    csrr t0, satp
    bnez t0, fail
    la t0, handler
    csrw stvec, t0
    li a7, 0x10
    li a6, 0
    ecall
    bnez a0, fail
    beqz a1, fail
    mv s3, a1
    rdtime s4
    rdtime t0
    bleu t0, s4, wait_time
    j arm
wait_time:
    rdtime t0
    bleu t0, s4, wait_time
arm:
    li s0, 0
    li s1, 0
    li t0, 32
    csrs sie, t0
    call schedule
    csrsi sstatus, 2
    li s5, 2
normal:
    addi s1, s1, 1
    bltu s0, s5, normal
    csrci sstatus, 2
    csrr t0, sip
    andi t0, t0, 32
    bnez t0, fail
    /* Mask only the timer. The handler fails on a third interrupt. */
    li t0, 32
    csrc sie, t0
    call schedule
    csrsi sstatus, 2
    li t1, 500000
    add s7, s2, t1
masked:
    csrr t0, sip
    andi t0, t0, 32
    bnez t0, rearm
    rdtime t0
    bleu t0, s7, masked
    j fail
rearm:
    rdtime t0
    bltu t0, s2, fail
    csrr t0, sie
    andi t0, t0, 32
    bnez t0, fail
    call schedule
    li a0, -1
    call set_timer
    csrci sstatus, 2
    la s6, success
    j print
schedule:
    rdtime t0
    li t1, 50000
    add s2, t0, t1
    mv a0, s2
set_timer:
    li a7, 0x54494d45
    li a6, 0
    ecall
    bnez a0, fail
    csrr t0, sip
    andi t0, t0, 32
    bnez t0, fail
    ret
.balign 4
handler:
    csrr t0, scause
    li t1, 0x8000000000000005
    bne t0, t1, fail
    rdtime t0
    bltu t0, s2, fail
    beqz s1, fail
    li s1, 0
    addi s0, s0, 1
    li t0, 1
    bne s0, t0, last
    call schedule
    sret
last:
    li t0, 2
    bne s0, t0, fail
    li a0, -1
    call set_timer
    sret
fail:
    csrci sstatus, 2
    la s6, failed
print:
    li t2, 0x10000000
1:  lbu t0, 5(t2)
    andi t0, t0, 32
    beqz t0, 1b
    lbu t0, 0(s6)
    beqz t0, 2f
    sb t0, 0(t2)
    addi s6, s6, 1
    j 1b
2:  j 2b
success: .asciz "\nSBI_TIMER_OK\n"
failed: .asciz "\nSBI_TIMER_FAIL\n"
.balign 8
