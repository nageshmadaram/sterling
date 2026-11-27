from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from app.engines.apex.capture import Frame
from app.engines.apex.scanner import Snapshot
from app.engines.apex.journal import Journal
from app.engines.apex import replay_paths as rp


def fixture(monkeypatch):
    config = {
        "capital_inr": "100000", "stock_tokens": {"STOCK": 10},
        "contracts": [{"token": 12, "symbol": "STOCKCE", "underlying": "STOCK",
                       "exchange": "NFO", "segment": "NFO-OPT", "option_type": "CE",
                       "expiry": "2026-12-29", "strike": "100", "tick": ".05", "lot_size": 1000}],
        "settings": {"session_date": "2026-11-27", "entry_delay_ms": 10,
                     "exit_delay_ms": 10, "horizon_ms": 1000, "max_gap_ms": 200,
                     "trail_distance": "1", "adverse_points": "0",
                     "round_trip_cost_inr": "10", "max_age_ms": 200,
                     "max_exchange_age_ms": 200, "max_friction": "1"},
    }
    m = dict(option_bid_change=D(".2"), underlying_return=D(".002"),
             option_velocity=D("1"), acceleration=D("0"), spread=D(".05"),
             volume_delta=300)
    snap = {k: str(v) if isinstance(v, D) else v for k, v in m.items()}
    event = {"kind": "PAPER_SIGNAL", "token": 12, "signal_sequence": 4,
             "entry_cap": "10.05", "initial_stop": "9.55", "target": "11.05",
             "feature_snapshot": dict(snap, version=1, session="2026-11-27", epoch=1,
                                      receipt_ms=400, underlying="STOCK", option_type="CE",
                                      lot_size=1000)}
    monkeypatch.setattr(rp, "assess", lambda *a, **k: NS(depth=NS(buy_vwap=D("10.05"), sell_vwap=D("10"))))
    monkeypatch.setattr(rp, "pair", lambda c, x, spot, **k: NS(received_ms=x.received_ms))
    monkeypatch.setattr(rp, "features", lambda *a, **k: NS(**m))
    monkeypatch.setattr(rp, "continuation", lambda m, rules=None: True)
    frames = [(Frame(i, 10000+i*100, Snapshot({"instrument_token": 10 if i == 1 else 12}, i*100, 1)), True)
              for i in range(1, 8)]
    return config, event, frames


def test_reconstruct_includes_later_quotes_and_excludes_signal_tick(monkeypatch):
    cfg, event, frames = fixture(monkeypatch)
    path, = rp.reconstruct("run", cfg, [event], frames)
    assert path.identity == "run:4"
    assert path.signal_sequence == 4
    assert [q.time_ms for q in path.quotes] == [500, 600, 700]
    assert all(q.continuation for q in path.quotes)


@pytest.mark.parametrize("flag", [None, False])
def test_unknown_or_rejected_admission_truncates_path(monkeypatch, flag):
    cfg, event, frames = fixture(monkeypatch)
    frames[5] = (frames[5][0], flag)
    path, = rp.reconstruct("run", cfg, [event], frames)
    assert [q.time_ms for q in path.quotes] == [500]


def test_missing_signal_and_bound_fail_closed(monkeypatch):
    cfg, event, frames = fixture(monkeypatch)
    with pytest.raises(ValueError, match="missing originating"):
        rp.reconstruct("run", cfg, [event], frames[:3])
    with pytest.raises(ValueError, match="frame bound"):
        rp.reconstruct("run", cfg, [event], frames, max_frames=5)


def test_feature_mismatch_remains_in_cohort(monkeypatch):
    cfg, event, frames = fixture(monkeypatch)
    event["feature_snapshot"]["volume_delta"] += 1
    path, = rp.reconstruct("run", cfg, [event], frames)
    assert path.quotes == ()


def test_journal_scope_and_terminal_state(monkeypatch, tmp_path):
    cfg, event, frames = fixture(monkeypatch)
    journal = Journal(tmp_path/"apex.db")
    run = journal.create_run("owner", "account", cfg)
    journal.append(run, "owner", "account", [f for f, _ in frames],
                   admission={f.sequence: a for f, a in frames})
    journal.event(run, "owner", "account", "signal", event)
    with pytest.raises(ValueError, match="closed run"):
        rp.journal_paths(journal, run, "owner", "account")
    journal.close(run, "owner", "account")
    with pytest.raises(ValueError):
        rp.journal_paths(journal, run, "wrong", "account")
    path, = rp.journal_paths(journal, run, "owner", "account")
    assert len(path.quotes) == 3


