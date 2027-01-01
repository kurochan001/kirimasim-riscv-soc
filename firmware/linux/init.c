// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
// RV64 Linux syscall ABI. No libc or runtime startup code.
static long call(long nr, long first, long second, long third)
{
    register long a7 asm("a7") = nr;
    register long a0 asm("a0") = first;
    register long a1 asm("a1") = second;
    register long a2 asm("a2") = third;
    asm volatile("ecall" : "+r"(a0) : "r"(a1), "r"(a2), "r"(a7) : "memory");
    return a0;
}

static int equals(const char *a, const char *b)
{
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}

#define PRINT(s) call(64, 1, (long)(s), sizeof(s) - 1)

static int clock_advances(void)
{
    long first[2], next[2];
    if (call(113, 1, (long)first, 0)) return 0;
    for (int i = 0; i < 1000; ++i) {
        if (call(113, 1, (long)next, 0)) return 0;
        if (next[0] > first[0] || (next[0] == first[0] && next[1] > first[1])) return 1;
    }
    return 0;
}

__attribute__((noreturn)) void _start(void)
{
    char name[6][65];
    if (call(172, 0, 0, 0) == 1 && call(160, (long)name, 0, 0) == 0 &&
        equals(name[0], "Linux") && equals(name[4], "riscv64") && clock_advances()) {
        // Provide a controlling terminal and a known size so the line editor
        // need not query a human terminal for the cursor position.
        static unsigned short window[4] = {24, 80, 0, 0};
        call(157, 0, 0, 0);                  // setsid
        call(29, 0, 0x540e, 0);              // TIOCSCTTY
        call(29, 0, 0x5414, (long)window);   // TIOCSWINSZ
        PRINT("LINUX_PID1_OK\n");
        static char *argv[] = {"sh", "-i", 0};
        static char *env[] = {"PATH=/bin", "PS1=# ", "HOME=/", "TERM=dumb", 0};
        call(221, (long)"/bin/sh", (long)argv, (long)env);
        PRINT("SHELL_EXEC_FAILED\n");
    } else {
        PRINT("PID1_CHECK_FAILED\n");
    }
    for (;;) call(101, (long)(long[]){60, 0}, 0, 0);
}
