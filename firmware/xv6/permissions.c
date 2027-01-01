// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
// An isolated S-mode test main. Use the port's real walk() and mappages()
// with zero-initialized intermediate tables, before starting the allocator.
#include "types.h"
#include "param.h"
#include "memlayout.h"
#include "riscv.h"
#include "defs.h"

#define RW_PAGE (KERNBASE + 0x70000)
#define RO_PAGE (RW_PAGE + PGSIZE)

static pte_t tables[5][512] __attribute__((aligned(4096)));
extern char etext[], end[];
extern void check_faults(void);

static void
fail(void)
{
  *(volatile uint64 *)0x10000008 = 1;
  for (;;)
    ;
}

static void
map(uint64 va, uint64 pa, uint64 length, int perm, int flags)
{
  if (mappages(tables[0], va, length, pa, perm) < 0)
    fail();
  for (uint64 i = 0; i < length; i += PGSIZE) {
    pte_t *pte = walk(tables[0], va + i, 0);
    if (pte == 0 || PTE2PA(*pte) != pa + i || PTE_FLAGS(*pte) != flags)
      fail();
  }
}

void
main(void)
{
  uint64 text_end = (uint64)etext;
  uint64 data_end = PGROUNDUP((uint64)end);
  if (data_end > RW_PAGE)
    fail();
  tables[0][PX(2, KERNBASE)] = PA2PTE(tables[1]) | PTE_V;
  tables[1][PX(1, KERNBASE)] = PA2PTE(tables[2]) | PTE_V;
  tables[0][PX(2, UART0)] = PA2PTE(tables[3]) | PTE_V;
  tables[3][PX(1, UART0)] = PA2PTE(tables[4]) | PTE_V;

  // The low bytes include V and A, with D only on writable pages.
  map(KERNBASE, KERNBASE, text_end - KERNBASE, PTE_R | PTE_X, 0x4b);
  map(text_end, text_end, data_end - text_end, PTE_R | PTE_W, 0xc7);
  map(UART0, UART0, PGSIZE, PTE_R | PTE_W, 0xc7);
  map(RW_PAGE, RW_PAGE, PGSIZE, PTE_R | PTE_W, 0xc7);
  map(RO_PAGE, RW_PAGE, PGSIZE, PTE_R, 0x43);
  sfence_vma();
  w_satp(MAKE_SATP(tables[0]));
  sfence_vma();
  check_faults();
  fail();
}