def independent_fixture(monkeypatch):
    cfg, _, frames = fixture(monkeypatch)
    cfg["settings"]["rules"] = dict(min_velocity="0.5", min_underlying_return=".001",
        min_volume_delta=100, max_spread=".1", max_chase_points=".5",
        max_loss_inr="1000", stop_points=".5")
    from app.engines.apex import PricePlan
    monkeypatch.setattr(rp, "assess", lambda *a, **k: NS(
        depth=NS(buy_vwap=D("10.05"), sell_vwap=D("10")),
        capital=D("10050"), friction_points=D(".05")))
    monkeypatch.setattr(rp, "evaluate", lambda *a: NS(
        eligible=True, hypothetical_plan=PricePlan(D("10.05"),D(".05"),D("9.55"))))
    return cfg, frames


def test_independent_cohort_requires_no_original_signals(monkeypatch, tmp_path):
    cfg, frames = independent_fixture(monkeypatch)
    j = Journal(tmp_path/"independent.db")
    run = j.create_run("u","a",cfg)
    j.append(run,"u","a",[f for f,_ in frames],
             admission={f.sequence:a for f,a in frames})
    j.close(run,"u","a")
    assert rp.journal_paths(j,run,"u","a") == ()
    path, = rp.journal_paths(j,run,"u","a",all_opportunities=True)
    assert path.identity == f"{run}:4"
    assert [q.time_ms for q in path.quotes] == [500,600,700]


def test_independent_cohort_emits_once_per_episode(monkeypatch):
    cfg, frames = independent_fixture(monkeypatch)
    original = rp.evaluate
    decisions = iter([True,True,False,True])
    monkeypatch.setattr(rp,"evaluate",lambda *a: original(*a) if next(decisions) else NS(eligible=False))
    paths = rp.reconstruct("run",cfg,None,frames)
    assert [p.identity for p in paths] == ["run:4","run:7"]
    assert [q.time_ms for q in paths[0].quotes] == [500,600,700]
    assert paths[1].quotes == ()


def test_independent_cohort_does_not_infer_unknown_admission(monkeypatch):
    cfg, frames = independent_fixture(monkeypatch)
    frames[3] = (frames[3][0], None)
    assert rp.reconstruct("run",cfg,None,frames) == ()


def test_replay_applies_same_exhaustion_veto_to_later_quotes(monkeypatch):
    from app.engines.apex.entry import continuation
    cfg,event,frames = fixture(monkeypatch)
    cfg["settings"]["rules"] = dict(min_velocity=".5",min_underlying_return=".001",
        min_volume_delta=100,max_spread=".1",max_chase_points=".5",
        max_loss_inr="1000",stop_points=".5",max_deceleration="2")
    original = rp.features
    def features(rows, **kwargs):
        m = original(rows, **kwargs)
        if kwargs["now_ms"] >= 500:
            m.acceleration = D("-3")
        return m
    monkeypatch.setattr(rp,"features",features)
    monkeypatch.setattr(rp,"continuation",continuation)
    path, = rp.reconstruct("run",cfg,[event],frames)
    assert len(path.quotes) == 3
    assert not any(q.continuation for q in path.quotes)


def test_explicit_disconnect_truncates_path_without_sequence_or_epoch_gap(monkeypatch,tmp_path):
    cfg,event,frames = fixture(monkeypatch)
    cfg["capture_boundary_protocol"] = 1
    j = Journal(tmp_path/"boundary.db")
    run = j.create_run("u","a",cfg)
    j.append(run,"u","a",[f for f,_ in frames[:5]],
             admission={f.sequence:a for f,a in frames[:5]})
    j.event(run,"u","a","signal",event)
    with pytest.raises(ValueError):
        j.record_boundary(run,"other","a",5,"feed_disconnected")
    with pytest.raises(ValueError,match="durable frame prefix"):
        j.record_boundary(run,"u","a",4,"feed_disconnected")
    j.record_boundary(run,"u","a",5,"feed_disconnected")
    j.record_boundary(run,"u","a",5,"feed_disconnected")
    j.append(run,"u","a",[f for f,_ in frames[5:]],
             admission={f.sequence:a for f,a in frames[5:]})
    with pytest.raises(ValueError,match="final capture boundary"):
        j.close(run,"u","a")
    j.record_boundary(run,"u","a",7,"worker_stopped")
    j.close(run,"u","a")
    assert j.replay_boundaries(run,"u","a") == ((5,"feed_disconnected"),(7,"worker_stopped"))
    path, = rp.journal_paths(j,run,"u","a")
    assert [q.time_ms for q in path.quotes] == [500]


