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
