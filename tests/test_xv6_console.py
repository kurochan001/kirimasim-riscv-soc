# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""UART fixtures exercise the transcript checker without claiming a boot."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from xv6_console import check_console


def events(greeting=b"\nxv6 kernel is booting\n\ninit: starting sh\n$ ",
           command=b"echo XV6_OK\n", reply=b"XV6_OK\n$ "):
    stream = [("tx", c) for c in greeting]
    for c in command:
        stream.extend([("rx", c), ("tx", c)])
    stream.extend(("tx", c) for c in reply)
    return [f"IO {direction} {i} {byte:02x}" for i, (direction, byte) in enumerate(stream)]


class Xv6Console(unittest.TestCase):
    def test_echo_and_distinct_result(self):
        result = check_console(events())
        self.assertEqual(result["uart_input"], "echo XV6_OK\n")
        self.assertTrue(result["uart_output"].endswith("$ echo XV6_OK\nXV6_OK\n$ "))
        marks = list(result["cycles"].values())
        self.assertEqual(marks, sorted(set(marks)))

    def test_command_echo_or_partial_success_is_insufficient(self):
        for reply in (b"$ ", b"XV6_OK\n", b"XV6_OK\n$", b"echo XV6_OK\n$ ",
                      b" XV6_OK\n$ ", b"XV6_OK\ninit: starting sh\n$ ", b"XV6_OK\n$ panic"):
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                check_console(events(reply=reply))

    def test_requires_real_input_after_init_and_prompt(self):
        correct = events()
        for stream in (events(greeting=b"$ "), events(command=b"echo XV6_NO\n"),
                       [s for s in correct if " rx " not in s],
                       ["IO rx 0 65", *correct], [*correct, "IO rx 200 65"],
                       correct[:-1] + ["IO tx 0 20"], [*correct, "IO tx 201 xx"]):
            with self.assertRaises(ValueError):
                check_console(stream)


class Xv6ShellRun(unittest.TestCase):
    def test_requires_uart_interrupt_and_write_response(self):
        from xv6_shell_check import check_exchange
        trace = events()
        first = next(i for i, s in enumerate(trace) if s.startswith("IO rx "))
        trace.insert(first, "IO claim 43 10")
        trace.extend(["IO complete 90 10", "XV6 prompt 100"])
        self.assertEqual(check_exchange(trace)["final_response"], 100)
        for bad in (trace[:-1], trace + ["CVA6 exit 102 1"], trace + ["XV6 prompt 101"],
                    [s for s in trace if not s.startswith("IO claim ")],
                    [s.replace("claim 43 10", "claim 43 11") for s in trace]):
            with self.assertRaises(ValueError):
                check_exchange(bad)