def test_legacy_boundaries_are_unknown(tmp_path):
    j = Journal(tmp_path/"legacy-boundary.db")
    run = j.create_run("u","a",{"settings":{"session_date":"2026-11-27"}})
    j.close(run,"u","a")
    assert j.replay_boundaries(run,"u","a") is None


def test_missing_spot_pair_preserves_unknown_continuation(monkeypatch):
    cfg,event,frames = fixture(monkeypatch)
    original = rp.pair
    def pair(candidate,x,spot,**kwargs):
        if x.received_ms == 500:
            raise ValueError("missing spot freshness")
        return original(candidate,x,spot,**kwargs)
    monkeypatch.setattr(rp,"pair",pair)
    path, = rp.reconstruct("run",cfg,[event],frames)
    assert [q.continuation for q in path.quotes] == [None,None,None]
    from app.engines.apex.paper import replay, Status
    result = replay(path.plan,token=path.token,epoch=path.epoch,signal_ms=path.signal_ms,
                    quotes=path.quotes,policy=path.policy)
    assert result.status is Status.UNRESOLVED
    assert result.reason == "continuation_unavailable"


def test_runtime_and_independent_replay_share_episode_onset(monkeypatch):
    from datetime import date
    from app.engines.apex import runtime as live
    from app.engines.apex.entry import parse_rules
    from app.engines.apex.risk import Risk
    from app.engines.apex.paper import Result, Status
    cfg, frames = independent_fixture(monkeypatch)
    raw = cfg["settings"]
    c = rp.Contract(12,"STOCKCE","STOCK","NFO","NFO-OPT","CE",
                    date(2026,12,29),D("100"),D(".05"),1000)
    settings = live.Settings(date(2026,11,27),parse_rules(raw["rules"]),
        200,200,200,D("1"),10,10,1000,D("1"),D("0"),D("10"))
    rt = live.Runtime({12:c},cfg["stock_tokens"],settings,Risk(D("100000"),D("100000"),10))
    original = rp.evaluate
    def decision(*args):
        return original(*args) if next(decisions) else NS(eligible=False,reasons=("TEST",))
    decisions = iter([True,True,False,True])
    monkeypatch.setattr(rp,"evaluate",decision)
    paths = rp.reconstruct("run",cfg,None,frames)
    assert [p.signal_sequence for p in paths] == [4,7]
    decisions = iter([True,True,False,True])
    for name in ("assess","pair","features","continuation","evaluate"):
        monkeypatch.setattr(live,name,getattr(rp,name))
    assert rt.risk.admit(99,"OTHER",D("10000"))
    events = []
    for f, admitted in frames:
        events.extend(rt.consume(f,admit_entries=admitted))
        if f.sequence == 4:
            rt.risk.settle(99,Result(Status.NO_FILL,"entry_rejected"))
    # The first onset was rejected by occupied capacity; later ticks in that
    # episode must not retry. The next distinct episode is admissible.
    assert [e["signal_sequence"] for e in events if e["kind"]=="PAPER_SIGNAL"] == [7]
    assert rt.status()["diagnostics"]["PORTFOLIO_REJECTED"] == 1
    assert rt.status()["diagnostics"]["CONTINUOUS_ELIGIBLE_EPISODE"] == 1


def test_configured_replay_path_limit(monkeypatch):
    cfg,event,frames = fixture(monkeypatch)
    cfg["settings"]["max_path"] = 1
    path, = rp.reconstruct("run",cfg,[event],frames)
    assert len(path.quotes) == 1


