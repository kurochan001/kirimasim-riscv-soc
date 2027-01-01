# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Pinned Accellera UVM 2020.3.1 (Apache-2.0) input for Ibex M6."""

from hashlib import sha256
import io
from pathlib import Path
import tarfile
from urllib.request import urlopen

from sim_common import ROOT

REVISION = "78c06547a2a0a29b3dc9dcafae62b75b2ff61544"
URL = f"https://codeload.github.com/accellera-official/uvm-core/tar.gz/{REVISION}"
SHA256 = "48e2f4ae3e9341c354b11e9c4a20ce24cc5ef7e6f87e05a8061386b611324422"
UVM = ROOT / "build/uvm"
SRC = UVM / REVISION / "src"


def prepare(download):
    archive = UVM / "uvm.tar.gz"
    if download and not archive.exists():
        UVM.mkdir(parents=True, exist_ok=True)
        with urlopen(URL, timeout=60) as response:
            data = response.read()
        if sha256(data).hexdigest() != SHA256:
            raise ValueError("UVM archive checksum")
        archive.write_bytes(data)
    data = archive.read_bytes()
    if sha256(data).hexdigest() != SHA256:
        raise ValueError("UVM archive checksum")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar:
            if not member.isfile():
                continue
            name = member.name.removeprefix(f"uvm-core-{REVISION}/")
            path = Path(name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError("invalid UVM archive path")
            if name != "LICENSE.txt" and not (name.startswith("src/") and path.suffix in (".sv", ".svh")):
                continue
            target = UVM / REVISION / path
            content = tar.extractfile(member).read()
            if download and not target.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            if target.read_bytes() != content:
                raise ValueError(f"modified UVM input: {name}")
