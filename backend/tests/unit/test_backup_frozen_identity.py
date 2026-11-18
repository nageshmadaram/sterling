"""Maintenance backups preserve, rather than rewrite, the older trading freeze."""
from dataclasses import replace
import json
import sqlite3

import pytest
from app.core import backup_manifest as bm
from app.services.snapback_backup import sha256_file

@pytest.fixture
def captured(tmp_path,monkeypatch):
    monkeypatch.setattr(bm,'REQUIRED_ARTIFACTS',())
    monkeypatch.setattr(bm,'_release_facts',lambda:('a'*40,'runtime-release',{}))
    with sqlite3.connect(tmp_path/'runtime.db') as c:c.execute('CREATE TABLE intents(id INTEGER)')
    (tmp_path/'release.json').write_text(json.dumps({'build':{'runtime_sha':'a'*40,'release_tag':'runtime-release'}}))
    (tmp_path/'coverage.json').write_text('[]')
    state=tmp_path/'state';lanes=state/'lane_manifests';lanes.mkdir(parents=True)
    frozen={'build':{'runtime_sha':'b'*40,'release_tag':'frozen-release'},'generated_at':'synthetic','lane_count':1,'lanes':[{'lane_key':'synthetic:shadow','state':'SHADOW'}]}
    (state/'release_manifest.json').write_text(json.dumps(frozen))
    (lanes/'synthetic__shadow.json').write_text(json.dumps({**frozen['lanes'][0],'build':frozen['build'],'generated_at':frozen['generated_at']}))
    original=(state/'release_manifest.json').read_bytes()
    manifest=bm.build_backup_manifest(tmp_path)
    return tmp_path,manifest,original

def test_maintenance_restore_proves_runtime_and_frozen_identities_separately(captured):
    directory,manifest,original=captured
    assert manifest.release_sha=='a'*40
    assert manifest.frozen_release_identity=={'runtime_sha':'b'*40,'release_tag':'frozen-release'}
    proof=bm.prove_restore(directory,manifest)
    assert proof.passed,proof.failures
    assert (directory/'state/release_manifest.json').read_bytes()==original
    roundtrip=bm.BackupManifest.from_dict(manifest.as_dict())
    assert roundtrip.frozen_release_identity==manifest.frozen_release_identity
    assert bm.record_restore_proof(roundtrip,proof).frozen_release_identity==manifest.frozen_release_identity

def test_legacy_backup_retains_its_original_strict_identity_rule(captured):
    directory,manifest,_=captured
    payload=manifest.as_dict();payload.pop('frozen_release_identity')
    proof=bm.prove_restore(directory,bm.BackupManifest.from_dict(payload))
    assert not proof.passed
    assert 'frozen release_manifest: runtime_sha differs from backup identity' in proof.failures

@pytest.mark.parametrize('identity',[{},[],{'runtime_sha':'not-a-sha','release_tag':'frozen-release'},{'runtime_sha':'b'*40}, {'runtime_sha':None,'release_tag':'frozen-release'}, {'runtime_sha':'c'*40,'release_tag':'frozen-release'}])
def test_invalid_or_mismatched_frozen_identity_fails_closed(captured,identity):
    directory,manifest,_=captured
    proof=bm.prove_restore(directory,replace(manifest,frozen_release_identity=identity))
    assert not proof.passed

def test_frozen_identity_does_not_override_runtime_identity(captured):
    directory,manifest,_=captured
    proof=bm.prove_restore(directory,replace(manifest,release_sha='c'*40))
    assert not proof.passed
    assert any('release.json: runtime_sha does not match' in f for f in proof.failures)

def test_changed_frozen_file_fails_even_if_checksum_is_rewritten(captured):
    directory,manifest,_=captured;p=directory/'state/release_manifest.json'
    frozen=json.loads(p.read_text());frozen['build']['runtime_sha']='c'*40;p.write_text(json.dumps(frozen))
    checksums={**manifest.file_checksums,'state/release_manifest.json':sha256_file(p)}
    proof=bm.prove_restore(directory,replace(manifest,file_checksums=checksums))
    assert not proof.passed
    assert any('runtime_sha differs' in f for f in proof.failures)

def test_changed_lane_still_fails_projection_check(captured):
    directory,manifest,_=captured;p=directory/'state/lane_manifests/synthetic__shadow.json'
    lane=json.loads(p.read_text());lane['state']='LIVE';p.write_text(json.dumps(lane))
    proof=bm.prove_restore(directory,replace(manifest,file_checksums={**manifest.file_checksums,'state/lane_manifests/synthetic__shadow.json':sha256_file(p)}))
    assert not proof.passed
    assert any('frozen lane manifests:' in f for f in proof.failures)

def test_captured_identity_requires_its_artifact(captured):
    directory,manifest,_=captured;(directory/'state/release_manifest.json').unlink()
    proof=bm.prove_restore(directory,manifest)
    assert not proof.passed
    assert 'frozen release_manifest: captured identity has no artifact' in proof.failures


def test_capture_rejects_invalid_frozen_identity(captured):
    directory,_,_=captured
    p=directory/'state/release_manifest.json';payload=json.loads(p.read_text())
    payload['build']['runtime_sha']='unknown';p.write_text(json.dumps(payload))
    with pytest.raises(bm.BackupIntegrityError,match='invalid runtime SHA'):
        bm.build_backup_manifest(directory)
