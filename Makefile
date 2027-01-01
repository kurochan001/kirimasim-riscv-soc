# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
PYTHON ?= python3
.PHONY: ci m0 m1 fetch build run check

ci:
	$(PYTHON) tools/local_ci.py

m0:
	$(PYTHON) tools/ibex.py all

m1:
	$(PYTHON) tools/ibex.py all --suite m1

fetch build run check:
	$(PYTHON) tools/ibex.py $@
