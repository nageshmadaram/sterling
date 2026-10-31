import importlib.util
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("release_audit", Path(__file__).resolve().parents[2] / "scripts" / "sterling_release_audit.py")
audit_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit_module)
SHA = "a" * 40


def test_exact_parity_does_not_grant_live_trading():
    with mock.patch.object(audit_module, "git_sha", return_value=SHA), mock.patch.object(
        audit_module, "probe", side_effect=[("READ", SHA), ("READ", SHA)]
    ):
        report = audit_module.audit("origin/main")
    assert report["runtime_parity"] == "PASS"
    assert report["live_trading_authority"] == "NOT_AUTHORIZED"
    assert report["checks"]["ci"] == "UNVERIFIED"


def test_mismatch_is_blocking_even_when_http_is_200():
    with mock.patch.object(audit_module, "git_sha", return_value=SHA), mock.patch.object(
        audit_module, "probe", side_effect=[("READ", "b" * 40), ("READ", SHA)]
    ):
        report = audit_module.audit("origin/main")
    assert report["runtime_parity"] == "BLOCKED"
    assert report["checks"]["backend"] == "MISMATCH"


def test_unavailable_backend_is_not_treated_as_compatible():
    with mock.patch.object(audit_module, "git_sha", return_value=SHA), mock.patch.object(
        audit_module, "probe", side_effect=[("UNAVAILABLE", None), ("READ", SHA)]
    ):
        report = audit_module.audit("origin/main")
    assert report["runtime_parity"] == "BLOCKED"
    assert report["checks"]["backend"] == "UNAVAILABLE"


def test_missing_git_ref_does_not_pass():
    with mock.patch.object(audit_module, "git_sha", side_effect=[None, SHA]), mock.patch.object(
        audit_module, "probe", side_effect=[("READ", SHA), ("READ", SHA)]
    ):
        report = audit_module.audit("origin/main")
    assert report["runtime_parity"] == "BLOCKED"
    assert report["checks"]["checkout"] == "BLOCKED"


def test_doctor_failure_cannot_grant_live_authority():
    with mock.patch.object(audit_module, "git_sha", return_value=SHA), mock.patch.object(
        audit_module, "probe", side_effect=[("READ", SHA), ("READ", SHA)]
    ), mock.patch.object(audit_module, "doctor_status", return_value="BLOCKED"):
        report = audit_module.audit("origin/main", doctor=True)
    assert report["checks"]["doctor"] == "BLOCKED"
    assert report["live_trading_authority"] == "NOT_AUTHORIZED"
