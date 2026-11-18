"""The remote main publisher deploys only committed frontend, not broker runtime."""
import importlib.util
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "sterling_auto_publish_test", ROOT / "scripts/sterling_stack.py"
)
stack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stack)


def manager(tmp_path, monkeypatch):
    monkeypatch.setattr(stack, "STATE", tmp_path)
    return stack.Stack(SimpleNamespace(
        provider="local", hostname="", port=5180, dev=True, dev_port=5174
    ))


def test_remote_origin_main_is_default_without_touching_checkout(monkeypatch, tmp_path):
    monkeypatch.delenv("STERLING_PUBLISH_REF", raising=False)
    monkeypatch.delenv("STERLING_PUBLISH_FETCH", raising=False)
    instance = manager(tmp_path, monkeypatch)
    assert instance.publisher.ref == "origin/main"
    assert instance.release_poll_seconds == 15
    assert instance.auto_fetch is True
    assert instance.status["release_auto_fetch"] is True
    assert instance.backend_owned is False
    assert instance.children == {}


def test_manual_pin_and_explicit_opt_out(monkeypatch, tmp_path):
    monkeypatch.setenv("STERLING_PUBLISH_REF", "main")
    monkeypatch.delenv("STERLING_PUBLISH_FETCH", raising=False)
    assert manager(tmp_path, monkeypatch).auto_fetch is False
    monkeypatch.setenv("STERLING_PUBLISH_REF", "origin/main")
    monkeypatch.setenv("STERLING_PUBLISH_FETCH", "0")
    assert manager(tmp_path, monkeypatch).auto_fetch is False


def test_fetch_is_fast_forward_only_and_publishes_isolated_frontend(monkeypatch, tmp_path):
    monkeypatch.delenv("STERLING_PUBLISH_REF", raising=False)
    monkeypatch.delenv("STERLING_PUBLISH_FETCH", raising=False)
    instance = manager(tmp_path, monkeypatch)
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        # Probe calls (e.g. ss socket scan in observe_backend) must return
        # stdout="" so _gateway_listener_pids does not crash on None.
        return subprocess.CompletedProcess(cmd, 0, stdout="")

    monkeypatch.setattr(stack.subprocess, "run", fake_run)
    monkeypatch.setattr(instance.publisher, "publish", lambda: ("a" * 40, True))
    instance.refresh_committed_release(True)
    assert instance.release_results.get_nowait() == ("ready", "a" * 40, True)
    # The git fetch must be the first (and primary) subprocess call.
    # observe_backend() may also run ss to probe listener PIDs; filter to the
    # git call to verify only the fetch contract without over-constraining the
    # number of incidental probe calls.
    git_calls = [c for c, _ in calls if c and c[0] == "git"]
    assert len(git_calls) == 1
    command = git_calls[0]
    git_kwargs = next(kw for c, kw in calls if c == command)
    assert command == [
        "git", "-C", str(stack.ROOT), "fetch", "--no-tags", "origin",
        "refs/heads/main:refs/remotes/origin/main",
    ]
    assert git_kwargs["check"] is True
    assert "merge" not in command and "--force" not in command
    assert instance.backend_owned is False
    assert instance.children == {}


def test_remote_rewind_never_promotes(monkeypatch, tmp_path):
    monkeypatch.setattr(stack, "STATE", tmp_path)
    publisher = stack.CommittedFrontend("origin/main")
    monkeypatch.setattr(publisher, "resolve_commit", lambda: "b" * 40)
    monkeypatch.setattr(publisher, "current", lambda: "a" * 40)
    commands = []

    def reject(cmd, **kwargs):
        commands.append(cmd)
        # A divergent/rewound target may share a merge base. It must still
        # be rejected unless the published release is its direct ancestor.
        return subprocess.CompletedProcess(cmd, 1 if "--is-ancestor" in cmd else 0)

    monkeypatch.setattr(stack.subprocess, "run", reject)
    with pytest.raises(RuntimeError, match="not a descendant"):
        publisher.publish()
    assert commands == [
        ["git", "-C", str(stack.ROOT), "merge-base",
         "--is-ancestor", "a" * 40, "b" * 40],
    ]
    assert not (tmp_path / "published.next").exists()


def test_failure_reason_explains_build_and_storage_without_leaking_argv():
    build=subprocess.CalledProcessError(1,['npm','run','build','--token=never-publish-me'])
    assert stack.release_failure_reason(build)=='FRONTEND_BUILD_FAILED_CHECK_RELEASE_BUILD_LOG'
    assert 'never-publish-me' not in stack.release_failure_reason(build)
    assert stack.release_failure_reason(stack.ReleaseStorageBlocked('private disk path'))=='DISK_RESERVE_BELOW_2_GIB'
    fetch=subprocess.CalledProcessError(128,['git','-C','/private/path','fetch','origin','main'])
    assert stack.release_failure_reason(fetch)=='MAIN_FETCH_FAILED'


def test_publisher_validates_build_and_changelog_shas_before_promoting(tmp_path):
    built=tmp_path/'dist'
    built.mkdir()
    (built/'index.html').write_text('<html>APP</html>')
    old_sha='a'*40
    new_sha='b'*40
    (built/'sterling-build.json').write_text('{"sha":"'+old_sha+'"}')
    (built/'sterling-changelog.json').write_text('{"buildSha":"'+old_sha+'","entries":[]}')
    stack.CommittedFrontend.validate_built_release(built,old_sha)
    with pytest.raises(RuntimeError,match='does not match'):
        stack.CommittedFrontend.validate_built_release(built,new_sha)
    (built/'sterling-build.json').write_text('{"sha":"'+new_sha+'"}')
    with pytest.raises(RuntimeError,match='does not match'):
        stack.CommittedFrontend.validate_built_release(built,new_sha)
    (built/'sterling-changelog.json').write_text('{"buildSha":"'+new_sha+'","entries":[]}')
    stack.CommittedFrontend.validate_built_release(built,new_sha)
    (built/'sterling-changelog.json').unlink()
    with pytest.raises(RuntimeError,match='missing'):
        stack.CommittedFrontend.validate_built_release(built,new_sha)


def test_manager_status_includes_active_auto_publish_configuration(monkeypatch,tmp_path):
    monkeypatch.delenv('STERLING_PUBLISH_REF',raising=False)
    monkeypatch.delenv('STERLING_PUBLISH_FETCH',raising=False)
    instance=manager(tmp_path,monkeypatch)
    assert instance.auto_fetch
    assert instance.status['release_ref']=='origin/main'
    assert instance.status['release_target_commit']==''
    assert instance.status['release_update_pending'] is False
    assert instance.status['release_failure_reason']==''
