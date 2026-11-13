from types import SimpleNamespace as NS

import pytest

from app.core.maintenance_release import blockers


def evidence():
    return dict(exposure=NS(open_positions=0, unresolved_intents=0,
                           external=NS(readable=True, accounts=('live-account',),
                                       automation=(), owned_automation=())),
                safe_mode=NS(active=True),
                global_control={'operator_state': 'HALTED', 'initialized': True},
                proof=NS(passed=True, failures=()), backup_sha='a'*40, running_sha='a'*40)


def test_known_external_holdings_do_not_require_liquidation():
    assert blockers(**evidence()) == []


@pytest.mark.parametrize('field,value', [('open_positions', 1), ('open_positions', None),
                                       ('unresolved_intents', 1), ('unresolved_intents', None)])
def test_any_managed_or_unknown_exposure_blocks(field, value):
    data = evidence()
    setattr(data['exposure'], field, value)
    assert blockers(**data)


@pytest.mark.parametrize('field,value', [('readable', False), ('accounts', ()),
                                       ('automation', ('GTT',)), ('owned_automation', ('order',))])
def test_unknown_broker_and_automation_block(field, value):
    data = evidence()
    setattr(data['exposure'].external, field, value)
    assert blockers(**data)


@pytest.mark.parametrize('change', ['safe_off', 'halt_off', 'uninitialized', 'restore_failed',
                                   'restore_contradiction', 'wrong_backup', 'unknown_runtime'])
def test_restart_never_waives_controls_or_rollback(change):
    data = evidence()
    if change == 'safe_off': data['safe_mode'].active = False
    if change == 'halt_off': data['global_control']['operator_state'] = 'RUNNING'
    if change == 'uninitialized': data['global_control']['initialized'] = False
    if change == 'restore_failed': data['proof'].passed = False
    if change == 'restore_contradiction': data['proof'].failures = ('bad checksum',)
    if change == 'wrong_backup': data['backup_sha'] = 'b'*40
    if change == 'unknown_runtime': data['running_sha'] = None
    assert blockers(**data)


def test_broker_free_development_requires_explicit_zero_real_accounts(monkeypatch):
    from app.core.config import settings
    from app.core.maintenance_release import _broker_free_dev_scope

    monkeypatch.setattr(settings, 'environment', 'development')
    monkeypatch.setenv('STERLING_LIVE_EXECUTION', 'false')
    monkeypatch.delenv('STERLING_DEV_BROKER_FREE_MAINTENANCE', raising=False)
    registry = NS(all_accounts=lambda: [NS(is_sim=True)])
    assert _broker_free_dev_scope(registry) is False

    monkeypatch.setenv('STERLING_DEV_BROKER_FREE_MAINTENANCE', 'sandbox-only-v1')
    assert _broker_free_dev_scope(registry) is True
    # Even inactive, expired, or paper-labelled real broker profiles are not
    # synthetic simulation tenants; they MUST keep the restart gate closed.
    for account in (
        NS(is_sim=False, is_active=True, is_paper=False),
        NS(is_sim=False, is_active=False, is_paper=False),
        NS(is_sim=False, is_active=True, is_paper=True),
    ):
        registry = NS(all_accounts=lambda account=account: [NS(is_sim=True), account])
        assert _broker_free_dev_scope(registry) is False

    monkeypatch.setenv('STERLING_LIVE_EXECUTION', 'true')
    assert _broker_free_dev_scope(NS(all_accounts=lambda: [])) is False
    monkeypatch.setenv('STERLING_LIVE_EXECUTION', 'false')
    monkeypatch.setattr(settings, 'environment', 'production')
    assert _broker_free_dev_scope(NS(all_accounts=lambda: [])) is False


def test_broker_free_dev_exception_only_waives_missing_broker_inventory():
    data = evidence()
    data['exposure'].external = NS(readable=False, accounts=(),
                                   automation=(), owned_automation=())
    assert 'Live broker inventory is unknown' in blockers(**data)
    assert blockers(**data, broker_free_development=True) == []

    data['safe_mode'].active = False
    assert 'Existing SAFE_MODE must remain engaged' in blockers(
        **data, broker_free_development=True
    )
    data['safe_mode'].active = True
    data['proof'].passed = False
    assert 'Isolated backup restore proof failed' in blockers(
        **data, broker_free_development=True
    )
    data['proof'].passed = True
    data['exposure'].unresolved_intents = 1
    assert 'Sterling managed exposure is present or unknown' in blockers(
        **data, broker_free_development=True
    )


def test_broker_free_dev_exception_logs_without_broker_secrets(monkeypatch, tmp_path):
    import json
    from app.core.maintenance_release import _audit_broker_free_exception

    monkeypatch.setattr('app.core.state_paths.state_root', lambda: tmp_path)
    p = _audit_broker_free_exception(
        running_sha='a' * 40, backup_sha='a' * 40
    )
    path = tmp_path / 'development_release_overrides.jsonl'
    assert p == str(path)
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(rows) == 1
    assert rows[0]['production_approval'] is False
    assert rows[0]['scope'] == 'development/synthetic-simulation-only'
