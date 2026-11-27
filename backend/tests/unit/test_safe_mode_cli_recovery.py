"""Exercise the actual CLI command in an isolated subprocess; no broker or live DB."""
import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def cli(tmp_path):
    script = Path(__file__).resolve().parents[3] / "scripts/sterling-safe-mode"
    app = tmp_path / "backend/app"
    core, services = app / "core", app / "services"
    core.mkdir(parents=True)
    services.mkdir()
    for directory in (app, core, services):
        (directory / "__init__.py").touch()
    (core / "runtime_env.py").write_text("def load_sterling_env(): pass\n")
    (services / "safety_supervisor.py").write_text(
        "import os\nfrom pathlib import Path\n"
        "def safe_mode_path(): return Path(os.environ['STERLING_ROOT'])/'canonical.json'\n"
    )
    (services / "safe_mode.py").write_text(
        "from pathlib import Path\nfrom types import SimpleNamespace\n"
        "class SafeModeTrigger: OPERATOR='OPERATOR'\n"
        "class SafeModeService:\n"
        " def __init__(self,path): self.path=Path(path)\n"
        " def read_with_revision(self):\n"
        "  x=self.path.read_text() if self.path.exists() else 'missing'\n"
        "  return SimpleNamespace(active=x!='normal',entered_at=None,reason=x,triggers=['OPERATOR']),x\n"
        " def engage(self,**kw):\n"
        "  self.path.write_text('halt-new');return SimpleNamespace(reason=kw['reason'])\n"
    )
    (services / "db.py").write_text(
        "import os\nfrom pathlib import Path\n"
        "def init():\n"
        " if os.getenv('DB_RAISE')=='1': raise RuntimeError('database initialization failed')\n"
        " if os.getenv('DB_FAIL')=='1': return False\n"
        " if os.getenv('DB_NEW_HALT')=='1': (Path(os.environ['STERLING_ROOT'])/'canonical.json').write_text('halt-new')\n"
        " return True\n"
        "def halted_execution_controls(): return ['halt'] if os.getenv('DB_HALT')=='1' else []\n"
        "def describe_halt(halt): return halt\n"
    )
    (services / "live_runtime.py").write_text(
        "import os\nRESUME_CONFIRMATION='RESUME TRADING'\n"
        "def resume_safe_mode(**kw):\n"
        " assert kw['source']=='operator CLI' and kw['actor'].startswith('local:')\n"
        " assert kw['acknowledge_investigation'] and kw['reason']=='reviewed cause'\n"
        " service=kw['service']\n"
        " if kw['expected_revision']!=service.read_with_revision()[1]: raise RuntimeError('stale revision')\n"
        " if os.getenv('UNCLEAN')=='1': raise RuntimeError('local recovery checks failed')\n"
        " service.path.write_text('normal');return {'state':'NORMAL'}\n"
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith("STERLING_")}
    env.update(STERLING_ROOT=str(tmp_path), STERLING_PYTHON=sys.executable)
    state = tmp_path / "canonical.json"
    state.write_text("halt-old")

    def run(*args, **flags):
        return subprocess.run(
            ["bash", str(script), *args], cwd=tmp_path,
            env={**env, **flags}, capture_output=True, text=True, timeout=15,
        )

    return run, state


def test_status_uses_canonical_path_and_reads_after_database_init(cli):
    run, state = cli
    result = run("status", DB_NEW_HALT="1")
    assert result.returncode == 0, result.stderr
    assert "Safety revision   halt-new" in result.stdout
    assert "SAFE MODE         ON" in result.stdout


@pytest.mark.parametrize("flag", ["DB_FAIL", "DB_RAISE", "DB_HALT"])
def test_status_blocks_when_database_or_execution_control_is_not_clear(cli, flag):
    run, state = cli
    state.write_text("normal")
    result = run("status", **{flag: "1"})
    assert result.returncode == 0
    assert "New trades        BLOCKED" in result.stdout


def test_old_unbound_release_command_is_refused(cli):
    run, state = cli
    result = run("off", "--ack")
    assert result.returncode != 0
    assert state.read_text() == "halt-old"


@pytest.mark.parametrize(("flag", "expected"), [
    ("DB_FAIL", "halt-old"), ("UNCLEAN", "halt-old"), ("DB_NEW_HALT", "halt-new"),
])
def test_off_refuses_failed_or_superseded_review(cli, flag, expected):
    run, state = cli
    result = run("off", "--ack", "--revision", "halt-old", "--reason", "reviewed cause", **{flag: "1"})
    assert result.returncode != 0
    assert "REFUSED" in result.stdout
    assert state.read_text() == expected


def test_matching_review_delegates_to_shared_resume_with_actor_and_reason(cli):
    run, state = cli
    result = run("off", "--ack", "--revision", "halt-old", "--reason", "reviewed cause")
    assert result.returncode == 0, result.stdout + result.stderr
    assert state.read_text() == "normal"
    assert "All other entry restrictions still apply" in result.stdout


@pytest.mark.parametrize("flag", ["DB_FAIL", "DB_RAISE"])
def test_on_still_works_when_database_is_unavailable(cli, flag):
    run, state = cli
    result = run("on", "operator halt", **{flag: "1"})
    assert result.returncode == 0, result.stderr
    assert state.read_text() == "halt-new"
    assert "operator halt" in result.stdout
