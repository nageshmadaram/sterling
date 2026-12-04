from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest

from app.engines.apex.capture import Frame
from app.engines.apex.live_adaptive import LiveAdaptivePreview, configured_policy
from app.engines.apex.scanner import Contract, Snapshot
from app.services import apex_signal_history as store, apex_signals as service

DAY=date(2026,12,4)
CONTRACT=Contract(123,"TEST26DEC100CE","TEST","NFO","NFO-OPT","CE",
                  date(2026,12,29),D("100"),D(".05"),100)
UNIVERSE=NS(contracts=[CONTRACT],stock_tokens={"TEST":456})


def policy(monkeypatch):
    monkeypatch.setenv("STERLING_APEX_ADAPTIVE_PREVIEW","1")
    monkeypatch.setenv("STERLING_APEX_PREVIEW_RISK_RUPEES","5000")
    monkeypatch.setenv("STERLING_APEX_PREVIEW_COST_POINTS",".15")
    return configured_policy()


def fixture_engine(monkeypatch,tmp_path):
    monkeypatch.setenv("STERLING_STATE_ROOT",str(tmp_path))
    scope=service.scope_key("user","account")
    shadow=service._preview_scope(scope)
    assert shadow!=scope
    e=LiveAdaptivePreview(UNIVERSE,DAY,policy=policy(monkeypatch),
          on_signal=lambda row:store.record(scope,DAY,row),
          on_progress=lambda sid,row:store.record_progress(scope,DAY,sid,row),
          on_preview_signal=lambda row:store.record(shadow,DAY,row),
          on_preview_progress=lambda sid,row:store.record_progress(shadow,DAY,sid,row))
    return e,scope,shadow


def tick_pair(e,i,bid,base_ms=1000000):
    t=base_ms+i*1000
    stock={"instrument_token":456,"mode":"full","tradable":True,
           "exchange_timestamp":t//1000,"last_price":str(D("100")+D(".02")*i)}
    option={"instrument_token":123,"mode":"full","tradable":True,
            "exchange_timestamp":t//1000,"volume_traded":1000+i*100,
            "last_price":str(bid),"depth":{"buy":[{"price":str(bid),"quantity":100}],
                            "sell":[{"price":str(bid+D(".05")),"quantity":100}]}}
    e.consume(Frame(2*i+1,t,Snapshot(stock,t,2)),now_ms=t,connected=True,epoch=2)
    e.consume(Frame(2*i+2,t+1,Snapshot(option,t+1,2)),now_ms=t+1,connected=True,epoch=2)
    return t+1


def warm(e):
    for i in range(20):
        tick_pair(e,i,D("20"))
    tick_pair(e,20,D("21.40"))
    return tick_pair(e,21,D("21.50"))


def test_preview_is_opt_in_and_requires_explicit_research_parameters(monkeypatch):
    monkeypatch.delenv("STERLING_APEX_ADAPTIVE_PREVIEW",raising=False)
    assert configured_policy() is None
    monkeypatch.setenv("STERLING_APEX_ADAPTIVE_PREVIEW","1")
    monkeypatch.delenv("STERLING_APEX_PREVIEW_RISK_RUPEES",raising=False)
    with pytest.raises(ValueError):
        configured_policy()
    p=policy(monkeypatch)
    assert p.entry_delay_ms==1000 and p.minimum_movement_to_risk==D(".50")
    assert p.profit_mode=="net_floor" and p.minimum_stop_points==2


def test_live_preview_persists_separate_admission_and_terminal_quote_evidence(monkeypatch,tmp_path):
    e,scope,shadow=fixture_engine(monkeypatch,tmp_path)
    now=warm(e)
    live=e.snapshot(now,True)["adaptive_preview"]["active"]
    assert len(live)==1
    row=live[0]
    assert D(row["entry"])==D("21.55")
    assert D(row["entry"])-D(row["stop"])>1
    assert D(row["target"])==D("22.70")
    assert row["execution"]=="NOT_MODELED"
    rows,total=store.read(shadow,DAY)
    assert total==1 and rows[0]["signal_id"]==row["signal_id"]
    assert all(r.get("signal_policy")!="APEX_C5_PREVIEW_V1" for r in store.read(scope,DAY)[0])
    tick_pair(e,22,D("22.70"))
    end=tick_pair(e,23,D("22.50"))
    assert not e.snapshot(end,True)["adaptive_preview"]["active"]
    rows,total=store.read(shadow,DAY)
    assert total==1 and rows[0]["outcome_state"]=="TRAIL_OBSERVED"
    assert D(rows[0]["net_points"])==D(".80")
    assert D(rows[0]["exit_reference"])==D("22.50")
    assert rows[0]["target_reached"]==1
    assert e.shadow_results=={}
    monkeypatch.setattr(service,"_history_scope",lambda owner:scope if owner=="user" else None)
    assert service.adaptive_history("user",DAY)["total"]==1
    assert service.adaptive_history("other",DAY)["signals"]==[]


def test_disconnect_persists_censor_without_exit_or_net_points(monkeypatch,tmp_path):
    e,scope,shadow=fixture_engine(monkeypatch,tmp_path)
    now=warm(e)
    assert e.snapshot(now,True)["adaptive_preview"]["active"]
    e.sync_stream(False,2)
    row=store.read(shadow,DAY)[0][0]
    assert row["outcome_state"]=="COVERAGE_INTERRUPTED"
    assert "exit_reference" not in row and "net_points" not in row
    assert not e.snapshot(now,False)["adaptive_preview"]["active"]


def test_execution_plan_uses_real_scanner_admission_and_revokes_on_disconnect(monkeypatch,tmp_path):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from app.engines.apex.execution_admission import EntryLimits, prepare_entry
    e,scope,shadow=fixture_engine(monkeypatch,tmp_path)
    base=int(datetime(2026,12,4,10,0,tzinfo=ZoneInfo("Asia/Kolkata")).timestamp()*1000)
    for i in range(20):
        tick_pair(e,i,D("20"),base)
    tick_pair(e,20,D("21.40"),base)
    now=tick_pair(e,21,D("21.50"),base)
    live=e.snapshot(now,True)["adaptive_preview"]["active"]
    assert len(live)==1
    sid=live[0]["signal_id"]
    assert store.read(shadow,DAY)[0][0]["signal_id"]==sid
    kwargs=dict(signal_id=sid,now_ms=now,connected=True,epoch=2,
                market_phase="continuous",
                limits=EntryLimits(D("250"),D("2500"),D(".15"),D(".20")))
    plan=prepare_entry(e,**kwargs)
    assert plan.quantity==CONTRACT.lot_size
    assert plan.limit_price==D("21.55")
    assert plan.initial_stop==D("19.55")
    assert plan.target==D("22.70")
    e.sync_stream(False,2)
    with pytest.raises(ValueError):
        prepare_entry(e,**kwargs)
