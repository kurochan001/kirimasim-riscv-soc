# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Check repository invariants and worked examples without an RTL simulator."""

from hashlib import sha256
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PROJECT = "https://github.com/kurochan001/kirimasim-riscv-soc"
# Byte-for-byte copy of the series' Apache 2.0 license with the LLVM exception.
LICENSE_SHA256 = "e4abf9cd071e2e784ff04751fdf566ec4f1fe339bbef8bdcf6f56133f609a516"


def text(path):
    return path.read_text(encoding="utf-8")


def markdown_lines(path):
    """Read the inline links and ATX headings used here, skipping examples."""
    in_fence = False
    for number, line in enumerate(text(path).splitlines(), start=1):
        if line.startswith("```"):
            in_fence = not in_fence
        elif not in_fence:
            yield number, line
    if in_fence:
        raise ValueError(f"{path}: unclosed code fence")


def headings(path):
    for _, line in markdown_lines(path):
        match = re.match(r"^#{1,6}\s+(.+)$", line)
        if match:
            yield re.sub(r"[^\w -]", "", match[1].lower()).replace(" ", "-")


class RepositoryChecks(unittest.TestCase):
    def test_license(self):
        self.assertEqual(sha256((ROOT / "LICENSE").read_bytes()).hexdigest(), LICENSE_SHA256)

    def test_translation_pairs(self):
        for name in ("README", "AI_POLICY", "LICENSE", "docs/README", "docs/PLAN",
                     "docs/ARCHITECTURE", "docs/FAQ", "docs/GLOSSARY", "docs/CI",
                     "docs/OPEN_SOURCE_TOOLS"):
            en = ROOT / f"{name}.md"
            ja = ROOT / f"{name}.ja.md"
            with self.subTest(document=name):
                self.assertIn(f"]({ja.name})", text(en))
                self.assertIn(f"]({en.name})", text(ja))

    def test_local_links(self):
        for source in [*ROOT.glob("*.md"), *DOCS.rglob("*.md")]:
            for lineno, line in markdown_lines(source):
                for link in re.findall(r"\]\(([^()\s]+)\)", line):
                    url = urlsplit(link)
                    if url.scheme or url.netloc:
                        continue
                    with self.subTest(file=source.name, line=lineno, link=link):
                        target = (source.parent / unquote(url.path)).resolve() if url.path else source
                        self.assertTrue(target.is_relative_to(ROOT) and target.is_file(), target)
                        if url.fragment:
                            self.assertIn(unquote(url.fragment), list(headings(target)))

    def test_badges(self):
        for name in ("README.md", "README.ja.md"):
            readme = text(ROOT / name)
            for workflow in ("ci.yml", "ai-policy.yml"):
                with self.subTest(readme=name, workflow=workflow):
                    self.assertTrue((ROOT / ".github/workflows" / workflow).is_file())
                    url = f"{PROJECT}/actions/workflows/{workflow}"
                    self.assertIn(f"]({url}/badge.svg?branch=main)]({url}?query=branch%3Amain)", readme)
            self.assertIn("license-Apache--2.0%20WITH%20LLVM--exception-blue)](LICENSE)", readme)

    def test_milestones(self):
        expected = "M0 M1 M2 M3 M4 M5 M6 M7a M7b M8 M9 M10".split()
        for name in ("PLAN.md", "PLAN.ja.md"):
            with self.subTest(plan=name):
                stages = re.findall(r"^(?:### |\| )(M\d+[ab]?)\s", text(DOCS / name), re.M)
                self.assertEqual(stages, expected)

    def test_ibex_examples(self):
        """Recalculate both translations' word index, vector and byte lane."""
        for suffix in (".md", ".ja.md"):
            with self.subTest(language=suffix):
                plan = text(DOCS / ("PLAN" + suffix))
                guide = text(DOCS / ("ARCHITECTURE" + suffix))
                rows = re.findall(r"^\| (`0x[^|]+)\|", plan, re.M)
                pairs = [[int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]+", row)] for row in rows]
                (base, last), (console, exit_code), (cycles, count), (time, compare) = pairs
                self.assertEqual(last - base + 1, 256 * 1024)
                self.assertEqual(base % 256, 0)
                self.assertIn(f"0x{base+128:08x}", plan)
                self.assertIn(f"(0x{base+128:08x} - 0x{base:08x}) / 4 = {128 // 4}", guide)
                self.assertIn(f"0x{base+4*7:08x}", guide)
                regions = [(base, last + 1)]
                for addr, length in ((console, 4), (exit_code, 4), (cycles, 4),
                                     (count, 4), (time, 8), (compare, 8)):
                    self.assertEqual(addr % length, 0)
                    for lo, hi in regions:
                        self.assertTrue(addr + length <= lo or addr >= hi, hex(addr))
                    regions.append((addr, addr + length))
                word = bytearray.fromhex("11 22 33 44")
                self.assertIn(f"0x{int.from_bytes(word, 'little'):08x}", guide)
                word[1] = 0xaa
                self.assertIn(f"0x{int.from_bytes(word, 'little'):08x}", guide)
