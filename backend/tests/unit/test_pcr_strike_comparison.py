from copy import deepcopy
from dataclasses import replace
from datetime import datetime
import pytest

from app.engines.pcr.strike_comparison import Rules, compare
from app.engines.pcr.sampled_replay import ReplayError

T=int(datetime.fromisoformat("2026-11-17T10:00:00+05:30").timestamp()*1000)
EXP="2026-11-26"
END=int(datetime.fromisoformat(EXP+"T15:30:00+05:30").timestamp()*1000)
R=Rules(1,10,50,2000,2,0,END,T+60000,2000,4000,-4000,0)


def sample():
    rows=[]
    for i,k in enumerate([95,100,105]):
        row={"strike":k}
        for j,side in enumerate(("call","put")):
            bid=8.0
            row.update({side+"_symbol":f"{k}-{side}",side+"_token":i*2+j+1,
                        side+"_units":50,side+"_asof_ms":T,side+"_price":8.1,
                        side+"_bid":bid,side+"_ask":8.2,side+"_tick_size":.05,
                        side+"_depth":{"buy":[{"price":bid,"quantity":50,"orders":1}],
                                       "sell":[{"price":8.2,"quantity":50,"orders":1}]}})
        rows.append(row)
    chain={"kind":"chain","provider":"kite","quote_evidence_version":1,
           "underlying":"NIFTY","exchange":"NFO","asof_ms":T,"spot":99,"spot_asof_ms":T,
           "expiries":[{"expiry":EXP,"rows":rows}]}
    curve={"kind":"curve","source":"authenticated_broker_master_and_quotes",
           "underlying":"NIFTY","exchange":"NFO","asof_ms":T,
           "spot":{"price":99,"asof_ms":T},
           "contracts":[{"contract":"FUT","expiry":EXP,"price":100,"asof_ms":T,"oi":100}]}
    return chain,curve


def run(data=None,mode="call",rules=R):
    return compare(*(sample() if data is None else data),expiry=EXP,mode=mode,
                   rules=rules,session_allowed=lambda t,e:True)


@pytest.mark.parametrize("mode",["call","put","dual"])
def test_all_strikes_and_explicit_scenario_economics(mode):
    r=run(mode=mode)
    assert r["returned_strikes"]==3 and r["candidate_count"]==3,r
    assert r["qualified"] is False and not r["verified_forward"]
    assert r["aligned_context"]["basis"]==1
    assert r["market_context"]["breadth"] is None
    assert all(row["quantity"]==50 for row in r["rows"])
    row=r["rows"][1]
    assert row["entry_debit"]==(820 if mode=="dual" else 410)
    assert row["full_loss_reference"]==row["entry_debit"]+10
    assert len(row["legs"])==(2 if mode=="dual" else 1)
    assert len(row["scenarios"])==(3 if mode=="dual" else 2)
    assert row["scenario_return_on_debit"]==pytest.approx(row["planning_worst_net_pnl"]/row["full_loss_reference"])
    assert row["legs"][0]["iv"]["iv_mid"]>0
    assert not r["atomic_fill_assumed"]


def test_rejected_strikes_are_not_omitted_and_budget_is_enforced():
    chain,curve=sample()
    chain["expiries"][0]["rows"][0]["call_depth"]=None
    r=run((chain,curve),rules=replace(R,loss_budget=420))
    assert r["returned_strikes"]==3
    assert r["rows"][0]["status"]=="wait" and r["rows"][0]["reason"]
    assert r["candidate_count"]==2
    assert r["rows"][1]["entry_debit_cap"]==410
    assert r["rows"][1]["max_single_leg_price"]==8.2
    r=run((chain,curve),rules=replace(R,loss_budget=419))
    assert r["candidate_count"]==0


