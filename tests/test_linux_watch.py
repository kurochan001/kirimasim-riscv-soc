# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Check the live boot screen with synthetic event logs."""

import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from linux_watch import STEPS, fit, frame, live, parse, reached, replay


def uart(text, cycle):
    return "".join(f"UART tx {cycle + i} {b:02x}\n" for i, b in enumerate(text.encode()))


def plain(lines):
    return re.sub(r"\x1b\[[0-9;]*m", "", "\n".join(lines))


class BootScreen(unittest.TestCase):
    def test_events_skip_partial_and_unrelated_lines(self):
        log = (b"RV64 loading\nRV64 cycle 65536\nUART tx 70000 4f\nUART rx 70001 41\n"
               b"MTIP 80000 1 00000000000000ff 00000000000000f0\nMTIP 80100 0 0100 0200\nUART tx 9000")
        self.assertEqual(parse(log), [(65536, "beat", b""), (70000, "uart", b"O"), (80000, "timer", b"")])

    def test_command_echo_is_not_a_reply(self):
        text = "\nLINUX_PID1_OK\n# uname -m\n"
        self.assertEqual(reached(text)[-3:], [True, False, False])
        text += "riscv64\n# printf 'SOC_OK_%s\\n' 4711\n"
        self.assertEqual(reached(text)[-3:], [True, True, False])
        self.assertTrue(reached(text + "SOC_OK_4711\n# ")[-1])

    def test_current_stage_and_remaining_time(self):
        events = parse((uart("OpenSBI v1.10\n", 1000) + "RV64 cycle 65536\n").encode())
        for lang, name in (("en", STEPS[1][0]), ("ja", STEPS[1][2])):
            screen = plain(frame(events, "run", 90, 3000, 4, lang=lang))
            self.assertIn("✓ OpenSBI", screen)
            self.assertIn("▶ " + name, screen)
            self.assertEqual(screen.count("▶"), 1)
        self.assertIn("left 2d 06:54", plain(frame(events, "run", 90, 3000)))
        self.assertIn("estimating", plain(frame([], "run", 0, 0)))

    def test_width_and_control_characters(self):
        self.assertEqual(fit("カーネル", 5), "カー")
        events = parse(uart("a\x1b[2J" + "b" * 200 + "\n", 1).encode())
        screen = frame(events, "x" * 200, 0, 1, size=(60, 20))
        self.assertNotIn("\x1b[2J", "\n".join(screen))
        self.assertLessEqual(len(screen), 20)
        self.assertLess(max(len(line) for line in plain(screen).split("\n")), 60)

    def test_live_speed_and_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            log, samples = Path(tmp, "events.log"), []
            Path(tmp, "inputs.json").write_text("{}")
            start = Path(tmp, "inputs.json").stat().st_mtime
            for seconds, cycle in ((100, 65536), (200, 365536)):
                log.write_text(f"RV64 cycle {cycle}\n")
                os.utime(log, (start + seconds, start + seconds))
                screen = plain(live(log, samples, "en", (100, 32)))
            self.assertIn("3,000 cycles/s", screen)
            Path(tmp, "result.json").write_text(json.dumps({"error": "simulation error or timeout"}))
            self.assertIn("simulation error or timeout", plain(live(log, samples, "en", (100, 32))))

    def test_replay_hides_later_events(self):
        events = parse(("RV64 cycle 100\n" + uart("late", 900) + "RV64 cycle 1000\nRV64 stop 1000\n").encode())
        self.assertEqual(events[-1], (1000, "stop", b""))
        self.assertNotIn("late", plain(replay(events, 0.5, "en", (100, 32))))
        self.assertIn("finished", plain(replay(events, 1, "en", (100, 32))))
