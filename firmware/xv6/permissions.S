/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .text
.option push
.balign 4
.option norelax
.option norvc
.global check_faults
check_faults:
    li s0, 0x80070000
    li s1, 0x80071000
    li s2, 0x10000008
    csrr t0, satp
    srli t0, t0, 60
    li t1, 8
    bne t0, t1, bad
    la t0, fault
    csrw stvec, t0
    /* A RET instruction is also the marker for checking the alias. */
    li s3, 0x8067
    sd s3, 0(s0)
    fence rw, rw
    ld t0, 0(s1)
    bne t0, s3, bad
    li s4, 15
    mv s5, s1
    la s6, denied_store
    la s7, after_store
.global denied_store
denied_store:
    sd zero, 0(s1)
    j bad
after_store:
    ld t0, 0(s0)
    bne t0, s3, bad
    li s4, 12
    mv s5, s0
    mv s6, s0
    la s7, passed
    fence.i
    jalr ra, 0(s0)
bad:
    li t0, 1
    sd t0, 0(s2)
    j bad
/* The function begins aligned and uses only four-byte instructions. */
.global fault
fault:
    csrr t0, scause
    bne t0, s4, bad
    csrr t0, stval
    bne t0, s5, bad
    csrr t0, sepc
    bne t0, s6, bad
    csrw sepc, s7
    sret
passed:
    sd zero, 0(s2)
1:  j 1b
.option pop
