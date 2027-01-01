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
#ifdef UART_TEST
    .rept 3
    j soc_fail
    .endr
.global external_vector
external_vector:
    j freertos_risc_v_interrupt_handler
    .rept 20
#else
    .rept 24
#endif
    j soc_fail
    .endr
