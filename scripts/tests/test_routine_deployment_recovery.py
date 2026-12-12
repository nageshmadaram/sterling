"""Offline contract tests for the actual operator CLI's freeze heredoc.

Stubs are intentionally disconnected from the live host. These tests exercise
mode dispatch and fail-closed conditions, not real broker or backup integrity.
"""
import io
import json
from pathlib import Path
import re
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock
import urllib.request

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]


def freeze_source():
    section = (SCRIPTS / "sterlingctl").read_text().split("  freeze)\n", 1)[1]
    return section.split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]


@pytest.fixture
def env(monkeypatch):
    def module(name, **attrs):
        m = ModuleType(name)
        m.__path__ = []
        for k, v in attrs.items():
            setattr(m, k, v)
        monkeypatch.setitem(sys.modules, name, m)
        return m

    manifest = {"build": {"runtime_sha": "a"*40}}
    writes = Mock(return_value="/test/release.json")
    full_cert = Mock(return_value=object())
    exposure = SimpleNamespace(total=0, external=SimpleNamespace(
        readable=True, accounts=("test",), automation=(), owned_automation=()))
    control = {"operator_state": "HALTED", "initialized": 1}
    safe = SimpleNamespace(active=True)
    health = {"alive": True, "backend_sha": "a"*40}
    db = SimpleNamespace(begin_maintenance_inspection=Mock(),
                         get_execution_control=lambda **kw: control)
    accounts = SimpleNamespace(bootstrap=Mock())
    module("app")
    module("app.core")
    module("app.services", db=db)
    module("app.services.exchanges")
    module("app.services.exchanges.kite", accounts=accounts)
    module("app.core.release_manifest",
           build_release_manifest=Mock(return_value=manifest),
           release_tag_points_at=lambda *a: True,
           render_manifest=lambda m: "manifest",
           runtime_sha=lambda: "a"*40, working_tree_clean=lambda: True,
           write_manifest=writes)
    module("app.services.release_certification", certification_report=full_cert,
           pre_freeze_blockers=lambda report: ())
    module("app.services.exposure_snapshot", exposure_snapshot=Mock(return_value=exposure))
    module("app.services.live_runtime", _safe_mode_service=lambda: SimpleNamespace(read=lambda: safe))
    module("app.core.waivers", WAIVER_NOTE="test")
    monkeypatch.setattr(urllib.request, "urlopen",
                        lambda *a, **kw: io.StringIO(json.dumps(health)))
    monkeypatch.setenv("STERLING_RELEASE_TAG", "test-tag")
    monkeypatch.setenv("STERLING_FREEZE_MODE", "--maintenance")

    def run():
        exec(compile(freeze_source(), "sterlingctl-freeze", "exec"),
             {"progress": SimpleNamespace(phase=lambda *a: None)})

    return SimpleNamespace(run=run, writes=writes, full_cert=full_cert,
                           exposure=exposure, control=control, safe=safe,
                           health=health, db=db)


def test_routine_freeze_does_not_invoke_full_certification(env):
    env.run()
    env.full_cert.assert_not_called()
    env.writes.assert_called_once()
    env.db.begin_maintenance_inspection.assert_called_once()


@pytest.mark.parametrize("fault", ["unknown", "positions", "automation",
                                   "owned_automation", "no_accounts", "halt",
                                   "safe_mode", "running_sha"])
def test_routine_freeze_refuses_unsafe_state(env, fault):
    if fault == "unknown":
        env.exposure.total = None
    elif fault == "positions":
        env.exposure.total = 1
    elif fault == "automation":
        env.exposure.external.automation = ("test",)
    elif fault == "owned_automation":
        env.exposure.external.owned_automation = ("test",)
    elif fault == "no_accounts":
        env.exposure.external.accounts = ()
    elif fault == "halt":
        env.control["operator_state"] = "RUNNING"
    elif fault == "safe_mode":
        env.safe.active = False
    else:
        env.health["backend_sha"] = "b"*40
    with pytest.raises(SystemExit, match="BLOCKED"):
        env.run()
    env.full_cert.assert_not_called()
    env.writes.assert_not_called()


def test_full_certification_remains_explicit(env, monkeypatch):
    monkeypatch.setenv("STERLING_FREEZE_MODE", "--full-certification")
    env.run()
    env.full_cert.assert_called_once()
    env.writes.assert_called_once()


def test_reviewed_apex_runner_has_no_automatic_recovery_commands():
    runner = (SCRIPTS / "deploy_apex_history_20261203.sh").read_text()
    forbidden = r"sterlingctl\s+(?:backup|restore-check|recovery-capture|recovery-restore|recovery-maintenance-check)\b"
    assert not re.search(forbidden, runner)
    assert "TARGET_RECOVERY=PENDING_SEPARATE_RECOVERY_WORKFLOW" in runner
    assert "fresh_restore_performed" in runner
    assert "REUSED_PREVIOUS_FULL_PROOF" in runner


# Deployment request / storage dependency regressions (offline Bash/Git stubs).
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
