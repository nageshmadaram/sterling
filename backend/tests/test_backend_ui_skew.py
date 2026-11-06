"""A published UI ahead of the running backend is surfaced, never silent 422s.

2026-10-31: the stack published main's UI (new preference keys) while the
backend still ran an older checkout, so every preference PATCH returned 422.
"""
import importlib.util
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import runtime_identity as identity

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sterling_skew_test", ROOT / "scripts/sterling_stack.py")
stack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stack)


def _rev(ref):
    return subprocess.run(["git", "-C", str(ROOT), "rev-parse", ref],
                          capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def commits():
    """Two real commits where OLD is an ancestor of NEW."""
    try:
        return _rev("HEAD~1"), _rev("HEAD")
    except subprocess.CalledProcessError:
        pytest.skip("needs a git checkout with history")


# --- stack: ancestry and promotion gate ----------------------------------

def test_stack_skew_uses_git_ancestry(commits):
    old, new = commits
    assert stack.backend_ui_skew(new, new) == "ok"
    assert stack.backend_ui_skew(old, new) == "ok"  # backend newer than UI is fine
    assert stack.backend_ui_skew(new, old) == "backend_older"
    assert stack.backend_ui_skew(new, "") == "unknown"
    assert stack.backend_ui_skew(new, "f" * 40) == "unknown"  # unknown object never blocks


def _publisher(tmp_path, monkeypatch, *, previous, target="b" * 40):
    monkeypatch.setattr(stack, "STATE", tmp_path)
    publisher = stack.CommittedFrontend("main")
    (publisher.releases / target).mkdir(parents=True)
    (publisher.releases / target / "index.html").write_text("<html></html>")
    (publisher.releases / target / "sterling-build.json").write_text('{"sha":"'+target+'"}')
    (publisher.releases / target / "sterling-changelog.json").write_text('{"buildSha":"'+target+'"}')
    monkeypatch.setattr(publisher, "resolve_commit", lambda: target)
    monkeypatch.setattr(publisher, "current", lambda: previous)
    monkeypatch.setattr(stack, "backend_runtime_sha", lambda: "c" * 40)
    return publisher


def test_publish_refuses_ui_newer_than_backend(monkeypatch, tmp_path):
    seen = []
    publisher = _publisher(tmp_path, monkeypatch, previous="a" * 40)
    monkeypatch.delenv("STERLING_PUBLISH_ALLOW_BACKEND_SKEW", raising=False)
    monkeypatch.setattr(stack, "backend_ui_skew", lambda ui, be: seen.append((ui, be)) or "backend_older")
    monkeypatch.setattr(stack, "frontend_only_release_compatible", lambda ui, be: False)
    with pytest.raises(stack.BackendSkewBlocked) as blocked:
        publisher.publish()
    assert seen == [("b" * 40, "c" * 40)]
    assert not publisher.pointer.exists()  # the previous UI keeps serving
    assert stack.release_failure_reason(blocked.value) == "BACKEND_SOURCE_PROOF_REQUIRED_PRESERVE_RUNNING_BACKEND"


def test_publish_promotes_only_after_proving_backend_compatibility(monkeypatch, tmp_path):
    publisher = _publisher(tmp_path, monkeypatch, previous="a" * 40)
    monkeypatch.setattr(stack, "backend_ui_skew", lambda ui, be: "ok")
    assert publisher.publish() == ("b" * 40, True)
    assert publisher.pointer.resolve().name == "b" * 40


@pytest.mark.parametrize("skew", ["unknown", "backend_older"])
def test_publish_preserves_last_good_ui_when_backend_unverified(monkeypatch, tmp_path, skew):
    publisher = _publisher(tmp_path, monkeypatch, previous="a" * 40)
    monkeypatch.delenv("STERLING_PUBLISH_ALLOW_BACKEND_SKEW", raising=False)
    monkeypatch.setattr(stack, "backend_ui_skew", lambda ui, be: skew)
    with pytest.raises(stack.BackendSkewBlocked) as error:
        publisher.publish()
    assert not publisher.pointer.exists()
    assert stack.release_failure_reason(error.value) == (
        "BACKEND_COMPATIBILITY_UNVERIFIED_CHECK_BACKEND" if skew == "unknown"
        else "BACKEND_SOURCE_PROOF_REQUIRED_PRESERVE_RUNNING_BACKEND"
    )


@pytest.mark.parametrize("returncode", [1, 128])
def test_diverged_or_missing_git_history_never_claims_backend_is_older(monkeypatch, returncode):
    monkeypatch.setattr(
        stack.subprocess, "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=returncode),
    )
    assert stack.backend_ui_skew("a" * 40, "b" * 40) == "unknown"
    monkeypatch.setattr(identity, "_BOOT", {"checkout_sha_at_start": "b" * 40})
    monkeypatch.setattr(identity, "_COMPAT_CACHE", {})
    assert identity.ui_compatibility("a" * 40)["status"] == "unknown"


def test_first_release_allowed_but_environment_override_cannot_bypass_skew(monkeypatch, tmp_path):
    monkeypatch.setattr(stack, "backend_ui_skew", lambda ui, be: "backend_older")
    first = _publisher(tmp_path / "first", monkeypatch, previous="")
    assert first.publish() == ("b" * 40, True)  # serving nothing is worse
    monkeypatch.setenv("STERLING_PUBLISH_ALLOW_BACKEND_SKEW", "1")
    forced = _publisher(tmp_path / "forced", monkeypatch, previous="a" * 40)
    with pytest.raises(stack.BackendSkewBlocked):
        forced.publish()
    assert not forced.pointer.exists()


def test_manager_reports_skew_loudly_once(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(stack, "STATE", tmp_path)
    instance = stack.Stack(SimpleNamespace(provider="local", hostname="", port=5180, dev=False, dev_port=5174))
    assert instance.status["backend_ui_skew"] == "unknown"
    monkeypatch.setattr(instance.publisher, "current", lambda: "b" * 40)
    monkeypatch.setattr(instance.publisher, "publish", lambda: ("b" * 40, False))
    monkeypatch.setattr(stack, "backend_runtime_sha", lambda: "c" * 40)
    monkeypatch.setattr(stack, "backend_ui_skew", lambda ui, be: "backend_older")
    instance.refresh_committed_release(False)
    assert instance.release_results.get_nowait() == ("ready", "b" * 40, False)
    instance.report_backend_skew()
    instance.report_backend_skew()
    assert instance.status["backend_runtime_sha"] == "c" * 40
    assert instance.status["backend_ui_skew"] == "backend_older"
    assert capsys.readouterr().out.count("older than the published UI") == 1


def test_backend_runtime_sha_reads_live_probe(monkeypatch):
    monkeypatch.setattr(stack, "fetch", lambda url, timeout=8: (200, '{"alive":true,"backend_sha":"' + "d" * 40 + '"}'))
    assert stack.backend_runtime_sha() == "d" * 40
    monkeypatch.setattr(stack, "fetch", lambda url, timeout=8: (200, '{"alive":true,"backend_sha":"--evil"}'))
    assert stack.backend_runtime_sha() == ""

    def down(url, timeout=8):
        raise OSError("refused")
    monkeypatch.setattr(stack, "fetch", down)
    assert stack.backend_runtime_sha() == ""


# --- backend: running SHA and UI compatibility ---------------------------

def test_backend_reports_ui_compatibility(monkeypatch, commits):
    old, new = commits
    monkeypatch.setattr(identity, "_COMPAT_CACHE", {})
    monkeypatch.setattr(identity, "_BOOT", {"checkout_sha_at_start": old})
    assert identity.running_sha() == old
    assert identity.ui_compatibility(new)["status"] == "backend_older"
    assert identity.ui_compatibility(old) == {"backend_sha": old, "frontend_sha": old, "status": "ok"}
    monkeypatch.setattr(identity, "_BOOT", {"checkout_sha_at_start": new})
    assert identity.ui_compatibility(old.upper())["status"] == "ok"
    for bad in ("", "UNKNOWN", "--output=/tmp/x", "f" * 40):
        assert identity.ui_compatibility(bad)["status"] == "unknown"


def test_backend_without_startup_identity_is_unknown(monkeypatch):
    monkeypatch.setattr(identity, "_BOOT", None)
    assert identity.running_sha() is None
    assert identity.ui_compatibility("a" * 40)["status"] == "unknown"
    monkeypatch.setattr(identity, "_BOOT", {"checkout_sha_at_start": "UNKNOWN",
                                            "declared_runtime_sha": "e" * 40})
    assert identity.running_sha() == "e" * 40


def test_live_probe_and_compat_route_expose_backend_sha(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.v1.endpoints.snapback_ops import health_live
    from app.api.v1.endpoints.ui_preferences import release_compat
    from app.core.auth import get_current_user

    monkeypatch.setattr(identity, "_BOOT", {"checkout_sha_at_start": "a" * 40})
    app = FastAPI()
    app.add_api_route("/api/v1/health/live", health_live, methods=["GET"])
    app.add_api_route("/api/v1/auth/preferences/release-compat", release_compat, methods=["GET"])
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(user_id="u", owner_uid="u")
    with TestClient(app) as client:
        assert client.get("/api/v1/health/live").json()["backend_sha"] == "a" * 40
        body = client.get("/api/v1/auth/preferences/release-compat?frontend_sha=" + "a" * 40).json()
    assert body == {"backend_sha": "a" * 40, "frontend_sha": "a" * 40, "status": "ok"}
