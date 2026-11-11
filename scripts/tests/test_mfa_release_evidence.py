"""Synthetic source/runtime snapshots only; never contact a broker or public host."""
import importlib.util
import json
from pathlib import Path
import stat


path = Path(__file__).resolve().parents[1] / 'mfa_release_evidence.py'
spec = importlib.util.spec_from_file_location('mfa_release_evidence', path)
evidence = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evidence)
A, B = 'a' * 40, 'b' * 40


def complete(candidate=A, backend=A, published=A):
    status = {'backend_runtime_sha': backend, 'release_stale': candidate != published}
    api = {'backend_sha': backend, 'alive': True}
    gateway = {'release_commit': published, 'ready': True}
    build = {'sha': published}
    return status, api, gateway, build


def test_matching_runtime_and_candidate_does_not_authorize_trading():
    status, api, gateway, build = complete()
    result = evidence.evaluate(A, status, api, gateway, gateway, build, build, [])
    assert result['runtime_consistent'] is True
    assert result['release_source_parity'] == 'VERIFIED'
    assert result['live_trading_authority'] == 'NOT_AUTHORIZED'
    assert result['maintenance_gate'] == 'NOT_CHECKED_BY_THIS_AUDIT'


def test_old_runtime_consistent_but_source_delta_is_blocked():
    status, api, gateway, build = complete(candidate=B, backend=A, published=A)
    result = evidence.evaluate(B, status, api, gateway, gateway, build, build,
                               ['frontend/src/LoginGate.tsx', 'backend/app/media_templates/tv.html'])
    assert result['runtime_consistent'] is True
    assert result['release_source_parity'] == 'BLOCKED'
    assert 'BACKEND_SOURCE_CHANGED_CONTROLLED_MAINTENANCE_REQUIRED' in result['blockers']
    assert result['changed_backend_paths'] == ['backend/app/media_templates/tv.html']


def test_public_mismatch_or_missing_network_fails_closed():
    status, api, gateway, build = complete()
    bad = {'release_commit': B, 'ready': True}
    result = evidence.evaluate(A, status, api, gateway, bad, build, build, [])
    assert 'LOCAL_PUBLIC_ASSET_IDENTITY_MISMATCH' in result['blockers']
    absent = evidence.evaluate(A, status, api, gateway, {}, build, {}, None)
    assert absent['release_source_parity'] == 'BLOCKED'
    assert 'CANDIDATE_OR_IMMUTABLE_SOURCE_UNKNOWN' in absent['blockers']
    assert 'PUBLIC_OR_LOCAL_PUBLISHED_IDENTITY_UNAVAILABLE' in absent['blockers']


def test_unverified_backend_identity_blocks_even_when_frontends_match():
    status, api, gateway, build = complete()
    status['backend_runtime_sha'] = B
    result = evidence.evaluate(A, status, api, gateway, gateway, build, build, [])
    assert 'BACKEND_HEALTH_IDENTITY_UNVERIFIED' in result['blockers']


def test_archived_report_is_exclusive_and_owner_only(tmp_path):
    status, api, gateway, build = complete()
    result = evidence.evaluate(A, status, api, gateway, gateway, build, build, [])
    target = evidence.archive(result, tmp_path / 'new-evidence')
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    stored = json.loads(target.read_text())
    assert stored['candidate_sha'] == A
    assert 'password' not in target.read_text().lower()
    assert stored['live_trading_authority'] == 'NOT_AUTHORIZED'


def test_symlink_evidence_destination_refused(tmp_path):
    import pytest
    allowed = tmp_path / 'actual'
    allowed.mkdir()
    (tmp_path / 'alias').symlink_to(allowed, target_is_directory=True)
    with pytest.raises(OSError, match='symlink'):
        evidence.archive({'candidate_sha': A}, tmp_path / 'alias')


def test_supervisor_stale_flag_blocks_even_if_sha_values_match():
    status, api, gateway, build = complete()
    status['release_stale'] = True
    result = evidence.evaluate(A, status, api, gateway, gateway, build, build, [])
    assert result['release_source_parity'] == 'BLOCKED'
    assert 'SUPERVISOR_RELEASE_STALE_UNRESOLVED' in result['blockers']
