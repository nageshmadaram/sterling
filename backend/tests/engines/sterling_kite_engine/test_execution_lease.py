"""Cross-PROCESS execution ownership.

The in-process guards these leases back up are correct on one event loop, so a
threaded test cannot fail in the way that matters. These use real processes
against one SQLite file: that is the arrangement a second engine worker, a
restart overlapping its predecessor, or an operator script actually creates.

Broker protocol fixtures test safety; these are not market-performance data.
"""
import multiprocessing as mp
import time

import pytest

from app.services import db
from app.services.kite_engine import execution_lease as lease
from app.services.kite_engine import monitor, order_journal as journal, positions, state


@pytest.fixture(autouse=True)
def isolated_leases():
    db.init()
    lease.clear_for_tests()
    journal.clear_for_tests('u')
    monitor._exiting.clear()
    yield
    lease.clear_for_tests()
    journal.clear_for_tests('u')
    monitor._exiting.clear()


KEY = dict(account_id='account', uid='u', symbol='OPT')


# Module level so a forked child can run it.
def _try_acquire(_n):
    return lease.acquire(lease.EXIT, **KEY) is not None


def _try_claim(_n):
    return monitor._exiting.claim(('u', 'OPT'), account_id='account')


def _try_project(args):
    intent_key, version = args
    return journal.mark_projected(intent_key, version)


def _race(fn, arg, workers=8):
    ctx = mp.get_context('fork')
    with ctx.Pool(workers) as pool:
        return list(pool.map(fn, [arg] * workers if not isinstance(arg, list) else arg))


def test_only_one_process_takes_the_exit_lease():
    assert sum(_race(_try_acquire, 0)) == 1


def test_only_one_process_claims_an_exit_for_a_live_position():
    """``_exiting`` used to be a plain set, so every process passed its own check
    and every process placed a SELL."""
    assert sum(_race(_try_claim, 0)) == 1


def test_a_second_process_is_refused_while_the_holder_is_alive():
    assert lease.acquire(lease.EXIT, **KEY) is not None
    assert sum(_race(_try_acquire, 0)) == 0
    assert lease.holder(lease.EXIT, **KEY) is not None


def _leave_short_lease():
    assert lease.acquire(lease.EXIT, ttl_s=0.05, **KEY)


def test_a_lease_left_behind_by_a_dead_process_can_be_taken_over():
    child = mp.get_context("fork").Process(target=_leave_short_lease)
    child.start()
    child.join(10)
    assert child.exitcode == 0
    time.sleep(0.1)
    assert lease.holder(lease.EXIT, **KEY) is None
    assert sum(_race(_try_acquire, 0)) == 1


def test_a_lease_is_released_only_by_the_process_that_holds_it():
    owner = lease.acquire(lease.EXIT, **KEY)
    assert not lease.release(lease.EXIT, owner='someone-else', **KEY)
    assert lease.holder(lease.EXIT, **KEY) is not None
    assert lease.release(lease.EXIT, owner=owner, **KEY)
    assert lease.holder(lease.EXIT, **KEY) is None


@pytest.mark.parametrize("first,second", [(lease.EXIT, lease.PROTECTION), (lease.PROTECTION, lease.EXIT)])
def test_exit_and_protection_are_mutually_exclusive(first, second):
    owner = lease.acquire(first, **KEY)
    assert owner is not None
    assert lease.acquire(second, **KEY) is None
    assert lease.release(first, owner=owner, **KEY)
    assert lease.acquire(second, **KEY) is not None


def test_dropping_the_claim_frees_it_for_another_process():
    assert monitor._exiting.claim(('u', 'OPT'), account_id='account')
    assert sum(_race(_try_acquire, 0)) == 0
    monitor._exiting.discard(('u', 'OPT'))
    assert sum(_race(_try_acquire, 0)) == 1


def test_a_paper_position_needs_no_database_to_exit():
    """Simulation must not depend on the lease store."""
    assert monitor._exiting.claim(('u', 'PAPER'), account_id='')
    assert not monitor._exiting.claim(('u', 'PAPER'), account_id='')
    assert lease.holder(lease.EXIT, account_id='', uid='u', symbol='PAPER') is None


def test_a_live_exit_is_blocked_when_ownership_cannot_be_established(monkeypatch):
    """Degrading to single-process safety on a live position is how two workers
    both sell. Refusing the exit is the recoverable direction."""
    monkeypatch.setattr(lease, "acquire",
                        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("store down")))
    assert not monitor._exiting.claim(('u', 'OPT'), account_id='account')
    assert any('exit ownership cannot be established' in e.message
               for e in state.activity('u'))


