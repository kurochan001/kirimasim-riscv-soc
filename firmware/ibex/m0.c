// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
#include <stdint.h>

static volatile uint32_t scratch;

int main(void) {
    if (scratch != 0)
        return 1;
    scratch = 0x44332211;
    if (scratch != 0x44332211)
        return 2;
    ((volatile uint8_t *)&scratch)[1] = 0xaa;
    if (scratch != 0x4433aa11)
        return 3;

    // Separate a completed self-test from an exit code or a hung startup.
    __asm__ volatile (".global ram_ok\nram_ok: nop" ::: "memory");
#if defined(NONZERO)
    return 7;
#elif defined(SPIN)
    __asm__ volatile (".global spin\nspin: j spin");
    __builtin_unreachable();
#else
    for (const char *s = "HELLO\n"; *s; ++s)
        *(volatile uint32_t *)0x20000 = (uint8_t)*s;
    return 0;
#endif
}
