// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
#pragma once
#define MARK(name) __asm__ volatile (".global " #name "\n" #name ": nop" ::: "memory")
#define STACK_WORDS 256
static StaticTask_t control_a;
static StackType_t stack_a[STACK_WORDS];

void soc_fail(void) {
    *(volatile uint32_t *)0x20004 = 99;
    for (;;) {}
}

static void done(const char *s) {
    while (*s) *(volatile uint32_t *)0x20000 = (uint8_t)*s++;
    *(volatile uint32_t *)0x20004 = 0;
    for (;;) {}
}
