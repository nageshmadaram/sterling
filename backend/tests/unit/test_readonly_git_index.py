"""Provenance readers must not refresh the shared Git index."""
from unittest.mock import Mock
from types import SimpleNamespace

from app.core import runtime_identity, release_manifest


def test_startup_status_disables_optional_index_writes(monkeypatch):
    monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
    run = Mock(return_value=SimpleNamespace(stdout=" M app/a.py\n"))
    monkeypatch.setattr(runtime_identity.subprocess, "run", run)
    assert runtime_identity.source_dirty() is True
    assert run.call_args.kwargs["env"]["GIT_OPTIONAL_LOCKS"] == "0"


def test_manifest_status_disables_optional_index_writes(monkeypatch):
    monkeypatch.setenv("GIT_OPTIONAL_LOCKS", "1")
    monkeypatch.setattr(release_manifest, "_git", lambda *args: ".git")
    run = Mock(return_value=SimpleNamespace(stdout="", returncode=0))
    monkeypatch.setattr(release_manifest.subprocess, "run", run)
    assert release_manifest.working_tree_clean() is True
    assert run.call_args.kwargs["env"]["GIT_OPTIONAL_LOCKS"] == "0"
