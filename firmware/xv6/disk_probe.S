/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .text
/* Keep xv6's page poisoning, using aligned RV64 stores for a whole page. */
.global fillpage
fillpage:
    andi a1, a1, 255
    li t0, 0x0101010101010101
    mul a1, a1, t0
    li t0, 4096
    add t0, t0, a0
1:
    .irp offset,0,8,16,24,32,40,48,56
    sd a1, \offset(a0)
    .endr
    addi a0, a0, 64
    bne a0, t0, 1b
    ret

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
