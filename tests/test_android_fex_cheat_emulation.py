"""Compile and run the FEX cheat callback's scalar-instruction tests."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class FexCheatEmulationTests(unittest.TestCase):
    def test_scalar_hooks(self):
        compiler = shutil.which("c++") or shutil.which("g++")
        if not compiler:
            self.skipTest("C++ compiler unavailable")
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / "fex-cheat-test"
            compiled = subprocess.run(
                [compiler, "-std=c++20", "-Wall", "-Wextra", "-Werror",
                 str(ROOT / "tests/test_fex_cheat_emulation.cpp"), "-o", str(executable)],
                text=True, capture_output=True,
            )
            if compiled.returncode:
                self.fail(compiled.stdout + "\\n" + compiled.stderr)
            result = subprocess.run([str(executable)], check=True, text=True, capture_output=True)
            self.assertIn("PASS: FEX cheat callback", result.stdout)