def test_runtime_does_not_recycle_same_clock_settlement(monkeypatch):
    from datetime import date
    from app.engines.apex import runtime as live
    from app.engines.apex.entry import parse_rules
    from app.engines.apex.risk import Risk
    from app.engines.apex.paper import Execution, Quote, Status
    from app.engines.apex import PricePlan
    cfg, frames = independent_fixture(monkeypatch)
    c = rp.Contract(12,"STOCKCE","STOCK","NFO","NFO-OPT","CE",
                    date(2026,12,29),D("100"),D(".05"),1000)
    s = live.Settings(date(2026,11,27),parse_rules(cfg["settings"]["rules"]),
        200,200,200,D("1"),10,10,1000,D("1"),D("0"),D("10"))
    rt = live.Runtime({12:c},cfg["stock_tokens"],s,Risk(D("100000"),D("100000"),10))
    for name in ("assess","pair","features","continuation","evaluate"):
        monkeypatch.setattr(live,name,getattr(rp,name))
    for f, admitted in frames[:3]:
        rt.consume(f,admit_entries=admitted)
    plan = PricePlan(D("10.05"),D(".05"),D("9.55"))
    ex = Execution(plan,token=99,epoch=1,signal_ms=300,policy=s.policy(1000,plan.entry))
    assert rt.risk.admit(99,"OTHER",D("10060"))
    rt.active[99] = live.ActivePath(ex,3)
    outcome = ex.advance(Quote(99,1,400,D("10.1"),D("10"),True))
    assert outcome.status is Status.NO_FILL
    rt._settle(99,outcome)
    assert rt.last_settlement_ms == 400
    assert rt.consume(frames[3][0],admit_entries=True) == []
    assert rt.status()["diagnostics"]["SETTLEMENT_CLOCK_FENCE"] == 1
    assert rt.status()["signals"] == 0


def test_total_reconstruction_bound_rejects_instead_of_truncating(monkeypatch):
    cfg,event,frames = fixture(monkeypatch)
    with pytest.raises(ValueError,match="total replay quote bound exceeded"):
        rp.reconstruct("run",cfg,[event],frames,max_total_quotes=2)
    path, = rp.reconstruct("run",cfg,[event],frames,max_total_quotes=3)
    assert len(path.quotes)==3
    with pytest.raises(ValueError,match="invalid total replay quote bound"):
        rp.reconstruct("run",cfg,[event],frames,max_total_quotes=True)


def test_exit_only_tail_preserves_existing_paths_and_blocks_new_signals(monkeypatch):
    from dataclasses import replace
    from datetime import date
    from app.engines.apex.capture_window import Window
    from app.engines.apex import runtime as live
    from app.engines.apex.entry import parse_rules
    from app.engines.apex.risk import Risk
    cfg, frames = independent_fixture(monkeypatch)
    window = Window("09:20","09:22",10000,"09:21")
    day = date(2026,11,27)
    cutoff = window.entry_cutoff_ms(day)
    cfg["research_capture_window"] = {"start":"09:20","end":"09:22","max_gap_ms":10000,"entry_end":"09:21"}
    frames = [(replace(f,received_unix_ms=cutoff-500+f.sequence*100),a) for f,a in frames]
    original = rp.evaluate
    decisions = iter([True,False,True,True])
    monkeypatch.setattr(rp,"evaluate",lambda *a: original(*a) if next(decisions) else NS(eligible=False,reasons=("TEST",)))
    path, = rp.reconstruct("run",cfg,None,frames)
    assert path.signal_sequence==4
    assert [q.time_ms for q in path.quotes]==[500,600,700]
    c = rp.Contract(12,"STOCKCE","STOCK","NFO","NFO-OPT","CE",
                    date(2026,12,29),D("100"),D(".05"),1000)
    settings = live.Settings(day,parse_rules(cfg["settings"]["rules"]),
        200,200,200,D("1"),10,10,1000,D("1"),D("0"),D("10"))
    rt = live.Runtime({12:c},cfg["stock_tokens"],settings,Risk(D("100000"),D("100000"),10),capture_window=window)
    decisions = iter([True,False,True,True])
    for name in ("assess","pair","features","continuation","evaluate"):
        monkeypatch.setattr(live,name,getattr(rp,name))
    events = []
    for f,a in frames:
        events.extend(rt.consume(f,admit_entries=a))
    assert [e["signal_sequence"] for e in events if e["kind"]=="PAPER_SIGNAL"]==[4]
    assert len(rt.active[12].quotes)==3
    # With no position, a fresh otherwise eligible observation in the tail
    # cannot create a signal; it is still admitted market data.
    rt2 = live.Runtime({12:c},cfg["stock_tokens"],settings,Risk(D("100000"),D("100000"),10),capture_window=window)
    monkeypatch.setattr(live,"evaluate",original)
    for f,a in frames:
        rt2.consume(replace(f,received_unix_ms=f.received_unix_ms+1000),admit_entries=a)
    assert rt2.signals==0
    assert rt2.status()["diagnostics"]["EXIT_OBSERVATION_ONLY"]==len(frames)-1
