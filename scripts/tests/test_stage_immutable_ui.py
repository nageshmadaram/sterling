"""Isolated release staging must not modify the live trading or web process."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

SOURCE = Path(__file__).resolve().parents[1] / 'stage_immutable_ui.py'
spec = importlib.util.spec_from_file_location('isolated_frontend_stager_tests', SOURCE)
stager = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stager)
SHA = 'a' * 40


def prepare(tmp_path, monkeypatch, *, valid=True):
    root = tmp_path / 'sterling'
    state = root / '.runtime/stack'
    releases = state / 'releases'
    releases.mkdir(parents=True)
    old = releases / ('b' * 40)
    (old / 'assets').mkdir(parents=True)
    (old / 'assets' / 'old-tab.js').write_text('previous browser asset')
    (state / 'published').symlink_to(old, target_is_directory=True)
    monkeypatch.setattr(stager, 'ROOT', root)
    monkeypatch.setattr(stager, 'STATE', state)
    monkeypatch.setattr(stager, 'RELEASES', releases)
    monkeypatch.setattr(stager.subprocess, 'run', lambda *args, **kw: SimpleNamespace(stdout=SHA + '\n'))

    def fake_archive(sha, stage):
        assert sha == SHA
        frontend = stage / 'frontend'
        frontend.mkdir(parents=True)
        (frontend / 'package-lock.json').write_text('{}')

    def fake_build(frontend, sha):
        assert frontend.is_dir() and sha == SHA
        output = frontend / 'dist'
        output.mkdir()
        (output / 'index.html').write_text('<html>ok</html>')
        (output / 'sterling-build.json').write_text(json.dumps({'sha': sha if valid else 'c' * 40}))
        (output / 'sterling-changelog.json').write_text(json.dumps({'buildSha': sha}))
        (output / 'assets').mkdir()
        (output / 'assets' / 'new-tab.js').write_text('new browser asset')

    monkeypatch.setattr(stager, 'archive_checkout', fake_archive)
    monkeypatch.setattr(stager, 'run_build', fake_build)
    return state, releases


def test_stage_creates_verified_release_without_publishing(tmp_path, monkeypatch):
    state, releases = prepare(tmp_path, monkeypatch)
    published = (state / 'published').resolve(strict=True)
    stager.stage(SHA)
    assert stager.build_valid(releases / SHA, SHA)
    assert (releases / SHA / 'assets/old-tab.js').is_file()
    assert (releases / SHA / 'assets/new-tab.js').is_file()
    assert (state / 'published').resolve(strict=True) == published
    # A repeated call is harmless and does not trigger a rebuild.
    monkeypatch.setattr(stager, 'run_build', lambda *args: pytest.fail('not idempotent'))
    stager.stage(SHA)


def test_stage_refuses_wrong_build_sha_and_preserves_live_pointer(tmp_path, monkeypatch):
    state, releases = prepare(tmp_path, monkeypatch, valid=False)
    original = (state / 'published').resolve(strict=True)
    with pytest.raises(SystemExit, match='output identity'):
        stager.stage(SHA)
    assert not (releases / SHA).exists()
    assert (state / 'published').resolve(strict=True) == original


def test_stage_refuses_incomplete_release_without_deleting_it(tmp_path, monkeypatch):
    state, releases = prepare(tmp_path, monkeypatch)
    incomplete = releases / SHA
    incomplete.mkdir()
    (incomplete / 'operator-note.txt').write_text('preserve this evidence')
    monkeypatch.setattr(stager, 'run_build', lambda *args: pytest.fail('should abort early'))
    with pytest.raises(SystemExit, match='incomplete or untrusted'):
        stager.stage(SHA)
    assert (incomplete / 'operator-note.txt').read_text() == 'preserve this evidence'


def test_stage_rejects_invalid_sha(tmp_path, monkeypatch):
    prepare(tmp_path, monkeypatch)
    for invalid in ('', '012345678', '../escape', 'g'*40):
        with pytest.raises(SystemExit, match='invalid commit SHA'):
            stager.stage(invalid)


def test_stage_refuses_moved_main_without_touching_current_release(tmp_path, monkeypatch):
    state, releases = prepare(tmp_path, monkeypatch)
    original = (state / 'published').resolve(strict=True)
    with pytest.raises(SystemExit, match='approved presentation ref moved'):
        stager.stage('d'*40)
    assert (state / 'published').resolve(strict=True) == original
    assert not (releases / ('d'*40)).exists()


def test_staging_approved_release_ref_rejects_wrong_sha(tmp_path, monkeypatch):
    state,releases=prepare(tmp_path,monkeypatch)
    with pytest.raises(SystemExit, match='approved presentation ref moved'):
        stager.stage('d'*40,'refs/remotes/origin/release/approved-20261112')
    assert not (releases / ('d'*40)).exists()


@pytest.mark.parametrize('ref', ['refs/remotes/origin/main', 'refs/remotes/origin/release/../bad',
                                  'refs/tags/latest', 'refs/remotes/origin/release/.'])
def test_staging_rejects_unapproved_release_ref(tmp_path, monkeypatch, ref):
    prepare(tmp_path,monkeypatch)
    with pytest.raises(SystemExit, match='unsupported immutable presentation release ref'):
        stager.stage(SHA,ref)
