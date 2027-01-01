# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
PYTHON ?= python3
.PHONY: ci m0 m1 m2 m3 regress fetch build run check

ci:
	$(PYTHON) tools/local_ci.py

regress: m0 m1 m2 m3

m0 m1 m2 m3:
	$(PYTHON) tools/ibex.py all --suite $@

fetch build run check:
	$(PYTHON) tools/ibex.py $@
