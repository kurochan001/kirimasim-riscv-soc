/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
.section .vectors,"ax"
.option norvc
.global vectors
vectors:
    j handle_exception
    .rept 6
    j unexpected
    .endr
.global timer_vector
timer_vector:
    j handle_timer
    .rept 24
    j unexpected
    .endr
