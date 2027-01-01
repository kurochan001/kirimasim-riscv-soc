/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .text
/* Mark physical snapshots with ordered writes to a test-only MMIO register. */
.global snapshot
snapshot:
    li t0, 0x10000010
    fence iorw, iorw
    sd a0, 0(t0)
    fence iorw, iorw
    ret

/* Log each mapped word in the architectural trace before any disk write. */
.global read_disk
read_disk:
    .option push
    .option norvc
    csrr t1, satp
    li a0, 0x80080000
    li a1, 0x80100000
.global disk_load
disk_load:
    ld t0, 0(a0)
    addi a0, a0, 8
    bne a0, a1, disk_load
    fence iorw, iorw
    li t0, 0x10000008
    sd zero, 0(t0)
1:  j 1b
    .option pop
