"""Regression tests: CI secret scanning may report paths but never matched values."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCANNER = Path(__file__).resolve().parents[1] / "snapback_secret_scan.sh"


def _scan(entries: dict[str, str]):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True, capture_output=True)
        shutil.copy2(SCANNER, root / "snapback_secret_scan.sh")
        for name, body in entries.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True, capture_output=True)
        return subprocess.run(
            ["bash", "snapback_secret_scan.sh"], cwd=root,
            capture_output=True, text=True,
        )


class SecretScanRedactionTests(unittest.TestCase):
    def test_no_credential_matches(self):
        result = _scan({"clean.py": "value = 42\n"})
        self.assertEqual(0, result.returncode, result.stderr)

    def test_secret_pattern_not_echoed(self):
        example = "SYNTHETICONLYTESTSTRING123456789"
        # Construct the assignment to avoid flagging the test file itself.
        fixture = "KITE_API_SECRET" + "=" + example + "\n"
        result = _scan({"sensitive.env": fixture})
        self.assertNotEqual(0, result.returncode)
        self.assertIn("SECRET PATTERN", result.stderr)
        self.assertNotIn(example, result.stdout + result.stderr)

    def test_access_token_not_echoed(self):
        example = "SyntheticAccessTokenValue987654321"
        fixture = "access_token" + ': "' + example + '"\n'
        result = _scan({"secret.py": fixture})
        self.assertNotEqual(0, result.returncode)
        self.assertNotIn(example, result.stdout + result.stderr)

    def test_tracked_env_runtime_fails_without_echo(self):
        example = "SYNTHETICONLYTESTTOKEN9876"
        result = _scan({".env.runtime": "UNKNOWN_FIELD=" + example + "\n"})
        self.assertNotEqual(0, result.returncode)
        self.assertIn("tracked runtime environment", result.stderr)
        self.assertNotIn(example, result.stdout + result.stderr)

    def test_newline_in_tracked_filename_is_handled(self):
        example = "SYNTHETICONLYTESTSTRING456789123"
        fixture = "KITE_API_SECRET" + "=" + example + "\n"
        result = _scan({"secret\nname.env": fixture})
        self.assertNotEqual(0, result.returncode)
        self.assertIn("SECRET PATTERN", result.stderr)
        self.assertNotIn(example, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