@pytest.mark.parametrize("mutation",[
    lambda c:c.update(underlying="OTHER"),
    lambda c:c.update(exchange="BFO"),
    lambda c:c["contracts"][0].update(expiry="2026-12-31"),
    lambda c:c["contracts"][0].update(asof_ms=T+2001),
    lambda c:c.update(spot=None),
])
def test_unaligned_curve_is_rejected(mutation):
    chain,curve=sample()
    mutation(curve)
    with pytest.raises(ReplayError):
        run((chain,curve))


def test_deterministic_alignment_and_rank_independent_of_strike_input_order():
    chain,curve=sample()
    rows=chain["expiries"][0]["rows"]
    rows[0]["call_asof_ms"]=T+1500
    rows[1]["call_asof_ms"]=T+2500
    a=run((chain,curve))
    rows.reverse()
    b=run((chain,curve))
    assert a==b
    assert a["decision_source_ms"]==T+1500
    assert a["rows"][1]["status"]=="wait"


def test_duplicate_contract_identity_is_rejected():
    chain,curve=sample()
    rows=chain["expiries"][0]["rows"]
    rows[1]["call_token"]=rows[0]["call_token"]
    with pytest.raises(ReplayError,match="Duplicate"):
        run((chain,curve))


def test_no_arbitrage_iv_failure_and_unequal_pair_quantity_remain_wait():
    chain,curve=sample()
    row=chain["expiries"][0]["rows"][0]
    row["put_units"]=25
    row=chain["expiries"][0]["rows"][1]
    row.update(call_bid=110,call_ask=111,
               call_depth={"buy":[{"price":110,"quantity":50,"orders":1}],
                           "sell":[{"price":111,"quantity":50,"orders":1}]})
    r=run((chain,curve),mode="dual")
    assert [x["status"] for x in r["rows"]]==["wait","wait","candidate"]


def continuation_frames():
    chain,curve=sample()
    frames=[]
    for i in range(3):
        c=deepcopy(chain)
        t=T-(2-i)*1000
        c.update(asof_ms=t,spot_asof_ms=t,spot=97+i)
        for row in c["expiries"][0]["rows"]:
            for side in ("call","put"):
                row[side+"_asof_ms"]=t
                row[side+"_oi"]=100+i*10 if side=="put" else 100-i*10
                row[side+"_price"]=8+i if side=="call" else 8-i
        frames.append(c)
    return frames,curve


def test_continuation_selection_preserves_atm_and_requires_contract_confirmation():
    from app.engines.pcr.continuation_selection import select
    frames,curve=continuation_frames()
    # Non-ATM strike has good scenario economics but no premium confirmation.
    frames[-1]["expiries"][0]["rows"][2]["call_price"]=8
    r=select(frames,curve,expiry=EXP,rules=R,min_spot_bps=10,min_imbalance=.1,
             session_allowed=lambda t,e:True)
    assert r["atm_baseline"]["strike"]==100
    assert r["atm_baseline"]["challenger_candidate"]
    assert r["comparison"]["candidate_count"]==3
    assert 105 not in r["eligible_ranked_strikes"]
    assert r["rows"][-1]["economic_status"]=="candidate"
    assert r["rows"][-1]["premium_confirmation"] is False
    assert r["selected_strike"] in (95,100)
    assert r["qualified"] is False


def test_failed_original_gate_cannot_be_rescued_by_economics():
    from app.engines.pcr.continuation_selection import select
    frames,curve=continuation_frames()
    for row in frames[-1]["expiries"][0]["rows"]:
        row["put_oi"]=110
        row["call_oi"]=90
    r=select(frames,curve,expiry=EXP,rules=R,min_spot_bps=10,min_imbalance=.1,
             session_allowed=lambda t,e:True)
    assert r["status"]=="wait" and r["selected_strike"] is None
    assert r["comparison"] is None and r["eligible_ranked_strikes"]==[]


