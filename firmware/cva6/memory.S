/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .text
.option norvc
.global _start
_start:
    li s0, 0x10000008
    li s1, 0x80002000
    li s2, 0x1122334455667788
    sd s2, 0(s1)
    fence rw, rw
    li t1, 0xaa
    sb t1, 1(s1)
    fence rw, rw
    li t1, 0xbbcc
    sh t1, 2(s1)
    fence rw, rw
    li t1, 0xdeadbeef
    sw t1, 4(s1)
    fence rw, rw
    li s2, 0xdeadbeefbbccaa88
    ld t2, 0(s1)
    bne t2, s2, fail

    /* The first reservation is honored. The bench revokes the second. */
    li s3, 0x1ffffffff
    lr.d t0, (s1)
    sc.d t1, s3, (s1)
    bne t0, s2, fail
    bnez t1, fail
    fence rw, rw
    ld t2, 0(s1)
    bne t2, s3, fail

    lr.d t0, (s1)
    sc.d t1, s2, (s1)
    bne t0, s3, fail
    beqz t1, fail
    fence rw, rw
    ld t2, 0(s1)
    bne t2, s3, fail

    li t1, 2
    amoadd.d t0, t1, (s1)
    bne t0, s3, fail
    fence rw, rw
    ld t2, 0(s1)
    addi s3, s3, 2
    bne t2, s3, fail
    amoswap.d t0, s2, (s1)
    bne t0, s3, fail
    fence rw, rw
    ld t2, 0(s1)
    bne t2, s2, fail

    li a0, 0
    j exit
fail:
    li a0, 1
exit:
    sd a0, 0(s0)
    fence iorw, iorw
1:  j 1b
