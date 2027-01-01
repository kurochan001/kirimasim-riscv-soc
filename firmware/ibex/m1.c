// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
#include <stdint.h>

#define TIME ((volatile uint32_t *)0x20010)
#define COMPARE ((volatile uint32_t *)0x20018)
#define CSR(reg) ({ uint32_t x; __asm__ volatile ("csrr %0, " #reg : "=r"(x)); x; })

static volatile unsigned ecalls, ticks;
extern const char ecall_site[];

__attribute__((noreturn)) void unexpected(void) {
    *(volatile uint32_t *)0x20004 = 99;
    for (;;) {}
}

__attribute__((interrupt("machine"))) void handle_exception(void) {
    uint32_t pc = CSR(mepc);
    if (CSR(mcause) != 11 || pc != (uintptr_t)ecall_site)
        unexpected();
    ++ecalls;
    __asm__ volatile ("csrw mepc, %0" :: "r"(pc + 4));
}

static inline void set_compare(uint32_t hi, uint32_t lo) {
    COMPARE[0] = UINT32_MAX;
    COMPARE[1] = hi;
    COMPARE[0] = lo;
}

__attribute__((interrupt("machine"))) void handle_timer(void) {
    if (CSR(mcause) != 0x80000007 || !(CSR(mip) & 128))
        unexpected();
    // The test runs entirely in high word 1 after the forced rollover.
    if (++ticks < 3)
        set_compare(1, TIME[0] + 128);
    else
        set_compare(UINT32_MAX, UINT32_MAX);
    if (CSR(mip) & 128)
        unexpected();
}

static int check_rollover(void) {
    uint32_t high, low, after;
    unsigned retries = 0;
    TIME[1] = 0;
    TIME[0] = UINT32_MAX - 4;
    do {
        high = TIME[1];
        __asm__ volatile ("nop; nop; nop; nop" ::: "memory");
        low = TIME[0];
        after = TIME[1];
        if (high != after)
            ++retries;
    } while (high != after);
    return high == 1 && low < 128 && retries == 1;
}

int main(void) {
    if (CSR(mtvec) != 0x00100001 || ecalls || ticks)
        return 10;
    __asm__ volatile (".global ecall_site\necall_site: ecall\n"
                      ".global after_ecall\nafter_ecall: nop" ::: "memory");
    if (ecalls != 1)
        return 11;
    if (!check_rollover())
        return 12;
    __asm__ volatile ("csrci mstatus, 8\ncsrw mie, %0" :: "r"(128) : "memory");
    set_compare(1, TIME[0] + 48);
    while (!(CSR(mip) & 128)) {}
    for (unsigned i = 0; i < 8; ++i)
        __asm__ volatile ("nop");
    if (ticks || !(CSR(mip) & 128))
        return 13;
    __asm__ volatile (".global unmask\nunmask: csrsi mstatus, 8" ::: "memory");

    uint32_t sum = 0;
    for (uint32_t i = 1; i <= 150; ++i) {
        sum += i;
        __asm__ volatile ("" : "+r"(sum));
    }
    __asm__ volatile ("csrci mstatus, 8" ::: "memory");
    if (sum != 11325 || ticks != 3 || (CSR(mip) & 128))
        return 14;
    for (const char *p = "TIMER_OK\n"; *p; ++p)
        *(volatile uint32_t *)0x20000 = (uint8_t)*p;
    return 0;
}