def lifecycle_sample(bids=(8,10),*,spot=102):
    from app.engines.pcr.opportunity_lifecycle import ExitRules
    frames,curve=continuation_frames()
    later=[]
    for i,bid in enumerate(bids,1):
        f=deepcopy(frames[-1])
        t=T+i*1000
        f.update(asof_ms=t,spot_asof_ms=t,spot=spot)
        for row in f["expiries"][0]["rows"]:
            row.update(call_asof_ms=t,call_price=bid,call_bid=bid,call_ask=round(bid+.2,2),
                       call_depth={"buy":[{"price":bid,"quantity":50,"orders":1}],
                                   "sell":[{"price":round(bid+.2,2),"quantity":50,"orders":1}]})
        later.append(f)
    return frames,curve,later,ExitRules(1000,5000,10000,10000,100,100,50,"target",True)


def run_lifecycle(data=None,**overrides):
    from app.engines.pcr.opportunity_lifecycle import lifecycle
    frames,curve,later,r=lifecycle_sample() if data is None else data
    args=dict(expiry=EXP,rules=R,exit_rules=r,min_spot_bps=10,min_imbalance=.1,
              session_allowed=lambda t,e:True)
    args.update(overrides)
    return lifecycle(frames,curve,later,**args)


def test_lifecycle_entry_and_target_use_later_quotes_not_actual_fills():
    out=run_lifecycle()
    assert out["sampled_state"]=="sampled_closed",out
    assert out["entry_ms"]==T+1000 and out["exit_ms"]==T+2000
    assert out["sampled_net_pnl"]==80
    assert out["actual_net_pnl"] is None and not out["live_entry_authorized"]
    assert out["card"]["entry_reference"]==8.2 and out["card"]["entry_vwap"]==8.2
    assert out["card"]["target_reference"]==9.4


def test_lifecycle_cap_breach_is_terminal_no_chase():
    out=run_lifecycle(lifecycle_sample((100,8,10)))
    assert out["setup_state"]=="MISSED" and out["entry_ms"] is None
    assert out["sampled_net_pnl"] is None


def test_lifecycle_gap_and_terminal_mark_never_become_realized_pnl():
    data=lifecycle_sample((8,8.5))
    out=run_lifecycle(data)
    assert out["sampled_state"]=="incomplete"
    assert out["sampled_net_pnl"] is None and out["last_mark_net_pnl"]==5
    for row in data[2][-1]["expiries"][0]["rows"]:
        row["call_depth"]=None
    out=run_lifecycle(data)
    assert out["sampled_state"]=="incomplete" and out["sampled_net_pnl"] is None


def test_lifecycle_trailing_uses_observed_peak_and_exit_not_guaranteed_stop():
    data=lifecycle_sample((8,12,10))
    out=run_lifecycle(data,exit_rules=replace(data[-1],exit_mode="trailing"))
    assert out["reason"]=="observed_trailing_exit"
    assert out["mfe_rupees"]==180 and out["sampled_net_pnl"]==80
    assert out["card"]["trail_reference"]==11


def test_lifecycle_structure_failure_prevents_entry_and_closes_later():
    data=lifecycle_sample(spot=90)
    assert run_lifecycle(data)["setup_state"]=="INVALIDATED"
    data=lifecycle_sample((8,8))
    data[2][-1]["spot"]=90
    out=run_lifecycle(data)
    assert out["reason"]=="observed_structure_failure" and out["sampled_net_pnl"]==-20


def test_lifecycle_future_observations_never_change_frozen_decision():
    first=run_lifecycle()
    other=run_lifecycle(lifecycle_sample((100,8,10)))
    assert first["decision"]==other["decision"]
    assert first["card"]["max_entry"]==other["card"]["max_entry"]


def parity_chain(chain):
    for row in chain["expiries"][0]["rows"]:
        k=row["strike"]
        for side in ("call","put"):
            bid=(8+max(100-k,0)) if side=="call" else (8+max(k-100,0))
            ask=bid+.2
            row.update({side+"_bid":bid,side+"_ask":ask,
                        side+"_depth":{"buy":[{"price":bid,"quantity":50,"orders":1}],
                                       "sell":[{"price":ask,"quantity":50,"orders":1}]}})
    return chain


