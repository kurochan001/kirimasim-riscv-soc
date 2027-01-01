/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .text
.option norvc
.option norelax
.global _start

_start:
    li s0, 0x80002000
    li s1, 0x40000000
    li s2, 0x80008000
    li s3, 0
    la t0, trap
    csrw mtvec, t0
    csrw stvec, t0
    li t0, -1
    csrw pmpaddr0, t0
    li t0, 0x1f
    csrw pmpcfg0, t0
    li t0, 0xb000
    csrw medeleg, t0
    la t0, supervisor
    csrw mepc, t0
    li t0, 0x1800
    csrc mstatus, t0
    li t0, 0x800
    csrs mstatus, t0
    mret

supervisor:
    li t0, 0x8000000000080006
    csrw satp, t0
    sfence.vma
    csrr t1, satp
    bne t0, t1, fail
    ld t1, 0(s1)
    li t2, 0x1111
    bne t1, t2, fail
    sd t1, 0(s0)
    fence rw, rw
    /* Replace the 4 KiB leaf and repeat the same virtual load. */
    li t0, 0x200010c7
    sd t0, 0(s2)
    sfence.vma
    ld t1, 0(s1)
    li t2, 0x2222
    bne t1, t2, fail
    sd t1, 0(s0)
    fence rw, rw

    li s3, 1
    li s4, 0x40001000
    la s5, load_fault
    la s6, after_load
    li s7, 13
    li s8, 0x55
load_fault:
    ld s8, 0(s4)
    j fail
after_load:
    li t0, 0x55
    bne s8, t0, fail
    li s4, 0x40002000
    la s5, store_fault
    la s6, after_store
    li s7, 15
store_fault:
    sd s8, 0(s4)
    j fail
after_store:
    li s4, 0x40003000
    mv s5, s4
    la s6, after_exec
    li s7, 12
    jr s4
after_exec:
    li s3, 2
    ecall
fail:
    li s3, 3
    ecall
    j fail

.balign 4
trap:
    li t0, 1
    bne s3, t0, finish
    csrr t0, scause
    bne t0, s7, fail
    csrr t1, stval
    bne t1, s4, fail
    csrr t1, sepc
    bne t1, s5, fail
    sd t0, 0(s0)
    fence rw, rw
    csrw sepc, s6
    sret
finish:
    li a0, 1
    li t0, 2
    bne s3, t0, exit
    csrr t0, mcause
    li t1, 9
    bne t0, t1, exit
    li a0, 0
exit:
    li t0, 0x10000008
    sd a0, 0(t0)
    fence iorw, iorw
1:  j 1b

.org 0x3000
    .dword 0x1111
.org 0x4000
    .dword 0x2222
.org 0x5000
    jr s6                            /* Executable control only */
.org 0x6000
    .dword 0, 0x20001c01, 0x200000cf  /* L1 pointer, 1 GiB identity leaf */
.org 0x7000
    .dword 0x20002001                 /* L0 pointer */
.org 0x8000
    .dword 0x20000cc7, 0, 0x200014c3  /* RW, invalid, R */
#ifdef ALLOW_EXEC
    .dword 0x200014cb                 /* RX */
#else
    .dword 0x200014c3                 /* R */
#endif
