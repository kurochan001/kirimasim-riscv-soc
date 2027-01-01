# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Host-only tests. The traces below are synthetic, not boot evidence."""
from hashlib import sha256
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import ibex
from ibex_check import check_ipc, evaluate


class IbexInputs(unittest.TestCase):
    def test_rtl_lock(self):
        files = ibex.SOURCES["rtl"]
        self.assertEqual(len(files), 37)
        self.assertEqual(len({r["path"] for r in files}), len(files))
        for item in files:
            self.assertRegex(item["path"], r"^[a-z0-9_]+\.v$")
            self.assertRegex(item["sha256"], "^[a-f0-9]{64}$")

    def test_offline_checksum(self):
        item = {"path": "test.v", "sha256": sha256(b"valid").hexdigest()}
        with TemporaryDirectory() as folder, patch.object(ibex, "RTL", Path(folder) / "rtl"), \
                patch.dict(ibex.SOURCES, rtl=[item]):
            source = Path(folder) / item["path"]
            source.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "checksum"):
                ibex.sources(True, source.parent)
            source.write_bytes(b"valid")
            cached, = ibex.sources(True, source.parent)
            cached.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "modified"):
                ibex.sources()

    def test_layout_and_rejections(self):
        entry = ibex.ENTRY
        symbols = {"_start": entry, "__stack_top": ibex.BASE + ibex.SIZE,
                   "__bss_start": entry + 4, "__bss_end": entry + 8}
        header = struct.pack("<16sHHIIIIIHHHHHH", b"\x7fELF\x01\x01\x01", 2, 243, 1,
                             entry, 52, 0, 0, 52, 32, 1, 0, 0, 0)
        def image(addr=entry, size=4, flags=5):
            phdr = struct.pack("<8I", 1, 84, addr, addr, size, 8, flags, 4)
            return header + phdr + b"\x11\x22\x33\x44"

        words = ibex.ram_image(image(), symbols).splitlines()
        self.assertEqual(len(words), 65536)
        self.assertEqual(words[:34], ["00000000"] * 32 + ["44332211", "a5a5a5a5"])
        for bad in (image(0), image(entry + 4), image(size=5), image(flags=6),
                    image().replace(b"ELF\x01", b"ELF\x02")):
            with self.assertRaises(ValueError):
                ibex.ram_image(bad, symbols)


