"""SHA-pinned web manager recognition must not weaken process identity gates."""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "sterling_pinned_manager_identity_test", ROOT / "scripts/sterling_stack.py"
)
stack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stack)
SHA = "a" * 40


@pytest.fixture
def fake_checkout(tmp_path, monkeypatch):
    (tmp_path / "scripts").mkdir()
    monkeypatch.setattr(stack, "ROOT", tmp_path)
    return tmp_path


def start_script(root, name, *, directory="scripts"):
    folder = root / directory
    folder.mkdir(exist_ok=True)
    script = folder / name
    script.write_text("import time\ntime.sleep(30)\n")
    process = subprocess.Popen(
        [sys.executable, str(script), "run", "--all", "--skip-build"],
        cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return process


def finish(process):
    if process.poll() is None:
        process.terminate()
    process.wait(timeout=5)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux /proc identity")
@pytest.mark.parametrize("name,kind", [
    ("sterling_stack.py", "canonical"),
    (f".sterling-web-{SHA}.py", "pinned"),
    (f".sterling-web-{'b'*64}.py", "pinned"),
])
def test_exact_owned_manager_is_live(fake_checkout, monkeypatch, name, kind):
    process = start_script(fake_checkout, name)
    try:
        identity = stack._manager_script_identity(process.pid)
        assert identity is not None
        assert identity["kind"] == kind
        assert stack.alive(process.pid) is True
    finally:
        finish(process)
    assert stack.alive(process.pid) is False


@pytest.mark.skipif(sys.platform != "linux", reason="Linux /proc identity")
@pytest.mark.parametrize("directory,name", [
    ("scripts", ".sterling-web-not-a-commit.py"),
    ("scripts", ".sterling-web-1234.py"),
    ("other", f".sterling-web-{SHA}.py"),
    ("other", "sterling_stack.py"),
])
def test_forged_name_or_wrong_directory_rejected(fake_checkout, directory, name):
    process = start_script(fake_checkout, name, directory=directory)
    try:
        assert stack._manager_script_identity(process.pid) is None
        assert stack.alive(process.pid) is False
    finally:
        finish(process)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux /proc identity")
def test_unknown_or_stale_pid_never_lives(fake_checkout):
    assert not stack.alive(0)
    assert not stack.alive(-1)
    assert not stack.alive("invalid")
    assert not stack.alive(2**31 - 1)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux /proc identity")
def test_pin_gracefully_stops_only_verified_unmanaged_manager(fake_checkout, monkeypatch):
    monkeypatch.setattr(stack, "_systemd_web_owns_manager", lambda _pid: False)
    process = start_script(fake_checkout, f".sterling-web-{SHA}.py")
    try:
        assert stack.alive(process.pid)
        stack._stop_old_managed_presentation(process.pid)
        assert process.wait(timeout=5) is not None
    finally:
        finish(process)


@pytest.mark.skipif(sys.platform != "linux", reason="Linux /proc identity")
def test_systemd_owned_pin_cannot_be_stopped_by_cli(fake_checkout, monkeypatch):
    monkeypatch.setattr(stack, "_systemd_web_owns_manager", lambda _pid: True)
    process = start_script(fake_checkout, f".sterling-web-{SHA}.py")
    try:
        with pytest.raises(RuntimeError, match="Systemd owns"):
            stack._stop_old_managed_presentation(process.pid)
        assert stack.alive(process.pid)
    finally:
        finish(process)


def test_systemd_ownership_requires_matching_active_pid(monkeypatch):
    def make(result):
        monkeypatch.setattr(stack.subprocess, "run", lambda *a, **kw: result)
    make(SimpleNamespace(returncode=0, stdout="MainPID=123\nActiveState=active\n"))
    assert stack._systemd_web_owns_manager(123) is True
    assert stack._systemd_web_owns_manager(124) is False
    make(SimpleNamespace(returncode=0, stdout="MainPID=123\nActiveState=failed\n"))
    assert stack._systemd_web_owns_manager(123) is False


def test_status_reports_pin_without_claiming_release_compatibility(monkeypatch):
    monkeypatch.setattr(stack, "_manager_script_identity",
                        lambda pid: {"kind": "pinned", "sha": SHA})
    monkeypatch.setattr(stack, "_managed_web_owns_port", lambda state: False)
    monkeypatch.setattr(stack, "_backend_listener_present", lambda: False)
    result = stack.live_presentation_status(
        {"manager_pid": 111, "phase": "ready", "release_stale": True,
         "release_commit": "c" * 40, "release_target_commit": "d" * 40}, True)
    assert result["manager_running"] is True
    assert result["gateway_running"] is False
    assert result["manager_script_kind"] == "pinned"
    assert result["manager_source_sha"] == SHA
    assert result["release_stale"] is True
    assert result["release_commit"] != result["release_target_commit"]