def test_explicit_parity_method_keeps_forward_provenance_separate():
    chain,_=sample()
    parity_chain(chain)
    result=compare(chain,None,expiry=EXP,mode="call",rules=R,
                   session_allowed=lambda t,e:True,forward_method="parity")
    aligned=result["aligned_context"]
    assert aligned["forward_method"]=="conditional_put_call_parity"
    assert aligned["forward_proxy"]==pytest.approx(100)
    assert aligned["forward_low"]==pytest.approx(99.8)
    assert aligned["forward_high"]==pytest.approx(100.2)
    assert aligned["parity_strikes"]==[100,95,105]
    assert "future" not in aligned and not result["verified_forward"]
    assert result["candidate_count"]==3


@pytest.mark.parametrize("mutate",[
    lambda c:c["expiries"][0]["rows"][0].update(call_bid=50,call_ask=51),
    lambda c:c["expiries"][0]["rows"][0].update(call_asof_ms=T-3000),
    lambda c:c["expiries"][0]["rows"][0].update(call_token=c["expiries"][0]["rows"][1]["call_token"]),
])
def test_parity_refuses_inconsistent_stale_or_duplicate_inputs(mutate):
    chain,_=sample()
    parity_chain(chain)
    mutate(chain)
    with pytest.raises(ReplayError):
        compare(chain,None,expiry=EXP,mode="call",rules=R,
                session_allowed=lambda t,e:True,forward_method="parity")


def test_foreground_parity_candidate_uses_same_continuation_gate():
    from app.services.pcr_foreground_monitor import evaluate
    frames,_=continuation_frames()
    parity_chain(frames[-1])
    args=dict(expiry=EXP,rules=R,now=T+100,min_spot_bps=10,min_imbalance=.1,
              session_allowed=lambda t,e:True,forward_method="parity")
    result=evaluate(frames,None,**args)
    assert result["status"]=="candidate",result
    assert result["card"]["forward_method"]=="parity"
    assert result["card"]["forward_proxy"]==pytest.approx(100)
    assert result["card"]["forward_low"]<result["card"]["forward_high"]
    frames[-1]["spot"]=frames[-2]["spot"]
    result=evaluate(frames,None,**args)
    assert result["status"]=="wait" and result["card"] is None


@pytest.mark.parametrize("mode,spots,low,high,vwap,regime",[
    ("context_continuation",(98,100,102),99,101,100,"trend_up"),
    ("breakout",(98,100,102),99,101,100,"trend_up"),
    ("reversal",(100,98,100),99,101,99,"range"),
])
def test_foreground_contextual_hypotheses_keep_gates_and_atm_cap(mode,spots,low,high,vwap,regime):
    from app.engines.pcr.intraday_research import MarketContext,Rules as ContextRules
    from app.services.pcr_foreground_monitor import evaluate
    frames,curve=continuation_frames()
    for f,spot in zip(frames,spots):
        f.update(underlying="AXISBANK",spot=spot)
    curve.update(underlying="AXISBANK")
    m=MarketContext("kite","AXISBANK","NFO",T,T-60000,low,high,vwap,2,.7,regime,"a"*64)
    args=dict(expiry=EXP,rules=R,now=T+100,min_spot_bps=10,min_imbalance=.1,
              session_allowed=lambda t,e:True,mode=mode,context_rules=ContextRules(10,.1,1.5,.6,.1,30000,0))
    result=evaluate(frames,curve,market_context=m,**args)
    assert result["status"]=="candidate",result
    assert result["card"]["strike"]==100 and result["card"]["side"]=="call"
    assert result["card"]["context_source_id"]==m.source_id and result["card"]["mode"]==mode
    assert result["card"]["entry_reference"]<=result["card"]["max_entry"]
    for bad in (None,replace(m,asof_ms=T+1),replace(m,relative_volume=1)):
        result=evaluate(frames,curve,market_context=bad,**args)
        assert result["status"]=="wait" and result["card"] is None
    result=evaluate(frames,curve,market_context=m,**{**args,"rules":replace(R,loss_budget=419)})
    assert result["status"]=="wait" and result["card"] is None