class IbexChecks(unittest.TestCase):
    start = ("SOC fetch 00100080\nSOC word 00040117\nSOC retire 4 00100080 3\n"
             "SOC retire 35 00100100 3\n")
    hello = ("".join(f"SOC char {byte:02x}\n" for byte in b"HELLO\n") +
             "SOC io 59 1 00020004 00000000 f\nSOC exit 60 00000000 34 14\n")
    nonzero = "SOC io 59 1 00020004 00000007 f\nSOC exit 60 00000007 34 14\n"
    spin = "SOC retire 97 00100104 3\nSOC retire 99 00100104 3\nSOC limit 100\n"

    def verdict(self, case, log, **changes):
        run = dict(test=case, cycle_limit=100, returncode=0, host_timeout=False,
                   firmware={"first_word": "00040117", "symbols": {"ram_ok": 0x100100,
                                                                    "spin": 0x100104}})
        return evaluate({**run, **changes}, log)[0]["verdict"]

    def test_exit(self):
        log = self.start + self.hello
        self.assertEqual(self.verdict("hello", log), "PASS")
        for original, changed in (("00100080", "00100084"), ("00040117", "00000000"),
                                  ("00100100", "001000fc"), ("char 48", "char 47"),
                                  ("exit 60", "exit 61"), ("io 59", "io 0"),
                                  ("SOC exit", "SOC fault"), ("SOC word", "SOC trap")):
            with self.subTest(original=original):
                self.assertEqual(self.verdict("hello", log.replace(original, changed)), "FAIL")

    def test_only_intended_failure_passes(self):
        log = self.start + self.nonzero
        self.assertEqual(self.verdict("nonzero", log), "PASS")
        for bad in ("", log.replace("00000007", "00000001"), log + "SOC fault\n",
                    log + self.nonzero, self.nonzero, self.start + "SOC exit 60 7 1 1\n"):
            self.assertEqual(self.verdict("nonzero", bad), "FAIL")
        self.assertEqual(self.verdict("nonzero", log, returncode=1), "FAIL")

    def test_timeout_requires_progress(self):
        log = self.start + self.spin
        self.assertEqual(self.verdict("spin", log), "PASS")
        for bad in (self.start + "SOC limit 100\n", log.replace("97", "99"),
                    log.replace("99", "42"), log.replace("100\n", "98\n"),
                    log.replace("00100104", "00100108"), log.replace("97", "40")):
            self.assertEqual(self.verdict("spin", bad), "FAIL")
        self.assertEqual(self.verdict("spin", log, host_timeout=True), "FAIL")

    def test_timer_sequence(self):
        # A compact synthetic trace, deliberately independent of measured cycle counts.
        fw = {"first_word": "00040117", "symbols": {"after_ecall": 0x100088, "unmask": 0x10008c}}
        prefix = self.start.split("SOC retire 35")[0]
        log = prefix + ("SOC trap 5 0b\nSOC retire 6 00100000 3\nSOC mret 7\n"
                        "SOC retire 8 00100088 3\n")
        for n, value in enumerate((0, 5, 1, 1, 9, 1)):
            log += f"SOC time {9+n} {value}\n"
        for edge in (20, 30, 40):
            log += f"SOC irq {edge} 1 10 10\n"
            if edge == 20:
                log += "SOC retire 21 0010008c 3\n"
            log += (f"SOC trap {edge+2} 27\nSOC retire {edge+3} 0010001c 3\n"
                    f"SOC irq {edge+4} 0 14 30\nSOC mret {edge+5}\n"
                    f"SOC retire {edge+6} 00100090 3\n")
        log += "".join(f"SOC char {b:02x}\n" for b in b"TIMER_OK\n")
        log += "SOC io 59 1 00020004 00000000 f\nSOC exit 60 00000000 39 7\n"
        self.assertEqual(self.verdict("timer", log, firmware=fw), "PASS")
        for original, changed in (("00100088", "00100084"), ("0010001c", "00100018"),
                                  ("time 9 0", "time 9 1"), ("irq 20", "irq 22"),
                                  ("trap 32 27", "trap 32 0b"), ("mret 45", "mret 55"),
                                  ("irq 34 0 14 30", "irq 34 0 14 10")):
            with self.subTest(original=original):
                self.assertEqual(self.verdict("timer", log.replace(original, changed),
                                              firmware=fw), "FAIL")

    def test_masked_worker_requires_recent_progress_and_pending_irq(self):
        fw = {"first_word": "00040117",
              "symbols": {"task_entry": 0x100100, "wait_begin": 0x100104,
                          "worker_entry": 0x100108, "resumed": 0x10010c}}
        log = self.start + ("SOC retire 40 00100104 3\nSOC trap 50 0b\nSOC retire 60 00100108 3\n"
                            "SOC count 65 00000001\nSOC irq 100 1 64 64\nSOC masked 100 0\n"
                            "SOC count 490 00000020\nSOC count 499 00000021\nSOC limit 500\n")

        def blocked(events):
            return self.verdict("blocked", events, firmware=fw, cycle_limit=500)

        self.assertEqual(blocked(log), "PASS")
        for old, new in (("00100108", "0010010c"), ("masked 100 0", "masked 100 1"),
                         ("count 490", "count 101"), ("00000021", "00000020"),
                         ("trap 50 0b", "trap 50 27"), ("limit 500", "limit 499")):
            with self.subTest(old=old):
                self.assertEqual(blocked(log.replace(old, new)), "FAIL")

    def test_two_ticks_before_resume(self):
        fw = {"first_word": "00040117",
              "symbols": {"task_entry": 0x100100, "wait_begin": 0x100104, "resumed": 0x10010c}}
        log = self.start + ("SOC retire 40 00100104 3\nSOC trap 41 0b\nSOC trap 44 27\n"
                            "SOC trap 50 27\nSOC retire 55 0010010c 3\n")
        log += "".join(f"SOC char {b:02x}\n" for b in b"TASK_OK\n")
        log += "SOC io 59 1 00020004 00000000 f\nSOC exit 60 00000000 39 7\n"
        self.assertEqual(self.verdict("task", log, firmware=fw), "PASS")
        self.assertEqual(self.verdict("task", log.replace("trap 50", "trap 56"), firmware=fw),
                         "FAIL")

class IpcChecks(unittest.TestCase):
    @staticmethod
    def errors(case, events, switches, ticks=()):
        symbols = {name: i for i, name in enumerate(events)}
        retired = [(i * 10, symbols[name], 3) for i, name in enumerate(events)]
        traps = [["trap", str(c), "27" if c in ticks else "0b"] for c in sorted([*switches, *ticks])]
        result = {"errors": []}
        check_ipc(case, traps, symbols, retired, result)
        return result["errors"]

    def test_semaphore_switch(self):
        marks = "ipc_entry sem_wait ipc_peer sem_signal sem_awake".split()
        self.assertFalse(self.errors("semaphore", marks, [15, 35]))
        self.assertTrue(self.errors("semaphore", marks, [5, 35]))
        self.assertTrue(self.errors("semaphore", marks, [15]))

    def test_priority_inheritance_order(self):
        marks = ("ipc_entry ipc_peer mutex_held mutex_wait mutex_inherited "
                 "mutex_acquired mutex_restored mutex_complete").split()
        switches = [5, 25, 35, 45, 55, 65]
        self.assertFalse(self.errors("mutex", marks, switches))
        marks[4], marks[5] = marks[5], marks[4]
        self.assertTrue(self.errors("mutex", marks, switches))

    def test_queue_item_count_and_timeout(self):
        marks = ("ipc_entry queue_wait ipc_peer queue_written queue_written queue_written "
                 "queue_full queue_read queue_read queue_read timeout_start timeout_end").split()
        switches = [15, 65, 101]
        self.assertFalse(self.errors("queue", marks, switches, [103, 108]))
        self.assertTrue(self.errors("queue", marks, switches, [108]))
        self.assertTrue(self.errors("queue", marks, switches, [100, 108]))
        self.assertTrue(self.errors("queue", marks[:4] + marks[5:], switches, [103, 108]))


