"""Exercise the real native decision table without linking any mutation APIs."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == 'nt', 'Windows build')
class DriverPolicy(unittest.TestCase):
    def test_duplicate_safe_policy_including_phantoms_and_partial_install(self):
        build = ROOT/'installer'/'build.py'
        self.assertTrue(build.is_file(), 'missing build for native driver policy harness')
        cmd = [sys.executable, str(build), '--test-policy']
        result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, errors='replace')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('driver policy assertions passed', result.stdout)
