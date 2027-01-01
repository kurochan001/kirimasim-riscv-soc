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