class UartChecks(unittest.TestCase):
    def test_wakeup_and_recovery(self):
        from ibex_check import check_uart
        log = [line.split() for line in """io 1 1 00020028 1 f
trap 3 0b
rx 4 50
external 5 1
trap 6 2b
io 9 0 00020020 0 f
external 10 0
io 12 1 00020020 4f f
tx 13 4f
io 14 1 00020020 4b f
tx 15 4b
io 16 1 00020020 0a f
tx 17 0a
io 18 1 00020028 0 f
rx 19 21
rx 20 23
overrun 21 1
io 22 0 00020020 0 f
io 23 1 00020024 4 f
overrun 24 0
io 26 1 00020028 1 f
trap 28 0b
rx 29 3f
external 30 1
trap 31 2b
io 34 0 00020020 0 f
external 35 0
io 37 1 00020020 41 f
tx 38 41
io 39 1 00020020 0a f
tx 40 0a""".splitlines()]
        names = ("uart_wait external_vector uart_handler uart_awake uart_recovered "
                 "uart_wait_again external_vector uart_handler uart_awake_again").split()
        symbols = {n: i for i, n in enumerate(names)}
        pcs = [(c, symbols[n], 3) for c, n in zip((2, 7, 8, 11, 25, 27, 32, 33, 36), names)]

        def errors(events):
            result = {"errors": []}
            check_uart(events, symbols, pcs, result)
            return result["errors"]

        self.assertFalse(errors(log))
        for i in range(len(log)):
            self.assertTrue(errors(log[:i] + log[i+1:]), log[i])


class VerificationChecks(unittest.TestCase):
    def test_expected_data_violation(self):
        from ibex_check import verification
        run = {"test": "drop", "host_timeout": False, "returncode": 0, "cycle_limit": 100,
               "firmware": {"first_word": "00040117"}}
        drop = """SOC fetch 00100080
SOC word 00040117
SOC retire 4 00100080 3
VERIFY inject 12 1 0
SOC fault 12 i=1/1 d=0/1 errors=00
VERIFY missing_d 12
"""
        duplicate = drop.replace("1 0\n", "0 1\n").replace("d=0/1", "d=1/0").replace("missing_d", "extra_d")
        for case, text, index in (("drop", drop, 2), ("duplicate", duplicate, 3)):
            record = run | {"test": case}
            result, _ = evaluate(record, text)
            self.assertEqual(result["verdict"], "PASS")
            points = [{"kind": "assertion", "instance": "soc_tb", "source": [1, n, 1],
                       "arm": arm, "count": (int(n == index) if arm == "failure" else 12)}
                      for n in range(4) for arm in ("failure", "attempt")]
            verification(case, result, text, {"code": {"points": points}})
            self.assertEqual(result["verdict"], "PASS")
            points[index * 2]["count"] = 0
            verification(case, result, text, {"code": {"points": points}})
            self.assertEqual(result["verdict"], "FAIL")
            for bad in (text.replace("fault 12", "fault 11"), text.replace("errors=00", "errors=01"),
                        text.replace("VERIFY inject", "other"), text + "SOC exit 14 0 1 1\n",
                        text.replace("VERIFY ", "bad ", 2), drop if case == "duplicate" else duplicate):
                self.assertEqual(evaluate(record, bad)[0]["verdict"], "FAIL")
            self.assertEqual(evaluate(record | {"host_timeout": True}, text)[0]["verdict"], "FAIL")

    def test_uvm_lock_rejects_download_and_cache_corruption(self):
        import uvm_source
        with TemporaryDirectory() as temp, patch.object(uvm_source, "UVM", Path(temp)), \
                patch.object(uvm_source, "urlopen") as fetch:
            fetch.return_value.__enter__.return_value.read.return_value = b"bad archive"
            with self.assertRaisesRegex(ValueError, "checksum"):
                uvm_source.prepare(True)
            archive = Path(temp) / "uvm.tar.gz"
            self.assertFalse(archive.exists())
            archive.write_bytes(b"bad cache")
            with self.assertRaisesRegex(ValueError, "checksum"):
                uvm_source.prepare(False)
