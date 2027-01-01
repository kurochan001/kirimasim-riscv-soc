# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Dependency checks, records and bounded execution shared by RTL tests."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def load(path):
    return json.loads(path.read_text())


def relative(path, work):
    return os.path.relpath(path, work)


def pinned_files(manifest, key, folder, download=False, local=None):
    """Only pinned files enter the build, even from a local cache."""
    if download:
        folder.mkdir(parents=True, exist_ok=True)

    def resolve(item):
        target = folder / item["path"]
        if download and not target.exists():
            if local:
                content = (local / item["path"]).read_bytes()
            else:
                url = "https://raw.githubusercontent.com/{repository}/{revision}/".format(**manifest)
                path = Path(manifest.get("prefix", "")) / item["path"]
                with urlopen(url + path.as_posix(), timeout=45) as reply:
                    content = reply.read()
            if sha256(content).hexdigest() != item["sha256"]:
                raise ValueError(f"source checksum mismatch: {target.name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        if digest(target) != item["sha256"]:
            raise ValueError(f"cached source modified: {target}")
        return target

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(resolve, manifest[key]))


def version(exe):
    return subprocess.check_output([exe, "--version"], text=True, stderr=subprocess.STDOUT).splitlines()[0]


def hashes(paths):
    return {str(p.relative_to(ROOT)): digest(p) for p in paths}


def run_sim(cmd, work, wall_limit, markers=None):
    def capture(stream, log):
        for line in stream:
            now = time.monotonic_ns()
            for tag in markers:
                if line.startswith(b"CVA6 " + tag.encode()):
                    markers[tag] = now - start_ns
            log.write(line)

    # wait4 reports this child alone. A wedged frontend must not pass a cycle-limit test.
    start_ns = time.monotonic_ns()
    start = time.monotonic()
    expired = False
    with (work / "events.log").open("wb") as log, (work / "stderr.log").open("wb") as err:
        output = log if markers is None else subprocess.PIPE
        with subprocess.Popen(cmd, cwd=work, stdout=output, stderr=err, start_new_session=True) as proc, \
                ThreadPoolExecutor(max_workers=1) as reader:
            if markers is not None:
                drained = reader.submit(capture, proc.stdout, log)
            while True:
                pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if pid:
                    break
                if time.monotonic() - start >= wall_limit:
                    expired = True
                    os.killpg(proc.pid, 9)
                    _, status, usage = os.wait4(proc.pid, 0)
                    break
                time.sleep(0.01)
            proc.returncode = os.waitstatus_to_exitcode(status)
            if markers is not None:
                drained.result()
    return {"returncode": proc.returncode, "host_timeout": expired,
            "wall_seconds": round(time.monotonic() - start, 4),
            "max_rss_bytes": usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024)}
