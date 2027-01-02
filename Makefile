# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
PYTHON ?= python3
.PHONY: m7a-1 m7a-2 m7a-3 m7a-4 m7a-5 m7a-6-time m7a-6-timer m7a-6-io m7a-6 m7a-7 ci m0 m1 m2 m3 m4 m5 m6 regress fetch build run check

ci:
	$(PYTHON) tools/local_ci.py

regress: m0 m1 m2 m3

m0 m1 m2 m3 m4 m5 m6:
	$(PYTHON) tools/ibex.py all --suite $@

fetch build run check:
	$(PYTHON) tools/ibex.py $@

m7a-1:
	$(PYTHON) tools/cva6.py all

m7a-2:
	$(PYTHON) tools/cva6.py all --case hello64

m7a-3:
	$(PYTHON) tools/cva6.py all --case burst
	$(PYTHON) tools/cva6.py all --case memory

m7a-4:
	$(PYTHON) tools/cva6.py all --case privilege
	$(PYTHON) tools/cva6.py all --case split --vector-mux

m7a-5:
	$(PYTHON) tools/cva6.py all --case mmu-exec
	$(PYTHON) tools/cva6.py all --case mmu

m7a-6-time:
	$(PYTHON) tools/cva6.py all --case rdtime

m7a-6-timer:
	$(PYTHON) tools/cva6.py all --case timer --vector-mux

m7a-6-io:
	$(PYTHON) tools/cva6.py all --case plic --vector-mux
	$(PYTHON) tools/cva6.py all --case uart

m7a-6: m7a-6-time m7a-6-timer m7a-6-io

m7a-7:
	$(PYTHON) tools/cva6_perf.py

.PHONY: m7b-build
m7b-build:
	$(PYTHON) tools/xv6.py build

.PHONY: m7b-banner
m7b-banner:
	$(PYTHON) tools/xv6_run.py

.PHONY: m7b-disk m7b-disk-check
m7b-disk:
	$(PYTHON) tools/xv6_disk.py
	$(PYTHON) tools/xv6_disk_check.py

m7b-disk-check:
	$(PYTHON) tools/xv6_disk_check.py

.PHONY: m7b-timer m7b-permissions
m7b-timer m7b-permissions:
	$(PYTHON) tools/xv6_probe.py $(patsubst m7b-%,%,$@)
	$(PYTHON) tools/xv6_probe_check.py $(patsubst m7b-%,%,$@)

XV6_SHELL_SECONDS ?= 86400
.PHONY: m7b-shell m7b-shell-check
m7b-shell:
	$(PYTHON) tools/xv6_disk.py --shell --wall-limit $(XV6_SHELL_SECONDS)
	$(PYTHON) tools/xv6_shell_check.py

m7b-shell-check:
	$(PYTHON) tools/xv6_shell_check.py

.PHONY: linux-image qemu-sbi qemu-linux linux-console
linux-image:
	$(PYTHON) tools/linux_image.py

qemu-sbi:
	$(PYTHON) tools/linux_qemu.py --sbi

qemu-linux:
	$(PYTHON) tools/linux_qemu.py

linux-console:
	$(PYTHON) tools/linux_qemu.py --interactive

SBI_RTL_SECONDS ?= 86400
LINUX_RTL_SECONDS ?= 259200
.PHONY: rtl-sbi rtl-linux linux-status linux-watch
rtl-sbi:
	$(PYTHON) tools/linux_rtl.py --sbi --wall-limit $(SBI_RTL_SECONDS)

rtl-linux:
	$(PYTHON) tools/linux_rtl.py --wall-limit $(LINUX_RTL_SECONDS)

linux-status:
	$(PYTHON) tools/linux_status.py

linux-watch:
	$(PYTHON) tools/linux_watch.py

NATIVE_LINUX_SECONDS ?= 604800
.PHONY: rtl-linux-native
rtl-linux-native:
	$(PYTHON) tools/linux_native.py --wall-limit $(NATIVE_LINUX_SECONDS)
