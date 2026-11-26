"""Static tests for the exact-allowlist GitHub OAuth maintenance preflight."""
from __future__ import annotations

import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "check_github_oauth_rollout.py"
spec = importlib.util.spec_from_file_location("check_github_oauth_rollout", SCRIPT)
assert spec and spec.loader
rollout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rollout)


def test_exact_reviewed_runtime_and_regression_test_inventory():
    reviewed = rollout.EXPECTED_RUNTIME_FILES | rollout.EXPECTED_TEST_FILES
    assert len(rollout.EXPECTED_RUNTIME_FILES) == 4
    assert len(rollout.EXPECTED_TEST_FILES) == 6
    assert rollout.EXPECTED_RUNTIME_FILES.isdisjoint(rollout.EXPECTED_TEST_FILES)
    assert rollout.backend_delta_allowed(reviewed)


def test_unreviewed_backend_runtime_changes_are_rejected():
    reviewed = rollout.EXPECTED_RUNTIME_FILES | rollout.EXPECTED_TEST_FILES
    for unexpected in (
        "backend/main.py",
        "backend/app/services/order_execution.py",
        "backend/app/core/security.py",
        "backend/app/services/auth/configuration_policy.py",
        "backend/app/services/github_app_connection.py",
        "backend/tests/test_extra_oauth.py",
        "backend/.env",
    ):
        assert not rollout.backend_delta_allowed(reviewed | {unexpected}), unexpected


def test_incomplete_runtime_or_test_inventory_is_rejected():
    reviewed = rollout.EXPECTED_RUNTIME_FILES | rollout.EXPECTED_TEST_FILES
    for removed in reviewed:
        assert not rollout.backend_delta_allowed(reviewed - {removed}), removed


def test_no_backend_changes_are_not_misclassified_as_reviewed_oauth_update():
    assert not rollout.backend_delta_allowed(set())
