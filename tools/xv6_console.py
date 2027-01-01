#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Check the UART part of the xv6 shell milestone using accepted RX/TX events."""

import argparse
from pathlib import Path
import sys

from rv64 import require
from xv6_run import BANNER

INIT = b"init: starting sh\n"
PROMPT = b"$ "
COMMAND = b"echo XV6_OK\n"
OUTPUT = b"XV6_OK\n"


def check_console(lines):
    # Before input, require the xv6 banner, init's notice and sh's first prompt.
    greeting = BANNER + INIT + PROMPT
    expected = greeting + COMMAND + OUTPUT + PROMPT
    sent = bytearray()
    received = bytearray()
    cycles = {}
    previous = -1
    for line in lines:
        if not line.startswith(("IO rx ", "IO tx ")):
            continue
        _, direction, timestamp, word = line.split()
        cycle = int(timestamp)
        require(cycle > previous and len(word) == 2 and
                all(c in "0123456789abcdefABCDEF" for c in word), "malformed UART event")
        previous = cycle
        byte = int(word, 16)
        if direction == "rx":
            require(len(sent) >= len(greeting), "input arrived before the shell prompt")
            received.append(byte)
            require(COMMAND.startswith(received), "unexpected UART input")
            if received == COMMAND:
                cycles["input_complete"] = cycle
            continue
        sent.append(byte)
        require(expected.startswith(sent), "unexpected UART output")
        if len(sent) == len(greeting):
            cycles["first_prompt"] = cycle
        if len(sent) > len(greeting):
            # The line discipline echoes bytes it has actually consumed.
            echoed = min(len(COMMAND), len(sent) - len(greeting))
            require(echoed <= len(received), "output preceded UART input")
        if len(sent) == len(expected) - len(PROMPT):
            cycles["result_line"] = cycle
    require(received == COMMAND and sent == expected, "incomplete command, result line or prompt")
    cycles["next_prompt"] = previous
    return {"uart_output": sent.decode("ascii"), "uart_input": received.decode("ascii"),
            "cycles": cycles}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", type=Path)
    try:
        with parser.parse_args().events.open() as stream:
            transcript = check_console(stream)
        print("xv6 UART transcript accepted at cycle", transcript["cycles"]["next_prompt"])
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
