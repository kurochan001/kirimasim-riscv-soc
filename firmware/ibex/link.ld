/* SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception */
OUTPUT_ARCH(riscv)
ENTRY(_start)
MEMORY { RAM (rwx) : ORIGIN = 0x00100000, LENGTH = 256K }
PHDRS { code PT_LOAD FLAGS(5); data PT_LOAD FLAGS(6); }
SECTIONS
{
    .vectors ORIGIN(RAM) : { KEEP(*(.vectors)) } > RAM :code
    .text ORIGIN(RAM) + 0x80 : {
        KEEP(*(.text.start))
        *(.text .text.*)
        *(.rodata .rodata.* .srodata .srodata.*)
    } > RAM :code
    .data ALIGN(16) : { *(.data .data.* .sdata .sdata.*) } > RAM :data
    .bss (NOLOAD) : ALIGN(4) {
        __bss_start = .;
        *(.bss .bss.* .sbss .sbss.* COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } > RAM :data
    __stack_top = ORIGIN(RAM) + LENGTH(RAM);
    ASSERT(SIZEOF(.vectors) <= 128, "vector area overflow")
    ASSERT(_start == ORIGIN(RAM) + 0x80, "incorrect reset entry")
    ASSERT(__bss_end <= __stack_top - 4096, "no room for stack")
}
