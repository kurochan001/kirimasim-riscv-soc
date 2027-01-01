// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
#include "FreeRTOS.h"
#include "task.h"
#include "queue.h"
#include "harness.h"

#define DATA (*(volatile uint32_t *)0x20020)
#define STATUS (*(volatile uint32_t *)0x20024)
#define CONTROL (*(volatile uint32_t *)0x20028)
enum { RX_FULL = 1, TX_READY = 2, OVERRUN = 4, FRAMING = 8 };

static StaticTask_t control_b;
static StackType_t stack_b[STACK_WORDS];
static StaticQueue_t storage;
static uint8_t buffer[1];
static QueueHandle_t bytes;
#ifdef VERIFY_UART
static TaskHandle_t receiver_task;
#endif

void freertos_risc_v_application_interrupt_handler(void) {
    BaseType_t wake = pdFALSE;
    MARK(uart_handler);
    configASSERT((STATUS & (RX_FULL | OVERRUN | FRAMING)) == RX_FULL);
    uint8_t byte = DATA;
    configASSERT(xQueueSendFromISR(bytes, &byte, &wake) == pdPASS);
    configASSERT(wake == pdTRUE);
    portYIELD_FROM_ISR(wake);
}

static void send(const char *s) {
    while (*s) {
        while (!(STATUS & TX_READY)) {}
        DATA = (uint8_t)*s++;
    }
    while (!(STATUS & TX_READY)) {}
}

static void receiver(void *arg) {
    (void)arg;
    uint8_t request;
    CONTROL = 1;
#ifdef VERIFY_UART
    configASSERT(uxTaskPriorityGet(NULL) == 2);
    MARK(uart_high);
#endif
    MARK(uart_wait);
    configASSERT(xQueueReceive(bytes, &request, 20) == pdPASS && request == 'P');
    MARK(uart_awake);
    send("OK\n");
    CONTROL = 0;
    while (!(STATUS & OVERRUN)) {}
    configASSERT((STATUS & (RX_FULL | FRAMING)) == RX_FULL);
    configASSERT(DATA == '!');
    STATUS = OVERRUN;
    configASSERT(STATUS == TX_READY);
    MARK(uart_recovered);
    CONTROL = 1;
    MARK(uart_wait_again);
    configASSERT(xQueueReceive(bytes, &request, 20) == pdPASS && request == '?');
    MARK(uart_awake_again);
    send("A\n");
    done("UART_OK\n");
}

static void worker(void *arg) {
    (void)arg;
#ifdef VERIFY_UART
    configASSERT(uxTaskPriorityGet(NULL) == 1);
    configASSERT(eTaskGetState(receiver_task) == eBlocked);
    MARK(uart_low);
#endif
    *(volatile uint32_t *)0x20000 = '.';
    for (;;) {}
}

int main(void) {
    bytes = xQueueCreateStatic(1, sizeof(uint8_t), buffer, &storage);
    configASSERT(bytes);
    configASSERT(xTaskCreateStatic(worker, "worker", STACK_WORDS, NULL, 1, stack_b, &control_b));
    TaskHandle_t task = xTaskCreateStatic(receiver, "receiver", STACK_WORDS, NULL, 2, stack_a, &control_a);
    configASSERT(task);
#ifdef VERIFY_UART
    receiver_task = task;
#endif
    vTaskStartScheduler();
    return 98;
}
