// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
#include "FreeRTOS.h"
#include "task.h"
#include "queue.h"
#include "semphr.h"
#include "harness.h"

static StaticTask_t control_b;
static StackType_t stack_b[STACK_WORDS];
static StaticQueue_t storage;
static QueueHandle_t channel;

#if defined(IPC_QUEUE)
static const uint32_t messages[] = {0xf00d0001, 0x80001234, 0x12345678};
static uint8_t bytes[sizeof(messages)];
#elif defined(IPC_MUTEX)
static StaticSemaphore_t gate_storage;
static SemaphoreHandle_t gate;
static volatile unsigned owner;
#elif defined(IPC_SEMAPHORE)
static volatile unsigned payload;
#else
#error "unknown IPC test"
#endif

static void high(void *arg) {
    (void)arg;
    MARK(ipc_entry);
#ifdef IPC_QUEUE
    uint32_t value;
    MARK(queue_wait);
    for (unsigned i = 0; i < 3; ++i) {
        configASSERT(xQueueReceive(channel, &value, 10) == pdTRUE);
        configASSERT(value == messages[i]);
        configASSERT(uxQueueMessagesWaiting(channel) == 2 - i);
        MARK(queue_read);
    }
    TickType_t start = xTaskGetTickCount();
    MARK(timeout_start);
    configASSERT(xQueueReceive(channel, &value, 2) == errQUEUE_EMPTY);
    configASSERT(xTaskGetTickCount() - start >= 2);
    MARK(timeout_end);
    done("QUEUE_OK\n");
#elif defined(IPC_SEMAPHORE)
    configASSERT(xSemaphoreTake(channel, 0) == pdFALSE);
    MARK(sem_wait);
    configASSERT(xSemaphoreTake(channel, 10) == pdTRUE);
    configASSERT(payload == 0x5a5a);
    configASSERT(xSemaphoreTake(channel, 0) == pdFALSE);
    MARK(sem_awake);
    done("SEMAPHORE_OK\n");
#elif defined(IPC_MUTEX)
    configASSERT(xSemaphoreTake(gate, 10) == pdTRUE);
    configASSERT(owner == 1 && xSemaphoreTake(channel, 0) == pdFALSE);
    MARK(mutex_wait);
    configASSERT(xSemaphoreTake(channel, 10) == pdTRUE);
    configASSERT(owner == 0);
    owner = 2;
    MARK(mutex_acquired);
    owner = 0;
    configASSERT(xSemaphoreGive(channel) == pdTRUE);
    configASSERT(xSemaphoreTake(gate, 10) == pdTRUE);
    MARK(mutex_complete);
    done("MUTEX_OK\n");
#endif
}

static void low(void *arg) {
    (void)arg;
    MARK(ipc_peer);
#ifdef IPC_QUEUE
    // Fill the FIFO before the unblocked receiver can run.
    vTaskSuspendAll();
    for (unsigned i = 0; i < 3; ++i) {
        configASSERT(xQueueSend(channel, &messages[i], 0) == pdTRUE);
        MARK(queue_written);
    }
    configASSERT(uxQueueMessagesWaiting(channel) == 3);
    configASSERT(xQueueSend(channel, &messages[0], 0) == errQUEUE_FULL);
    MARK(queue_full);
    (void)xTaskResumeAll();
#elif defined(IPC_SEMAPHORE)
    payload = 0x5a5a;
    MARK(sem_signal);
    configASSERT(xSemaphoreGive(channel) == pdTRUE);
#elif defined(IPC_MUTEX)
    configASSERT(uxTaskPriorityGet(NULL) == 1);
    configASSERT(xSemaphoreTake(channel, 0) == pdTRUE);
    owner = 1;
    MARK(mutex_held);
    configASSERT(xSemaphoreGive(gate) == pdTRUE);
    configASSERT(uxTaskPriorityGet(NULL) == 2 && owner == 1);
    MARK(mutex_inherited);
    owner = 0;
    configASSERT(xSemaphoreGive(channel) == pdTRUE);
    configASSERT(uxTaskPriorityGet(NULL) == 1 && owner == 0);
    MARK(mutex_restored);
    configASSERT(xSemaphoreGive(gate) == pdTRUE);
#endif
    for (;;) {}
}

int main(void) {
#ifdef IPC_QUEUE
    channel = xQueueCreateStatic(3, sizeof(uint32_t), bytes, &storage);
#elif defined(IPC_SEMAPHORE)
    channel = xSemaphoreCreateBinaryStatic(&storage);
#elif defined(IPC_MUTEX)
    channel = xSemaphoreCreateMutexStatic(&storage);
    gate = xSemaphoreCreateBinaryStatic(&gate_storage);
    configASSERT(gate);
#endif
    configASSERT(channel);
    configASSERT(xTaskCreateStatic(low, "low", STACK_WORDS, NULL, 1, stack_b, &control_b));
    configASSERT(xTaskCreateStatic(high, "high", STACK_WORDS, NULL, 2, stack_a, &control_a));
    vTaskStartScheduler();
    return 98;
}
