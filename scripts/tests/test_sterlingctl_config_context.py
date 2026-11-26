"""Operator commands must read the selected backend's .env, not caller cwd."""
from pathlib import Path
import os
import subprocess
import sys

import pytest


CLI = Path(__file__).resolve().parents[1] / "sterlingctl"


@pytest.mark.parametrize("caller", ["repo", "unrelated", "backend"])
def test_operator_settings_context_and_caller_cwd(tmp_path, caller):
    root = tmp_path / "repo"
    backend = root / "backend"
    core = backend / "app" / "core"
    core.mkdir(parents=True)
    for package in (core.parent, core):
        (package / "__init__.py").write_text("")
    (core / "runtime_env.py").write_text("def load_sterling_env(): return []\n")
    (core / "config.py").write_text(
        "from pathlib import Path\n"
        "settings = Path('.env').read_text().strip()\n"
    )
    (core / "release_manifest.py").write_text(
        "from app.core.config import settings\n"
        "from pathlib import Path\n"
        "def read_manifest(): return True\n"
        "def build_release_manifest(): raise AssertionError('unexpected build')\n"
        "def render_manifest(stored): return settings + '\\n' + str(Path.cwd())\n"
    )
    (backend / ".env").write_text("production-backend")
    (root / ".env").write_text("wrong-root")
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    (unrelated / ".env").write_text("wrong-caller")
    cwd = {"repo": root, "backend": backend, "unrelated": unrelated}[caller]
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "STERLING_ROOT": str(root),
        "STERLING_PYTHON": sys.executable,
    }
    result = subprocess.run(
        ["bash", str(CLI), "manifest"],
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        timeout=15,
        check=True,
    )
    assert result.stdout.splitlines() == ["production-backend", str(cwd)]