@pytest.mark.asyncio
async def test_exact_chain_replay_uses_archived_receipts_and_later_quotes(tmp_path,monkeypatch):
    import sqlite3
    import json
    import hashlib
    from app.services import db, pcr_exact_replay as exact
    path = tmp_path/"exact.db"
    monkeypatch.setattr(db,"_DB_PATH",str(path))
    monkeypatch.setattr(exact,"allowed",lambda *args:True)
    frames,_ = continuation_frames()
    parity_chain(frames[-1])
    future = deepcopy(frames[-1])
    future.update(asof_ms=T+1000,spot_asof_ms=T+1000)
    for row in future["expiries"][0]["rows"]:
        row.update(call_asof_ms=T+1000,put_asof_ms=T+1000,call_price=.05)
    ids = []
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE research_snapshots(owner,account,id,payload)")
        con.execute("CREATE TABLE pcr_capture_receipts(owner,account,id,requested_ms,payload_available_ms,ready_ms,persisted_ms)")
        for frame in frames+[future]:
            raw = json.dumps(frame)
            key = hashlib.sha256(raw.encode()).hexdigest()
            ids.append(key)
            t = frame["asof_ms"]
            con.execute("INSERT INTO research_snapshots VALUES('u','a',?,?)",(key,raw))
            con.execute("INSERT INTO pcr_capture_receipts VALUES('u','a',?,?,?,?,?)",(key,t-1,t,t+1,t+2))
    settings = dict(expiry=EXP,rules=R,now=T+100,min_spot_bps=10,min_imbalance=.1,forward_method="parity")
    trial = exact.Trial("u","a","Intraday",tuple(ids),settings)
    result = await exact.run("u","a",lambda:None,[trial,replace(trial,ids=tuple(ids[::-1]))])
    assert result["Intraday"][0]["observed"] == dict(hit="sl",hit_ms=T+1000)
    assert result["Intraday"][1]["status"] == "invalid_or_missing_evidence"


@pytest.mark.parametrize("mode", ["BTST","Expiry","Dual"])
def test_exact_replay_exit_windows_and_pairing(monkeypatch,mode):
    from app.services import pcr_exact_replay as exact
    from app.engines.pcr.recorder import Receipt
    monkeypatch.setattr(exact,"allowed",lambda *args:True)
    monkeypatch.setattr(exact.btst,"next_session",lambda *args:"2026-11-18")
    frames,_ = continuation_frames()
    f = frames[-1]
    dt = "2026-11-18T09:15:01" if mode == "BTST" else "2026-11-17T15:24:59"
    t = int(datetime.fromisoformat(dt+"+05:30").timestamp()*1000)
    f.update(asof_ms=t,spot_asof_ms=t)
    exp = EXP if mode == "BTST" else "2026-11-17"
    f["expiries"][0]["expiry"] = exp
    for row in f["expiries"][0]["rows"]:
        row.update(call_asof_ms=t,put_asof_ms=t,call_price=10,put_price=6)
    card = dict(strike=100,exchange="NFO",underlying="NIFTY",expiry=exp,signal_ms=T,
                side="dual" if mode=="Dual" else "call",
                symbol="100-call + 100-put" if mode=="Dual" else "100-call")
    levels = dict(stop_reference=11,target_reference=15)
    hit = exact.observed(mode,card,levels,[(f,Receipt(t-1,t,t+1))])
    assert hit == dict(hit="target" if mode=="Dual" else "sl", hit_ms=t)
    assert exact.observed(mode,card,levels,[(f,Receipt(t-1,t,t+3600000))]) is None
    if mode == "Dual":
        f["expiries"][0]["rows"][1]["put_asof_ms"] = t-1500
        f["asof_ms"] = t-1500
        assert exact.observed(mode,card,levels,[(f,Receipt(t-1,t,t+1))]) is None
