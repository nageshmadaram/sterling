"""The retired historical runner cannot execute recovery or restart operations."""
from pathlib import Path
import subprocess

SCRIPT = Path(__file__).resolve().parents[1] / "recover_frozen_identity_and_deploy.sh"


def test_retired_runner_shell_syntax():
    assert subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True).returncode == 0


def test_retired_runner_refuses_before_host_io(tmp_path):
    result = subprocess.run(["bash", str(SCRIPT)], cwd=tmp_path,
                            capture_output=True, text=True, timeout=5)
    assert result.returncode == 2
    assert "BLOCKED: retired" in result.stderr
    assert "ROUTINE_DEPLOYMENT_RECOVERY.md" in result.stderr
    assert list(tmp_path.iterdir()) == []
