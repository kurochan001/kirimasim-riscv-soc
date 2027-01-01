# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Evaluate Ibex observations without invoking a simulator or compiler."""

CASES = {"bus": "PASS", "hello": "PASS", "nonzero": "FAIL", "spin": "TIMEOUT",
         "timer_bus": "PASS", "timer": "PASS", "task": "PASS",
         "preempt": "PASS", "blocked": "TIMEOUT", "uart": "PASS", "uart_bus": "PASS"}
VERIFY = ("verify", "drop", "duplicate")
CASES.update(verify="PASS", drop="FAIL", duplicate="FAIL")
IPC = {
    "queue": ["ipc_entry", "queue_wait", "ipc_peer", *["queue_written"] * 3, "queue_full",
              *["queue_read"] * 3, "timeout_start", "timeout_end"],
    "semaphore": ["ipc_entry", "sem_wait", "ipc_peer", "sem_signal", "sem_awake"],
    "mutex": ["ipc_entry", "ipc_peer", "mutex_held", "mutex_wait", "mutex_inherited",
              "mutex_acquired", "mutex_restored", "mutex_complete"],
}
CASES.update(dict.fromkeys(IPC, "PASS"))
TASKS = {"task", "preempt", "blocked", "uart", *IPC, *VERIFY}


def check_uart(log, symbols, retired, result):
    """Correlate pin traffic with MMIO, interrupt delivery and receiver task PCs."""
    errors = result["errors"]
    rx = [(int(r[1]), int(r[2], 16)) for r in log if r[0] == "rx"]
    tx = [(int(r[1]), int(r[2], 16)) for r in log if r[0] == "tx"]
    irq = [(int(r[1]), int(r[2])) for r in log if r[0] == "external"]
    over = [(int(r[1]), int(r[2])) for r in log if r[0] == "overrun"]
    io = [(int(r[1]), int(r[2]), int(r[3], 16), int(r[4], 16))
          for r in log if r[0] == "io" and int(r[5], 16) == 15]
    writes = [(c, v) for c, wr, a, v in io if wr and a == 0x20020]
    reads = [c for c, wr, a, _ in io if not wr and a == 0x20020]
    enable = [(c, v) for c, wr, a, v in io if wr and a == 0x20028]
    clear = [c for c, wr, a, v in io if wr and a == 0x20024 and v == 4]
    traps = [(int(r[1]), int(r[2], 16)) for r in log if r[0] == "trap"]
    ext = [c for c, cause in traps if cause == 43]
    sequence = ["uart_wait", "external_vector", "uart_handler", "uart_awake", "uart_recovered",
                "uart_wait_again", "external_vector", "uart_handler", "uart_awake_again"]
    names = {symbols[name]: name for name in sequence}
    trace = [(c, names[pc]) for c, pc, _ in retired if pc in names]
    result.update(uart_rx=rx, uart_tx=tx, uart_irq=irq, uart_overrun=over,
                  external_traps=ext, uart_events=trace)
    if (bytes(v for _, v in rx) != b"P!#?" or bytes(v for _, v in tx) != b"OK\nA\n" or
            [v for _, v in writes] != [v for _, v in tx] or
            any(not a < b for (a, _), (b, _) in zip(writes, tx))):
        errors.append("missing serial command, mismatched TX or unexpected data")
        return
    if ([name for _, name in trace] != sequence or len(ext) != 2 or
            [v for _, v in irq] != [1, 0, 1, 0] or [v for _, v in over] != [1, 0] or
            [v for _, v in enable] != [1, 0, 1] or len(clear) != 1 or len(reads) != 3 or
            any(cause not in (11, 39, 43) for _, cause in traps)):
        errors.append("unexpected task, interrupt or overrun sequence")
        return
    for i, offset in enumerate((0, 5)):
        start, vector, handler, awake = [c for c, _ in trace[offset:offset + 4]]
        command = rx[3 * i][0]
        if not (enable[2*i][0] < start < command < irq[2*i][0] <= ext[i] < vector < handler
                < reads[2*i] < irq[2*i+1][0] < awake < writes[3*i][0] and
                any(start < c < command and cause == 11 for c, cause in traps)):
            errors.append("receiver did not block and wake on the external interrupt")
    if not (tx[2][0] < enable[1][0] <= rx[1][0] < rx[2][0] < over[0][0] <
            reads[1] < clear[0] < over[1][0] < trace[4][0] < enable[2][0]):
        errors.append("overrun or recovery out of order")


