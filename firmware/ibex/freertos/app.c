// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
#include "FreeRTOS.h"
#include "task.h"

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

#ifdef PREEMPT
static StaticTask_t control_b;
static StackType_t stack_b[STACK_WORDS];
volatile uint32_t progress;

static void worker(void *arg) {
    (void)arg;
    MARK(worker_entry);
    for (;;) ++progress;
}
#endif

static void priority_task(void *arg) {
    (void)arg;
    MARK(task_entry);
#ifdef PREEMPT
    for (unsigned i = 0; i < 3; ++i) {
        uint32_t old = progress;
        uint32_t saved = 0x13572468u + i;
        // An opaque register operand forces a live value across the context switch.
        __asm__ volatile ("" : "+r"(saved));
        TickType_t start = xTaskGetTickCount();
        MARK(wait_begin);
        vTaskDelay(2);
        MARK(resumed);
        __asm__ volatile ("" : "+r"(saved));
        configASSERT(xTaskGetTickCount() - start >= 2);
        configASSERT(saved == 0x13572468u + i && progress > old);
    }
    done("PREEMPT_OK\n");
#else
    TickType_t start = xTaskGetTickCount();
    MARK(wait_begin);
    vTaskDelay(2);
    MARK(resumed);
    configASSERT(xTaskGetTickCount() - start >= 2);
    done("TASK_OK\n");
#endif
}

int main(void) {
#ifdef PREEMPT
    configASSERT(xTaskCreateStatic(worker, "B", STACK_WORDS, NULL, 1,
                                   stack_b, &control_b));
#endif
    configASSERT(xTaskCreateStatic(priority_task, "A", STACK_WORDS, NULL, 2,
                                   stack_a, &control_a));
    vTaskStartScheduler();
    return 98;
}
