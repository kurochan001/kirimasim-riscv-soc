/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .vectors,"ax"
.option norvc
.global vectors
vectors:
    j freertos_risc_v_exception_handler
    .rept 6
    j soc_fail
    .endr
.global timer_vector
timer_vector:
    j freertos_risc_v_mtimer_interrupt_handler
    .rept 24
    j soc_fail
    .endr
