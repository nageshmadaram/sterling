import importlib.util
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]

spec = importlib.util.spec_from_file_location(
    "identical_tree_stack",
    ROOT / "scripts/sterling_stack.py",
)
stack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stack)


@pytest.mark.parametrize(
    "ownership,healthy,changed,expected",
    [
        (True, True, False, True),
        (False, True, False, False),
        (True, False, False, False),
        (False, False, False, False),
        (True, True, True, False),
    ],
)
def test_identical_tree_merge_compatibility(
    tmp_path, monkeypatch,
    ownership, healthy, changed, expected,
):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(repo), *args],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()

    git("init", "-q")
    git("config", "user.name", "Regression Test")
    git("config", "user.email", "test@example.invalid")

    paths = {
        "backend/main.py",
        "backend/app/__init__.py",
        *stack._FRONTEND_CONTRACT_PATHS,
    }

    for name in paths:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("original")

    git("add", ".")
    git("commit", "-qm", "Initial source")
    old = git("rev-parse", "HEAD")

    if changed:
        (repo / "backend/main.py").write_text("changed")
        git("add", ".")
        git("commit", "-qm", "Changed backend")
    else:
        git("commit", "--allow-empty", "-qm", "New identity")

    new = git("rev-parse", "HEAD")

    monkeypatch.setattr(stack, "ROOT", repo)
    monkeypatch.setattr(
        stack, "_verified_backend_listener_pids",
        lambda: [123] if ownership else [],
    )
    monkeypatch.setattr(
        stack, "_backend_http_ready",
        lambda: healthy,
    )

    assert stack.frontend_only_release_compatible(
        new, old
    ) is expected
