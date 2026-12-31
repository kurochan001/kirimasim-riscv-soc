# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Exercise the series checker with actual Git trailers in a disposable repo."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github/scripts"))
import check_ai_policy as policy


class PolicyChecks(unittest.TestCase):
    def test_trailer_format(self):
        valid = "Assisted-by: Codex:GPT-6"
        self.assertEqual(policy.trailer_problems(valid), [])
        for trailer in ("Assisted-by: Codex", valid + "\n" + valid,
                        "Co-Authored-By: Codex <bot@example.invalid>",
                        "Approved-by: ChatGPT <bot@example.invalid>"):
            with self.subTest(trailer=trailer):
                self.assertTrue(policy.trailer_problems(trailer))

    def test_commit_range(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "-c", "commit.gpgSign=false", "-c", "core.hooksPath=/dev/null", *args],
                    cwd=root, text=True,
                ).strip()

            def commit(trailer):
                git("commit", "--quiet", "--allow-empty", "-m", "Fixture", "-m", trailer)
                return git("rev-parse", "HEAD")

            git("init", "--quiet")
            base = commit("Assisted-by: invalid")
            first = commit("Assisted-by: invalid")
            head = commit("Assisted-by: Codex:GPT-6")
            self.assertEqual(policy.commit_problems(root, first, head), [])
            self.assertEqual(policy.commit_problems(root, "0" * 40, head), [])
            errors = policy.commit_problems(root, base, head)
            self.assertEqual(len(errors), 1)
            self.assertIn(first[:12], errors[0])
