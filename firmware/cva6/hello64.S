/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .text
.option norvc
.global _start
_start:
    li s0, 0x10000000
    li s1, 0x80002000
    li t0, 0x12345678
    slli t0, t0, 32
    addi t0, t0, -1
    addi t0, t0, 2
    sd t0, 0(s1)
    fence rw, rw
    ld t1, 0(s1)
    bne t0, t1, bad
    srli t2, t1, 32
    li t3, 0x12345678
    bne t2, t3, bad
    addiw t2, t1, -1
    bnez t2, bad
    .irp byte,72,69,76,76,79,54,52,10
    li t0, \byte
    sd t0, 0(s0)
    fence iorw, iorw
    .endr
    li a0, 0
    j exit
bad:
    li a0, 1
exit:
    sd a0, 8(s0)
    fence iorw, iorw
1:  j 1b
