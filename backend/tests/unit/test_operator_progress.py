"""Heartbeat diagnostics cannot convert a failed gate into a pass."""
import time

import pytest

from app.core.operator_progress import OperationProgress


def test_disabled_progress_is_silent(capsys):
    with OperationProgress("verify", enabled=False).running() as progress:
        progress.phase("checking")
    assert capsys.readouterr() == ("", "")


def test_phase_messages_and_heartbeat_go_only_to_stderr(capsys):
    with OperationProgress("freeze", enabled=True, interval=0.01).running() as progress:
        progress.phase("checking exposure")
        deadline = time.monotonic() + 2
        output = ""
        while "still running; progress not established" not in output:
            output += capsys.readouterr().err
            if time.monotonic() > deadline:
                pytest.fail("heartbeat did not appear")
            time.sleep(0.01)
        assert "checking exposure" in output
        print('{"ok": true}')
    assert capsys.readouterr().out == '{"ok": true}\n'


def test_failure_propagates_and_worker_stops(capsys):
    progress = OperationProgress("freeze", enabled=True, interval=0.01)
    with pytest.raises(RuntimeError, match="gate failed"):
        with progress.running():
            progress.phase("write")
            raise RuntimeError("gate failed")
    capsys.readouterr()
    time.sleep(0.05)
    assert capsys.readouterr() == ("", "")


def test_system_exit_is_not_swallowed():
    with pytest.raises(SystemExit) as exc:
        with OperationProgress("verify", enabled=False).running():
            raise SystemExit(2)
    assert exc.value.code == 2