def check_ipc(case, log, symbols, retired, result):
    errors = result["errors"]
    names = {symbols[name]: name for name in IPC[case]}
    trace = [(cycle, names[pc]) for cycle, pc, _ in retired if pc in names]
    traps = [(int(r[1]), int(r[2], 16)) for r in log if r[0] == "trap"]
    result.update(ipc_events=trace, timer_traps=[c for c, cause in traps if cause == 39])
    if [name for _, name in trace] != IPC[case]:
        errors.append("missing or reordered IPC events")
        return
    if any(cause not in (11, 39) for _, cause in traps):
        errors.append("unexpected trap during IPC")
    cycles = {name: cycle for cycle, name in reversed(trace)}
    start = {"queue": "queue_wait", "semaphore": "sem_wait", "mutex": "ipc_entry"}
    switches = [(start[case], "ipc_peer")]
    if case == "queue":
        switches.append(("queue_full", "queue_read"))
        timeout = [cause for c, cause in traps if cycles["timeout_start"] < c < cycles["timeout_end"]]
        if 11 not in timeout or timeout[timeout.index(11) + 1:].count(39) < 2:
            errors.append("queue timeout without blocking for two ticks")
    elif case == "semaphore":
        switches.append(("sem_signal", "sem_awake"))
    else:
        switches.extend([("mutex_held", "mutex_wait"), ("mutex_wait", "mutex_inherited"),
                         ("mutex_inherited", "mutex_acquired"), ("mutex_acquired", "mutex_restored"),
                         ("mutex_restored", "mutex_complete")])
    for begin, end in switches:
        if not any(cycles[begin] < c < cycles[end] and cause == 11 for c, cause in traps):
            errors.append(f"no context switch between {begin} and {end}")


def check_tasks(case, log, symbols, retired, result):
    errors = result["errors"]

    def marks(name):
        return [cycle for cycle, pc, _ in retired if pc == symbols[name]]

    entry, waits, resumes = marks("task_entry"), marks("wait_begin"), marks("resumed")
    interrupts = [(int(r[1]), int(r[2], 16)) for r in log if r[0] == "trap"]
    ticks = [c for c, cause in interrupts if cause == 39]
    writes = [(int(r[1]), int(r[2], 16)) for r in log if r[0] == "count"]
    count = [(c, n) for c, n in writes if n]  # Ignore the startup BSS clear.
    masked = [r for r in log if r[0] == "masked"]
    due = [int(r[1]) for r in log if r[0] == "irq" and r[2] == "1"]
    repetitions = 3 if case == "preempt" else 1
    result.update(wait_cycles=waits, resume_cycles=resumes, timer_traps=ticks,
                  worker_last_count=count[-1][1] if count else 0)
    if len(entry) != 1 or len(waits) != repetitions or entry[0] >= waits[0]:
        errors.append("missing task entry or wait")
        return
    if case != "task":
        worker = marks("worker_entry")
        if len(worker) != 1 or not count or not waits[0] < worker[0] < count[0][0]:
            errors.append("worker did not start after A blocked")
            return
    if case == "blocked":
        end = result["cycles"]
        recent = [(c, v) for c, v in count if end - 128 <= c <= end]
        progress = len(recent) >= 2 and recent[0][0] < recent[-1][0] and recent[0][1] < recent[-1][1]
        pending = len(due) == 1 and waits[0] < due[0] < end and masked == [["masked", str(due[0]), "0"]]
        blocked = (len(interrupts) == 1 and interrupts[0][1] == 11 and
                   waits[0] < interrupts[0][0] < worker[0] and not resumes)
        result.update(task_a_blocked=blocked, timer_due=pending, task_b_progress=progress,
                      task_a_resumed=bool(resumes))
        if not (pending and blocked and progress):
            errors.append("missing blocked timer, waiting A or continuing B progress")
        return
    if masked or len(resumes) != repetitions or any(cause not in (11, 39) for _, cause in interrupts):
        errors.append("unexpected interrupt or missing task resume")
        return
    for i, (begin, end) in enumerate(zip(waits, resumes)):
        if i and begin <= resumes[i-1]:
            errors.append("overlapping task waits")
        causes = [cause for c, cause in interrupts if begin < c < end]
        if causes != [11, 39, 39]:
            errors.append("expected delay ecall followed by two timer interrupts")
        if case == "preempt":
            window = [v for c, v in count if begin < c < end]
            if len(window) < 2 or window[0] >= window[-1]:
                errors.append("B did not progress during A's delay")


def check_timer(log, symbols, retired, result):
    """Check the order of observed traps, vector entries, IRQ edges and returns."""
    errors = result["errors"]
    traps = [(int(row[1]), int(row[2], 16)) for row in log if row[0] == "trap"]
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
    if case in VERIFY:
        if case == "verify":
            return evaluate({**run, "test": "uart"}, text)
        return check_injection(run, text)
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
    if case in ("bus", "timer_bus", "uart_bus"):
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
            elif case in TASKS and tag in ("time", "irq", "trap", "mret", "masked", "count"):
                continue
            elif case == "uart" and tag in ("rx", "tx", "external", "overrun"):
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
        if case in ("hello", "nonzero", "spin"):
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
            if case == "uart":
                check_uart(log, symbols, retired, result)
            elif case in IPC:
                check_ipc(case, log, symbols, retired, result)
            elif case in TASKS:
                check_tasks(case, log, symbols, retired, result)
            if tag == "exit":
                code, i_count, d_count = tail
                code = int(code, 16)
                result.update(exit_code=code, instruction_requests=int(i_count), data_requests=int(d_count))
                if min(int(i_count), int(d_count)) < 1 or exits != [(cycles - 1, code, "1", 15)]:
                    errors.append("missing exit store or response")
                if expected == "TIMEOUT" or code != (7 if case == "nonzero" else 0):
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
                result["cycle_limit_reached"] = cycles == run["cycle_limit"]
                if case == "spin":
                    if (len(retired) < 2 or any(pc != symbols["spin"] or cycle < cycles - 16
                                               for cycle, pc, _ in retired[-2:])):
                        errors.append("no recent progress in the spin loop")
        messages = {"hello": b"HELLO\n", "timer": b"TIMER_OK\n", "task": b"TASK_OK\n",
                    "preempt": b"PREEMPT_OK\n", "uart": b".UART_OK\n"}
        if case in IPC:
            messages[case] = (case.upper() + "_OK\n").encode()
        if console != messages.get(case, b""):
            errors.append("console mismatch")
    except (IndexError, ValueError, KeyError) as exc:
        errors.append(f"malformed trace: {exc}")
    if not errors and result["observed"] == expected:
        result["verdict"] = "PASS"
    return result, console


