#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Run the same offline checks here and in GitHub Actions."""

from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    for command in (
        [".github/scripts/check_ai_policy.py", *sys.argv[1:]],
        ["-m", "unittest", "discover", "-s", "tests", "-v"],
    ):
        result = subprocess.run([sys.executable, "-B", *command], cwd=ROOT)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