def test_a_stale_projection_cannot_overwrite_a_newer_one():
    """Two processes holding different snapshots of one intent: only the one whose
    version still matches may acknowledge it."""
    intent = journal.reserve(uid='u', account_id='account', strategy_id='sterling-kite',
        generation_id='v1', signal_id='s', exchange='NFO', symbol='OPT', side='BUY',
        quantity=100, payload={})
    assert journal.claim_submission(intent.intent_key)
    journal.transition(intent.intent_key, 'SUBMITTED', order_id='O1')
    journal.observe_order(intent.intent_key, status='OPEN', order_id='O1',
                          filled_quantity=40, average_price=120)
    stale = journal.find(uid='u', account_id='account', order_id='O1').projection_version
    journal.observe_order(intent.intent_key, status='COMPLETE', order_id='O1',
                          filled_quantity=100, average_price=121)
    fresh = journal.find(uid='u', account_id='account', order_id='O1').projection_version
    assert stale != fresh
    results = _race(_try_project, [(intent.intent_key, stale)] * 4
                    + [(intent.intent_key, fresh)] * 4)
    assert sum(results) == 1
    assert not journal.find(uid='u', account_id='account', order_id='O1').projection_pending


# ── an unreadable registry is not an empty one (P0-4) ────────────────────────

def test_a_corrupt_registry_never_reports_an_empty_account():
    """Empty is a positive claim — "you hold nothing". Acting on it leaves every
    live position unguarded and frees the auto-open guards to re-enter."""
    from app.services.kite_engine import service
    db.set_config("kite_engine_positions_u", "{ this is not json")
    positions.reset("u")
    with pytest.raises(positions.RegistryUnreadable):
        positions.open_positions("u")
    assert positions.unreadable_reason("u")
    assert service.autoexec_preflight("u")[0].startswith("Position registry unreadable")


def test_one_corrupt_account_does_not_halt_every_other_one():
    """Scoped, not global: a second user's engine must keep running."""
    from app.services import live_safety
    db.set_config("kite_engine_positions_u", "{ this is not json")
    positions.reset("u")
    with pytest.raises(positions.RegistryUnreadable):
        positions._load("u")
    assert not live_safety.kill_switch_state()["enabled"]
    assert positions.open_positions("other-user") == []


def test_an_unreadable_registry_is_never_overwritten_by_what_is_in_memory():
    """The corrupt blob is the only copy of positions we cannot currently see."""
    db.set_config("kite_engine_positions_u", "{ this is not json")
    positions.reset("u")
    with pytest.raises(positions.RegistryUnreadable):
        positions._load("u")
    positions._persist("u")
    assert db.get_config("kite_engine_positions_u") == "{ this is not json"
    with pytest.raises(positions.RegistryUnreadable):
        positions.persist_strict("u")


