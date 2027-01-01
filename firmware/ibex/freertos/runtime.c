// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
#include "string.h"

void *memset(void *dst, int byte, size_t n) {
    unsigned char *p = dst;
    while (n--) *p++ = (unsigned char)byte;
    return dst;
}

void *memcpy(void *dst, const void *src, size_t n) {
    unsigned char *p = dst;
    const unsigned char *q = src;
    while (n--) *p++ = *q++;
    return dst;
}

int memcmp(const void *left, const void *right, size_t n) {
    const unsigned char *p = left, *q = right;
    while (n--) {
        if (*p != *q) return *p - *q;
        ++p;
        ++q;
    }
    return 0;
}

size_t strlen(const char *s) {
    size_t n = 0;
    while (s[n]) ++n;
    return n;
}
