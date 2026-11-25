import unittest

import ast
from pathlib import Path
import re
import os
import subprocess
import tempfile

# Extract the actual embedded validator, so git-show execution on an older host
# needs no additional installed module and tests exercise the shipped function.
source = (Path(__file__).resolve().parents[2] / "docs/qa/2026-11-24/inspect_current_release.sh").read_text()
python_source = source.split("python3 - <<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
module = ast.parse(python_source)
function = next(node for node in module.body if isinstance(node, ast.FunctionDef) and node.name == "validate_identity")
namespace = {"re": re}
exec(compile(ast.Module(body=[function], type_ignores=[]), "release-validator", "exec"), namespace)
validate_identity = namespace["validate_identity"]


class ReleaseIdentityValidationTests(unittest.TestCase):
    def test_service_failure_cannot_be_masked_by_successful_probes(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            checkout = home / "Sterling"
            (checkout / "scripts").mkdir(parents=True)
            command_dir = home / "bin"
            command_dir.mkdir()
            commands = {
                "git": "exit 0",
                "df": "exit 0",
                # Model successful network probes independently of service access.
                "python3": "exit 0",
                "systemctl": 'if [ "$SERVICE_MODE" = denied ]; then exit 1; fi\ncase "$*" in *ActiveState*--value*) echo "$SERVICE_MODE";; *MainPID*--value*) echo 123;; esac',
            }
            for name, body in commands.items():
                file = command_dir / name
                file.write_text("#!/bin/sh\n" + body + "\n")
                file.chmod(0o700)
            safe = checkout / "scripts/sterlingctl"
            safe.write_text("#!/bin/sh\nexit 0\n")
            safe.chmod(0o700)
            for mode, expected_code in (("active", 0), ("inactive", 1), ("denied", 1)):
                env = {**os.environ, "HOME": str(home), "PATH": str(command_dir) + ":" + os.environ["PATH"],
                       "EXPECTED_BACKEND_SHA": "a" * 40, "EXPECTED_FRONTEND_SHA": "b" * 40,
                       "SERVICE_MODE": mode}
                with self.subTest(mode=mode):
                    result = subprocess.run(["bash", "-c", source], env=env, capture_output=True, text=True)
                    self.assertEqual(result.returncode, expected_code, result.stderr)

    def test_matching_backend_and_frontend(self):
        for field in ("backend_sha", "release_commit", "sha"):
            self.assertEqual(validate_identity({field: "a" * 40}, field, "a" * 40), "a" * 40)

    def test_valid_but_stale_sha_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "pinned release"):
            validate_identity({"sha": "b" * 40}, "sha", "a" * 40)

    def test_invalid_response_shapes_and_identities_are_rejected(self):
        for payload in (None, [], "a" * 40, {}, {"sha": None}, {"sha": "z" * 40}, {"sha": "a" * 39}, {"sha": 7}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                validate_identity(payload, "sha", "a" * 40)

    def test_unknown_expected_identity_is_not_accepted(self):
        for expected in (None, "main", "a" * 7, "A" * 40):
            with self.subTest(expected=expected), self.assertRaises(ValueError):
                validate_identity({"sha": "a" * 40}, "sha", expected)


if __name__ == "__main__":
    unittest.main()