def test_expired_owner_cannot_renew_after_takeover(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(lease.time, "time", lambda: clock[0])
    old = lease.acquire(lease.EXIT, ttl_s=1, **KEY)
    clock[0] += 2
    monkeypatch.setattr(lease, "_owner_provably_dead", lambda token: token == old)
    new = lease.acquire(lease.EXIT, **KEY)
    assert new and new != old
    assert not lease.renew(lease.EXIT, owner=old, **KEY)
    assert lease.renew(lease.EXIT, owner=new, **KEY)
    assert not lease.release(lease.EXIT, owner=old, **KEY)


def test_expired_owner_cannot_renew_even_without_takeover(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(lease.time, "time", lambda: clock[0])
    owner = lease.acquire(lease.PROTECTION, ttl_s=1, **KEY)
    clock[0] += 2
    assert not lease.renew(lease.PROTECTION, owner=owner, **KEY)


def test_stale_registry_write_cannot_overwrite_newer_position():
    import json
    uid = "registry-cas"
    positions.reset(uid)
    p = positions.register(positions.OpenPosition(uid=uid, symbol="OPT", exchange="NFO",
                                                   qty=100, account_id="account"))
    key = f"kite_engine_positions_{uid}"
    saved = json.loads(db.get_config_strict(key))
    saved[0]["qty"] = 60
    newer = json.dumps(saved)
    db.set_config_strict(key, newer)
    p.qty = 80
    with pytest.raises(positions.RegistryUnreadable):
        positions.persist_strict(uid)
    assert db.get_config_strict(key) == newer
    positions._persist(uid)
    assert db.get_config_strict(key) == newer
    with pytest.raises(positions.RegistryUnreadable):
        positions.get(uid, "OPT")
    positions.reset(uid)
    assert positions.get(uid, "OPT").qty == 60


def test_preflight_refuses_stale_registry_even_without_local_write():
    import json
    from app.services.kite_engine import service
    uid = "registry-preflight"
    positions.reset(uid)
    positions.register(positions.OpenPosition(uid=uid, symbol="OPT", exchange="NFO",
                                              qty=100, account_id="account"))
    key = f"kite_engine_positions_{uid}"
    saved = json.loads(db.get_config_strict(key))
    saved[0]["protection_pending"] = True
    db.set_config_strict(key, json.dumps(saved))
    assert service.autoexec_preflight(uid)[0].startswith("Position registry unreadable")
    positions.reset(uid)


def test_registry_revision_rejects_value_aba():
    import json
    uid = "registry-aba"
    positions.reset(uid)
    p = positions.register(positions.OpenPosition(uid=uid, symbol="OPT", exchange="NFO",
                                                   qty=100, account_id="account"))
    key = f"kite_engine_positions_{uid}"
    original = db.get_config_strict(key)
    changed = json.loads(original)
    changed[0]["qty"] = 60
    db.set_config_strict(key, json.dumps(changed))
    db.set_config_strict(key, original)
    p.qty = 80
    with pytest.raises(positions.RegistryUnreadable):
        positions.persist_strict(uid)
    assert db.get_config_strict(key) == original
    positions.reset(uid)


def test_registry_revision_survives_delete_and_reinsert():
    uid = "registry-delete-aba"
    positions.reset(uid)
    positions.register(positions.OpenPosition(uid=uid, symbol="OPT", exchange="NFO",
                                              qty=100, account_id="account"))
    key = f"kite_engine_positions_{uid}"
    original = db.get_config_strict(key)
    with db._conn() as conn:
        conn.execute("DELETE FROM system_config WHERE key=?", (key,))
    db.set_config_strict(key, original)
    with pytest.raises(positions.RegistryUnreadable):
        positions.verify_current(uid)
    positions.reset(uid)


def test_registry_own_writes_advance_baseline_and_restart_loads_current():
    uid = "registry-revision-own"
    positions.reset(uid)
    p = positions.register(positions.OpenPosition(uid=uid, symbol="OPT", exchange="NFO",
                                                   qty=100, account_id="account"))
    before = positions._registry_base[uid][1]
    p.qty = 60
    positions.persist_strict(uid)
    assert positions._registry_base[uid][1] > before
    positions.verify_current(uid)
    positions.reset(uid)
    assert positions.get(uid, "OPT").qty == 60
    positions.verify_current(uid)
    positions.reset(uid)


def test_registry_direct_update_advances_revision():
    uid = "registry-direct-update"
    positions.reset(uid)
    positions.register(positions.OpenPosition(uid=uid, symbol="OPT", exchange="NFO",
                                              qty=100, account_id="account"))
    key = f"kite_engine_positions_{uid}"
    with db._conn() as conn:
        conn.execute("UPDATE system_config SET value=value WHERE key=?", (key,))
    with pytest.raises(positions.RegistryUnreadable):
        positions.verify_current(uid)
    positions.reset(uid)


def test_expired_living_owner_blocks_both_scopes(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(lease.time, "time", lambda: clock[0])
    owner = lease.acquire(lease.PROTECTION, ttl_s=1, **KEY)
    clock[0] += 2
    assert lease.holder(lease.PROTECTION, **KEY).owner == owner
    assert lease.acquire(lease.EXIT, **KEY) is None
    assert lease.acquire(lease.PROTECTION, **KEY) is None
    assert lease.release(lease.PROTECTION, owner=owner, **KEY)
    assert lease.acquire(lease.EXIT, **KEY)


def test_unknown_remote_owner_never_reclaimed_by_expiry(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(lease.time, "time", lambda: clock[0])
    monkeypatch.setattr(lease, "_owner", lambda: "unverified-other-host:123:nonce")
    assert lease.acquire(lease.EXIT, ttl_s=1, **KEY)
    clock[0] += 2
    assert lease.acquire(lease.PROTECTION, **KEY) is None
    assert lease.acquire(lease.EXIT, **KEY) is None


def test_cross_scope_contention_has_exactly_one_winner():
    results = _race(_try_scope, [lease.EXIT, lease.PROTECTION] * 4)
    assert sum(results) == 1


def _try_scope(scope):
    return lease.acquire(scope, **KEY) is not None
