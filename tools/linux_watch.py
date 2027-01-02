#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Show a long Linux boot as a live terminal screen. Reads the event log only."""

import argparse
import locale
from pathlib import Path
import re
import shutil
import sys
import time
import unicodedata

from cva6 import BUILD
from linux_qemu import terminal_text
from sim_common import load

# Length of the Verilator run in docs/results/linux-verilator.json. It scales
# the bar and the time left. It is not an expected value for any check.
TOTAL = 593_075_197
STEPS = (("OpenSBI", "OpenSBI v", "OpenSBI"),
         ("Linux kernel", "Linux version", "Linux カーネル"),
         ("SCSI subsystem", "SCSI subsystem initialized", "SCSI の初期化"),
         ("Last kernel messages", "Key type .fscrypt registered", "カーネル初期化の終盤"),
         ("PID 1", "\nLINUX_PID1_OK\n", "PID 1"),
         ("uname -m → riscv64", "\nriscv64\n", "uname -m → riscv64"),
         ("Shell reply", "\nSOC_OK_", "シェルの応答"))
WORDS = {"en": ("cycles", "cycles/s", "elapsed", "left", "timer interrupts", "log updated", "s ago",
                "estimating", "finished", "replay at 3,010 cycles/s"),
         "ja": ("サイクル", "サイクル/秒", "経過", "残り 約", "タイマー割り込み", "ログの更新", "秒前",
                "計算中", "終了", "記録の再生。時間は毎秒 3,010 サイクルで換算")}
REPLAY_SPEED = 3010
GREEN, YELLOW, GREY, BOLD, RESET = "\033[32m", "\033[33m", "\033[90m", "\033[1m", "\033[0m"
EVENT = re.compile(rb"^(?:RV64 cycle (\d+)|UART tx (\d+) ([0-9a-fA-F]{2})|MTIP (\d+) 1 .*|RV64 stop (\d+).*)\n", re.M)


def parse(data):
    """Return (cycle, kind, byte) for each complete line of interest."""
    events, last = [], 0
    for beat, tx, value, timer, stop in EVENT.findall(data):
        last = int(beat or tx or timer or stop)
        kind = "uart" if tx else "timer" if timer else "stop" if stop else "beat"
        events.append((last, kind, bytes.fromhex(value.decode())))
    return events


def reached(text):
    return [mark in text for _, mark, _ in STEPS]


def clock(seconds, lang):
    minutes = int(seconds) // 60
    return f"{minutes // 1440}{'日' if lang == 'ja' else 'd'} {minutes // 60 % 24:02}:{minutes % 60:02}"


def fit(line, columns):
    """Cut a line to the terminal width, counting wide characters twice."""
    width = 0
    for i, char in enumerate(line):
        width += 2 if unicodedata.east_asian_width(char) in "FW" else 1
        if width > columns:
            return line[:i]
    return line


def frame(events, title, elapsed, speed, age=None, verdict=None, lang="en", size=(100, 32)):
    columns, rows = size[0] - 1, size[1]
    unit, rate, spent, left, timer, updated, ago, unknown, finished, _ = WORDS[lang]
    cycle = events[-1][0] if events else 0
    uart = terminal_text(b"".join(e[2] for e in events))
    uart = "".join(c for c in uart if c in "\n\t" or c.isprintable()).expandtabs()
    ended = verdict or (finished if any(e[1] == "stop" for e in events) else None)
    ratio = min(cycle / TOTAL, 1)
    bar = max(10, columns - 8)
    full = int(ratio * bar)
    remaining = ended or (f"{left} {clock(max(TOTAL - cycle, 0) / speed, lang)}" if speed else unknown)
    numbers = [f"{cycle:,} / ~{TOTAL:,} {unit}   {speed:,.0f} {rate}   {spent} {clock(elapsed, lang)}   {remaining}",
               f"{timer} {sum(e[1] == 'timer' for e in events):,}"
               + ("" if age is None else f"   {updated} {age:,.0f} {ago}")]
    lines = [BOLD + fit(title, columns) + RESET,
             f"{GREEN}{'█' * full}{GREY}{'░' * (bar - full)}{RESET} {ratio * 100:5.1f}%",
             *(fit(n, columns) for n in numbers), ""]
    done = reached(uart)
    current = done.index(False) if False in done else None
    for i, (english, _, japanese) in enumerate(STEPS):
        name = japanese if lang == "ja" else english
        mark, color = ("✓", GREEN) if done[i] else ("▶", YELLOW) if i == current else ("·", GREY)
        lines.append(f"{color}{mark} {name}{RESET}")
    lines += ["", f"{GREY}── UART {'─' * (columns - 8)}{RESET}"]
    room = max(3, rows - len(lines) - 1)
    return lines + [fit(line, columns) for line in uart.split("\n")[-room:]]