def check_injection(run, text):
    """An intentional bus violation passes only if two independent detectors agree."""
    errors = []
    result = {"expected": "FAIL", "observed": "FAIL", "verdict": "FAIL",
              "cycles": None, "last_event": "start", "errors": errors}
    drop = run["test"] == "drop"
    proof = [s.split()[1:] for s in text.splitlines() if s.startswith("VERIFY ")]
    events = [s.split()[1:] for s in text.splitlines() if s.startswith("SOC ")]
    if run["host_timeout"] or run["returncode"] != 0:
        errors.append("simulator failed during injection")
    try:
        cycle = proof[0][1]
        result.update(cycles=int(cycle), last_event=" ".join(proof[-1]))
        expected = [["inject", cycle, "1", "0"], ["missing_d", cycle]] if drop else [
            ["inject", cycle, "0", "1"], ["extra_d", cycle]]
        if proof != expected or not 0 < int(cycle) <= run["cycle_limit"]:
            errors.append("wrong fault injection or SVA detector")
        faults = [e for e in events if e[0] == "fault"]
        data = "d=0/1" if drop else "d=1/0"
        if (len(faults) != 1 or events[-1] != faults[0] or faults[0][1] != cycle or
                faults[0][2] not in ("i=1/1", "i=0/0") or faults[0][3:] != [data, "errors=00"]):
            errors.append("bus monitor did not identify the intended fault")
        if (events[:2] != [["fetch", "00100080"], ["word", run["firmware"]["first_word"]]] or
                events[2][0] != "retire" or events[2][2:] != ["00100080", "3"] or
                any(e[0] != "retire" or e[3] != "3" for e in events[2:-1])):
            errors.append("unexpected execution before fault injection")
    except (IndexError, ValueError, KeyError) as exc:
        errors.append(f"missing injection evidence: {exc}")
    if not errors:
        result["verdict"] = "PASS"
    return result, bytearray()


def verification(case, result, text, coverage):
    errors = result["errors"]
    if any(s.startswith(("UVM_ERROR ", "UVM_FATAL ")) for s in text.splitlines()):
        errors.append("UVM reported an error")
    try:
        # The four assertion sites are declared in instruction/data, valid/idle order.
        sites = {}
        for point in coverage["code"]["points"]:
            if point["kind"] == "assertion" and point["instance"] == "soc_tb":
                key = tuple(point["source"])
                sites.setdefault(key, {})[point["arm"]] = point["count"]
        labels = ("i_response", "i_idle", "d_response", "d_idle")
        counters = dict(zip(labels, [sites[k] for k in sorted(sites)], strict=True))
        failures = {k: v["failure"] for k, v in counters.items()}
        expected = dict.fromkeys(labels, 0)
        if case != "verify":
            expected["d_response" if case == "drop" else "d_idle"] = 1
        if failures != expected or any(v["attempt"] <= 0 for v in counters.values()):
            errors.append("unexpected assertion coverage")
        result.update(assertion_failures=failures)
        if case == "verify":
            reports = [s.split()[1:] for s in text.splitlines() if s.startswith("VERIFY ")]
            samples = [r[2:] for r in reports if r[0] == "sample"]
            if (len(reports) != 4 or samples != [["1", "2", "0"], ["1", "1", "1"], ["0", "2", "0"]] or
                    reports[-1] != ["score", str(result["data_requests"]), "5", "3", "1", "0", "0", "0"]):
                errors.append("unexpected UVM scoreboard or task observations")
            if (counters["i_response"]["success"] != result["instruction_requests"] or
                    counters["d_response"]["success"] != result["data_requests"]):
                errors.append("missing SVA successes")
            bins = {f"{p['label']}.{p['name']}": p["hits"] for p in coverage["points"]}
            result.update(coverage_bins=bins, scoreboard=reports[-1])
            if bins != {"mask_cp.masked": 1, "mask_cp.enabled": 2, "priority_cp.high": 2,
                        "priority_cp.low": 1, "waiting_cp.awake": 2, "waiting_cp.waiting": 1}:
                errors.append("unexpected functional coverage")
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        errors.append(f"missing verification data: {exc}")
    if errors:
        result["verdict"] = "FAIL"
