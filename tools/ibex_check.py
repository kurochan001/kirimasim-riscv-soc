# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Evaluate Ibex observations without invoking a simulator or compiler."""

CASES = {"bus": "PASS", "hello": "PASS", "nonzero": "FAIL", "spin": "TIMEOUT",
         "timer_bus": "PASS", "timer": "PASS"}


def check_timer(log, symbols, retired, result):
    """Check the order of observed traps, vector entries, IRQ edges and returns."""
    errors = result["errors"]
    traps = [(int(c), int(cause, 16)) for tag, c, cause in
             (row for row in log if row[0] == "trap")]
    returns = [int(row[1]) for row in log if row[0] == "mret"]
    edges = [(int(row[1]), int(row[2]), int(row[3], 16), int(row[4], 16))
             for row in log if row[0] == "irq"]
    reads = [int(row[2], 16) for row in log if row[0] == "time"]
    unmask = [cycle for cycle, pc, _ in retired if pc == symbols["unmask"]]
    result.update(traps=traps, mret_cycles=returns, irq_edges=edges, unmask_cycles=unmask)
    if len(reads) < 6 or [reads[i] for i in (0, 2, 3, 5)] != [0, 1, 1, 1]:
        errors.append("missing rollover or atomic retry")
    if [cause for _, cause in traps] != [11, 39, 39, 39] or len(returns) != 4:
        errors.append("expected one ecall, three timer traps and four returns")
        return
    if [level for _, level, _, _ in edges] != [1, 0] * 3 or len(unmask) != 1:
        errors.append("missing or spurious timer edges or unmask")
        return
    if not returns[0] < edges[0][0] < unmask[0] < traps[1][0]:
        errors.append("interrupt not held pending while masked")
    for i, ((trap, _), ret) in enumerate(zip(traps, returns)):
        before_return = [pc for cycle, pc, _ in retired if trap < cycle < ret]
        next_trap = traps[i+1][0] if i < 3 else result["cycles"]
        resumed = [pc for cycle, pc, _ in retired if ret < cycle < next_trap]
        if not before_return or before_return[0] != (0x10001c if i else 0x100000):
            errors.append("incorrect trap vector")
        if not resumed or (i == 0 and resumed[0] != symbols["after_ecall"]):
            errors.append("missing or incorrect return")
        if i:
            rise, fall = edges[2*i-2:2*i]
            if not (returns[i-1] < rise[0] <= trap < fall[0] < ret and
                    rise[2] >= rise[3] and fall[2] < fall[3]):
                errors.append("timer comparison or interrupt service order")


def evaluate(run, text):
    case = run["test"]
    expected = CASES[case]
    result = {"expected": expected, "observed": "FAIL", "verdict": "FAIL",
              "last_event": "start", "cycles": None, "errors": []}
    errors = result["errors"]
    log = [s.split()[1:] for s in text.splitlines() if s.startswith("SOC ")]
    console = bytearray()
    if log:
        result["last_event"] = " ".join(log[-1])
    if run["host_timeout"]:
        result["observed"] = "TIMEOUT"
        errors.append("host timeout")
    elif run["returncode"] != 0:
        errors.append("simulator failed")
    if case in ("bus", "timer_bus"):
        if log != [[case, "PASS"]]:
            errors.append("missing bus test completion")
        if not errors:
            result.update(verdict="PASS", observed="PASS")
        return result, console

    fw = run["firmware"]
    symbols = fw["symbols"]
    retired = []
    exits = []
    terminal = []
    try:
        for tag, *args in log:
            if tag == "retire":
                cycle, pc, mode = args
                retired.append((int(cycle), int(pc, 16), int(mode)))
            elif tag == "char":
                console.append(int(args[0], 16))
            elif tag == "io":
                cycle, we, addr, data, be = args
                if int(addr, 16) == 0x20004:
                    exits.append((int(cycle), int(data, 16), we, int(be, 16)))
            elif tag in ("exit", "limit"):
                terminal.append([tag, *args])
            elif case == "timer" and tag in ("time", "irq", "trap", "mret"):
                continue
            elif tag not in ("fetch", "word"):
                errors.append(f"unexpected event: {tag}")
        if [item for item in log if item[0] in ("fetch", "word")] != [
                ["fetch", "00100080"], ["word", fw["first_word"]]]:
            errors.append("first fetch or returned word")
        if not retired or retired[0][1] != 0x100080 or any(mode != 3 for _, _, mode in retired):
            errors.append("reset retirement or privilege mode")
        if any(b[0] <= a[0] for a, b in zip(retired, retired[1:])):
            errors.append("invalid retirement order")
        if case != "timer":
            result["ram_ok"] = any(pc == symbols["ram_ok"] for _, pc, _ in retired)
            if not result["ram_ok"]:
                errors.append("RAM self-test did not complete")
        if retired:
            result["last_retired_pc"] = hex(retired[-1][1])
        if len(terminal) != 1 or terminal[0] != log[-1]:
            errors.append("expected one terminal event")
        else:
            tag, cycle, *tail = terminal[0]
            cycles = result["cycles"] = int(cycle)
            if not 0 < cycles <= run["cycle_limit"] or (retired and retired[-1][0] > cycles):
                errors.append("invalid terminal cycle")
            if tag == "exit":
                code, i_count, d_count = tail
                code = int(code, 16)
                result.update(exit_code=code, instruction_requests=int(i_count), data_requests=int(d_count))
                if min(int(i_count), int(d_count)) < 1 or exits != [(cycles - 1, code, "1", 15)]:
                    errors.append("missing exit store or response")
                if code != {"hello": 0, "nonzero": 7, "timer": 0}.get(case):
                    errors.append("unexpected exit code")
                if case == "timer":
                    check_timer(log, symbols, retired, result)
                if not errors:
                    result["observed"] = "PASS" if code == 0 else "FAIL"
            else:
                if not run["returncode"]:
                    result["observed"] = "TIMEOUT"
                if tail or exits or cycles != run["cycle_limit"]:
                    errors.append("wrong cycle limit or exit in progress")
                spin = symbols.get("spin")
                if (len(retired) < 2 or any(pc != spin or cycle < cycles - 16 or cycle > cycles
                                           for cycle, pc, _ in retired[-2:])):
                    errors.append("no recent progress in the spin loop")
        if console != {"hello": b"HELLO\n", "timer": b"TIMER_OK\n"}.get(case, b""):
            errors.append("console mismatch")
    except (IndexError, ValueError, KeyError) as exc:
        errors.append(f"malformed trace: {exc}")
    if not errors and result["observed"] == expected:
        result["verdict"] = "PASS"
    return result, console
