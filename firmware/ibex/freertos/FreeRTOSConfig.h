// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
#pragma once
#define configUSE_PREEMPTION                    1
#define configUSE_IDLE_HOOK                     0
#define configUSE_TICK_HOOK                     0
#define configUSE_TIMERS                        0
#define configUSE_PORT_OPTIMISED_TASK_SELECTION 0
#define configUSE_TIME_SLICING                  0
#define configCPU_CLOCK_HZ                      1000000UL
#define configTICK_RATE_HZ                      500
#define configMAX_PRIORITIES                    5
#define configMINIMAL_STACK_SIZE                160
#define configMAX_TASK_NAME_LEN                 12
#define configTICK_TYPE_WIDTH_IN_BITS           TICK_TYPE_WIDTH_32_BITS
#define configSUPPORT_STATIC_ALLOCATION         1
#define configSUPPORT_DYNAMIC_ALLOCATION        0
#define configKERNEL_PROVIDED_STATIC_MEMORY     1
#define configMTIME_BASE_ADDRESS                0x20010UL
#define configMTIMECMP_BASE_ADDRESS             0x20018UL
#define configISR_STACK_SIZE_WORDS              256
#define INCLUDE_vTaskDelay                      1
#ifndef __ASSEMBLER__
void soc_fail(void) __attribute__((noreturn));
#define configASSERT(test) do { if (!(test)) soc_fail(); } while (0)
#endif
#ifdef IPC_MUTEX
#define configUSE_MUTEXES                       1
#endif
#if defined(IPC_MUTEX) || defined(VERIFY_UART)
#define INCLUDE_uxTaskPriorityGet               1
#endif
#ifdef VERIFY_UART
#define INCLUDE_eTaskGetState                   1
#endif
