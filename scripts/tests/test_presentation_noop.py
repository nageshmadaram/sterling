"""Prevent accidental UI rollback or false success when a compatible UI is live."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

MODULE = Path(__file__).resolve().parents[1] / 'check_presentation_noop.py'
spec = importlib.util.spec_from_file_location('check_presentation_noop_tests', MODULE)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
TARGET = 'f24d9244cbe3f649b7885f7ed9b5aa345e734921'


def good_status():
    return dict(backend_runtime_sha=check.BACKEND_SHA,
                release_commit=check.PUBLISHED_SHA,
                release_target_commit=check.PUBLISHED_SHA,
                local_release_commit=check.PUBLISHED_SHA,
                cloudflare_release_commit=check.PUBLISHED_SHA,
                manager_source_sha=check.PUBLISHED_SHA,
                release_ref=check.APPROVED_REF,
                release_auto_fetch=False, release_stale=False,
                release_check_result='ready',manager_running=True,
                backend_process_verified=True,backend_listening=True,
                backend_ready=True,gateway_running=True,backend_ui_skew='backend_older',
                mode='named',cloudflare_url=check.WEB_HOST,
                url_consistency='consistent',public_errors={'cloudflare':''})


def fake_online(monkeypatch,status=None,health=None,build=None):
    monkeypatch.setattr(check,'source_compatible',lambda *args:True)
    monkeypatch.setattr(check.subprocess,'check_output',lambda *args,**kw:json.dumps(status or good_status()))
    monkeypatch.setattr(check,'get_json',lambda url: (health or dict(service='sterling-web',ready=True,release_commit=check.PUBLISHED_SHA))
                        if '__sterling_web_health' in url else (build or dict(sha=check.PUBLISHED_SHA)))


def test_already_deployed_returns_without_restarting_or_rebuilding(monkeypatch):
    requests=[]
    fake_online(monkeypatch)
    old=check.get_json
    def traced(url):
        requests.append(url)
        return old(url)
    monkeypatch.setattr(check,'get_json',traced)
    assert check.already_deployed(check.BACKEND_SHA,TARGET) is True
    assert requests==['http://127.0.0.1:5180/__sterling_web_health',
                      'http://127.0.0.1:5180/sterling-build.json',
                      'https://www.sterlinghq.me/__sterling_web_health',
                      'https://www.sterlinghq.me/sterling-build.json']


@pytest.mark.parametrize('field,value', [
    ('release_commit','b'*40),('cloudflare_release_commit','b'*40),
    ('backend_runtime_sha','b'*40),('manager_source_sha','b'*40),
    ('release_ref','origin/main'),('release_auto_fetch',True),
    ('release_stale',True),('backend_process_verified',False),
    ('backend_ready',False),('gateway_running',False),
    ('release_check_result','blocked'),('backend_ui_skew','unknown'),
    ('url_consistency','inconsistent')
])
def test_stale_mismatched_or_untrusted_status_blocks_noop(monkeypatch,field,value):
    status=good_status();status[field]=value
    fake_online(monkeypatch,status=status)
    assert check.already_deployed(check.BACKEND_SHA,TARGET) is False


@pytest.mark.parametrize('origin,broken',[
 ('health',dict(service='sterling-web',ready=False,release_commit=check.PUBLISHED_SHA)),
 ('health',dict(service='other-web',ready=True,release_commit=check.PUBLISHED_SHA)),
 ('health',dict(service='sterling-web',ready=True,release_commit='c'*40)),
 ('build',dict(sha='c'*40)),
])
def test_health_or_build_mismatch_cannot_claim_deployed(monkeypatch,origin,broken):
    fake_online(monkeypatch,health=broken if origin=='health' else None,
                build=broken if origin=='build' else None)
    assert check.already_deployed(check.BACKEND_SHA,TARGET) is False


def test_unproven_source_aborts_before_network_and_status(monkeypatch):
    monkeypatch.setattr(check,'source_compatible',lambda *args:False)
    monkeypatch.setattr(check,'get_json',lambda url:pytest.fail('network should not be queried'))
    assert check.already_deployed(check.BACKEND_SHA,TARGET) is False


def source_git_sim(*args):
    if args[:2]==('rev-parse','--verify'):
        if args[2].endswith('^{commit}'):
            return check.PUBLISHED_SHA
        return 'blob:'+args[2]
    if args[0]=='cat-file':
        return 'commit'
    if args[0]=='merge-base':
        return check.BACKEND_SHA
    if args[0]=='diff':
        return 'frontend/e2e/mfa-browser-acceptance.spec.ts\nfrontend/playwright.mfa-acceptance.config.ts' if args[-1]=='frontend' else ''
    if args[0]=='hash-object':
        return 'blob:'+check.PUBLISHED_SHA+':'+args[-1]
    raise AssertionError(f'unexpected Git call: {args}')


def test_source_proof_preserves_current_backend_identity(monkeypatch):
    monkeypatch.setattr(check,'git',source_git_sim)
    assert check.source_compatible(check.BACKEND_SHA,TARGET) is True
    assert check.source_compatible('d'*40,TARGET) is False
    assert check.source_compatible(check.BACKEND_SHA,'bad') is False


def test_replaced_release_ref_invalidates_noop(monkeypatch):
    def git(*args):
        if args[:2]==('rev-parse','--verify') and args[2].endswith('^{commit}'):
            return 'd'*40
        return source_git_sim(*args)
    monkeypatch.setattr(check,'git',git)
    assert check.source_compatible(check.BACKEND_SHA,TARGET) is False


def test_new_frontend_runtime_code_invalidates_noop(monkeypatch):
    def git(*args):
        if args[0]=='diff' and args[-1]=='frontend':
            return 'frontend/e2e/mfa-browser-acceptance.spec.ts\nfrontend/media/tv-discovery.js'
        return source_git_sim(*args)
    monkeypatch.setattr(check,'git',git)
    assert check.source_compatible(check.BACKEND_SHA,TARGET) is False


def test_backend_application_delta_in_published_commit_blocks_noop(monkeypatch):
    def git(*args):
        if args[0]=='diff' and 'backend/app' in args and 'frontend/media' not in args:
            return 'backend/app/services/auth/mfa.py'
        return source_git_sim(*args)
    monkeypatch.setattr(check,'git',git)
    assert check.source_compatible(check.BACKEND_SHA,TARGET) is False


def test_modified_installed_gateway_or_media_template_blocks_noop(monkeypatch):
    def git(*args):
        if args[0]=='hash-object':
            return 'different-blob'
        return source_git_sim(*args)
    monkeypatch.setattr(check,'git',git)
    assert check.source_compatible(check.BACKEND_SHA,TARGET) is False


def test_script_noop_precedes_backend_diff_or_restart():
    wrapper=(MODULE.parent/'deploy_presentation.sh').read_text()
    fallback=(MODULE.parent/'deploy_backend_compatible_media.sh').read_text()
    gate=(MODULE.parent/'sterling_stack.py').read_text()
    assert wrapper.index('check_presentation_noop.py') < wrapper.index('mapfile -d')
    assert fallback.index('check_presentation_noop.py') < fallback.index('CURRENT_UI_SHA=')
    assert 'check_presentation_noop.py' in gate
    for forbidden in ('systemctl --user restart sterling-backend', 'git reset --hard',
                      'git clean -fd', 'STERLING_LIVE_EXECUTION=true'):
        assert forbidden not in (MODULE.read_text()+wrapper)
