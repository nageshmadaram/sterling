"""Exercise deployment reporting and required-storage failure with real Bash/Git.
No actual systemd services or broker settings are touched.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "deploy.sh"


class DeployRequestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "Sterling"
        self.repo.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.trace = self.root / "trace"
        self.env = dict(os.environ, HOME=str(self.root), PATH=f"{self.bin}:{os.environ['PATH']}",
                        TRACE=str(self.trace), XDG_RUNTIME_DIR=str(self.root))
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "--allow-empty", "-qm", "fixture")
        self.sha = self.git("rev-parse", "HEAD").strip()
        self.git("update-ref", "refs/remotes/origin/main", self.sha)
        self.git("remote", "add", "origin", ".")
        self.fake("systemctl", """
printf 'systemctl %s\\n' "$*" >> "$TRACE"
case "$*" in
  *'show sterling-backend.service -p Requires --value'*) echo sterling-storage-card.service;;
  *'start sterling-storage-card.service'*) exit "\${STORAGE_RC:-0}";;
  *'restart sterling-backend.service'*) exit "\${RESTART_RC:-0}";;
  *'is-active --quiet sterling-backend.service'*) exit 1;;
  *'start sterling-routine-deploy.service'*) exit "\${REQUEST_RC:-0}";;
  *'show sterling-routine-deploy.service'*) echo "Result=\${RESULT:-success}";;
esac
""".replace("\\$", "$"))
        self.fake("journalctl", """
printf 'journalctl %s\\n' "$*" >> "$TRACE"
case "$*" in
  *'--since '*--until*) echo current-request-only;;
  *) echo OLD-FAILURE-4c105b1;;
esac
""")
        self.fake("curl", "printf '%s\\n' '" + json.dumps({"alive": True, "backend_sha": self.sha}) + "'")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env, text=True)

    def fake(self, name, body):
        file = self.bin / name
        file.write_text("#!/usr/bin/env bash\n" + body + "\n")
        file.chmod(0o700)

    def run_deploy(self, *args, **env):
        result = subprocess.run(["bash", str(SCRIPT), *args], cwd=self.repo,
                                env=dict(self.env, **env), text=True, capture_output=True, timeout=15)
        return result, result.stdout + result.stderr, self.trace.read_text() if self.trace.exists() else ""

    def test_success_never_prints_previous_failure(self):
        result, output, trace = self.run_deploy()
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("current-request-only", output)
        self.assertIn("PHASE=request_result", output)
        self.assertIn("DEPLOY_STATUS=complete", output)
        self.assertNotIn("OLD-FAILURE", output)
        self.assertIn("--since", trace)
        self.assertIn("--until", trace)
        self.assertNotIn(" -n ", trace)

    def test_current_failure_is_not_hidden(self):
        result, output, trace = self.run_deploy(REQUEST_RC="7", RESULT="failed")
        self.assertEqual(result.returncode, 7, output)
        self.assertIn("DEPLOY_STATUS=failed PHASE=request_result", output)
        self.assertIn("Result=failed", output)
        self.assertNotIn("OLD-FAILURE", output)

    def test_status_does_not_replay_failure_tail(self):
        result, output, trace = self.run_deploy("--status")
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("STATUS_ONLY", output)
        self.assertNotIn("journalctl", trace)

    def test_storage_failure_blocks_backend_restart(self):
        result, output, trace = self.run_deploy("--poll", STORAGE_RC="2")
        self.assertEqual(result.returncode, 2, output)
        self.assertIn("STORAGE_DEPENDENCY_FAILED", output)
        self.assertIn("PHASE=backend_storage", output)
        self.assertNotIn("restart sterling-backend.service", trace)

    def test_actual_restart_failure_exposes_current_dependency_status(self):
        result, output, trace = self.run_deploy("--poll", RESTART_RC="5")
        self.assertEqual(result.returncode, 5, output)
        self.assertIn("SERVICE_ACTION_FAILED", output)
        self.assertIn("PHASE=backend_restart", output)
        self.assertLess(trace.index("start sterling-storage-card.service"),
                        trace.index("restart sterling-backend.service"))
        self.assertIn("-p Requires -p Requisite -p BindsTo -p After", trace)
        self.assertNotIn("OLD-FAILURE", output)


if __name__ == "__main__":
    unittest.main()
