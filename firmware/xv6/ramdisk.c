// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
#include "types.h"
#include "param.h"
#include "memlayout.h"
#include "riscv.h"
#include "defs.h"
#include "spinlock.h"
#include "sleeplock.h"
#include "fs.h"
#include "buf.h"

#if FSSIZE * BSIZE != RAM_END - PHYSTOP || PHYSTOP % PGSIZE || RAM_END % PGSIZE
#error "reserved disk must match fs.img and consist of whole pages"
#endif

// The buffer cache holds the buffer's sleep lock during this synchronous copy.
void
virtio_disk_rw(struct buf *b, int write)
{
  if (b->dev != ROOTDEV || b->blockno >= FSSIZE)
    panic("ramdisk bounds");
  void *block = (void *)(PHYSTOP + (uint64)b->blockno * BSIZE);
  if (write)
    memmove(block, b->data, BSIZE);
  else
    memmove(b->data, block, BSIZE);
}

void
virtio_disk_init(void)
{
}

void
virtio_disk_intr(void)
{
  panic("unexpected disk interrupt");
}
