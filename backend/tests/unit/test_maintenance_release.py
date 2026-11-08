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