def live(log, samples, lang, size):
    """Draw the current state of a log. The speed covers the last 15 minutes."""
    now, events = time.time(), parse(log.read_bytes())
    metadata, result = log.parent / "inputs.json", log.parent / "result.json"
    start = (metadata if metadata.exists() else log).stat()
    start = start.st_mtime if metadata.exists() else getattr(start, "st_birthtime", start.st_mtime)
    changed = log.stat().st_mtime
    cycle = events[-1][0] if events else 0
    if not samples or samples[-1][1] != cycle:
        samples[:] = [s for s in samples if changed - s[0] < 900] + [(changed, cycle)]
    (t0, c0), (t1, c1) = samples[0], samples[-1]
    if t1 - t0 < 60:  # just opened: use the average since the start
        t0, c0 = start, 0
    speed = (c1 - c0) / (t1 - t0) if t1 > t0 else 0
    verdict = None
    if result.exists():
        data = load(result)
        verdict = data.get("error") or data.get("uart_check") or WORDS[lang][8]
        now = changed
    title = f"kirimasim · CVA6 RV64 Linux   {time.strftime('%m-%d %H:%M:%S')}"
    return frame(events, title, now - start, speed, None if verdict else now - changed, verdict, lang, size)


def replay(events, position, lang, size):
    cycle = int(position * events[-1][0])
    title = f"CVA6 RV64 Linux   {WORDS[lang][9]}"
    return frame([e for e in events if e[0] <= cycle], title, cycle / REPLAY_SPEED, REPLAY_SPEED, lang=lang, size=size)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", nargs="?", type=Path, default=BUILD / "linux-native/events.log")
    parser.add_argument("--replay", type=float, metavar="SECONDS", help="play a finished log in this many seconds")
    parser.add_argument("--once", action="store_true", help="print one screen and exit")
    parser.add_argument("--lang", choices=WORDS,
                        default="ja" if (locale.getlocale()[0] or "").startswith("ja") else "en")
    args = parser.parse_args()
    if not args.log.exists():
        sys.exit(f"no event log at {args.log}")
    events = parse(args.log.read_bytes()) if args.replay else []
    if args.replay is not None and (args.replay <= 0 or not events):
        sys.exit("use a positive replay time and a log with events")
    samples, begin = [], time.monotonic()

    def draw():
        size = shutil.get_terminal_size((100, 32))
        if args.replay:
            position = 1 if args.once else min((time.monotonic() - begin) / args.replay, 1)
            return replay(events, position, args.lang, size)
        return live(args.log, samples, args.lang, size)

    if args.once or not sys.stdout.isatty():
        print("\n".join(draw()))
        return
    sys.stdout.write("\033[?1049h\033[?25l")
    try:
        while True:
            sys.stdout.write("\033[H" + "\n".join(line + "\033[K" for line in draw()) + "\033[J")
            sys.stdout.flush()
            time.sleep(0.2 if args.replay else 2)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\033[?25h\033[?1049l")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
