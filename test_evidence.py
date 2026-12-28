"""Run the evidence-check editor tests with Node's built-in runner."""

import shutil
import subprocess
import unittest
from pathlib import Path


class EvidenceTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "前端证据核对测试需要 Node.js")
    def test_editor(self):
        result = subprocess.run(
            ["node", "--test", "test_evidence.js"],
            cwd=Path(__file__).resolve().parent,
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
