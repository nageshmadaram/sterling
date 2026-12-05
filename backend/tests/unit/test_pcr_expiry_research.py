from dataclasses import replace
from datetime import datetime
import pytest

from app.engines.pcr.btst_research import Observation, Valuation, Scenario
from app.engines.pcr.expiry_research import (
    Plan, Rules, Settlement, discover, evaluate, hero_settlement_scenario, loss_summary,
)
from app.engines.pcr.sampled_replay import ReplayError

EXP="2026-11-26"
T=int(datetime.fromisoformat(EXP+"T15:00:00+05:30").timestamp()*1000)
PLAN=Plan(EXP,T+10000,T+20000,T+30000,T+600000,T+20000,"fixture","cash")
RULES=Rules(lots=1,round_trip_cost=10,target_rupees=50,stop_rupees=100,
            loss_budget=2000,max_spread_points=3,max_receipt_lag_ms=1000,
            max_gap_ms=30000,min_entry_delay_ms=1000,max_entry_delay_ms=5000,
            min_minutes_to_expiry=1,max_minutes_to_expiry=60,min_spot_bps=10,
            min_imbalance=.1,min_wall_reduction=.1,min_gamma=.000001,
            max_theta_cost_per_day=1e6,max_hero_premium=12,planning_scenarios=("up",))
CE=Valuation("kite","NIFTY","NFO",EXP,100,"call",100,20,0,T+2000,T+2050,"ce-fixture")
PE=replace(CE,side="put",source_id="pe-fixture")
SCENARIOS=[Scenario("up",4000,0),Scenario("down",-4000,0),Scenario("flat",0,0)]


def frame(i,spot,c,p,bid):
    t=T+i*1000
    row={"strike":100}
    for side,token,oi in (("call",1,c),("put",2,p)):
        row.update({side+"_symbol":side.upper(),side+"_token":token,side+"_units":50,
                    side+"_asof_ms":t,side+"_oi":oi,side+"_price":bid+.5,
                    side+"_bid":bid,side+"_ask":bid+1,side+"_tick_size":.05,
                    side+"_depth":{"buy":[{"price":bid,"quantity":50,"orders":1}],
                                   "sell":[{"price":bid+1,"quantity":50,"orders":1}]}})
    return Observation({"kind":"chain","provider":"kite","quote_evidence_version":1,
            "underlying":"NIFTY","exchange":"NFO","asof_ms":t,
            "spot":spot,"spot_asof_ms":t,"expiries":[{"expiry":EXP,"rows":[row]}]},t+100)


def sample():
    return [frame(0,99,100,100,9),frame(1,100,90,110,9),frame(2,102,80,120,10),
            frame(3,103,70,130,10),frame(4,104,60,140,13)]


def run(obs=None,*,mode="directional",decision_only=False,**overrides):
    rules=replace(RULES,planning_scenarios=("up","down")) if mode=="dual" else RULES
    args=dict(mode=mode,rules=rules,plan=PLAN,valuations=[CE,PE] if mode=="dual" else [CE],
              scenarios=SCENARIOS,calendar_allows=lambda scope,p:True,session_allowed=lambda t,e:True)
    args.update(overrides)
    data=sample() if obs is None else obs
    return discover(data[:3],**args) if decision_only else evaluate(data,**args)


def test_directional_expiry_uses_concentration_failure_and_greeks():
    r=run()
    assert r["decision"]["status"]=="candidate",r
    assert r["decision"]["checks"]["failed_concentration"]
    assert r["decision"]["greeks"][0]["forward_gamma"]>0
    assert r["decision"]["greeks"][0]["theta_per_day_fixed_forward"]<0
    assert r["decision"]["qualified"] is False
    assert r["entry_ms"]==T+3100 and r["exit_ms"]==T+4100
    assert r["net_pnl"]==90
    assert r["full_loss_bound"]==-560


def test_put_direction_is_symmetric():
    obs=[frame(i,s,100+i*10,100-i*10,bid) for i,(s,bid) in enumerate(
        [(101,9),(100,9),(98,10),(97,10),(96,13)])]
    r=run(obs,rules=replace(RULES,planning_scenarios=("down",)),valuations=[PE])
    assert r["decision"]["side"]=="put" and r["net_pnl"]==90


def test_dual_uses_combined_pnl_and_same_strike_equal_units():
    r=run(mode="dual")
    assert r["decision"]["status"]=="candidate",r
    assert r["decision"]["checks"]["combined_bid_expansion"]
    assert r["entry_debit"]==1100 and r["exit_credit"]==1300
    assert r["net_pnl"]==190
    assert r["joint_fill_verified"] is False and r["partial_fill_modeled"] is False


def test_dual_refuses_one_sided_shock():
    rules=replace(RULES,planning_scenarios=("up","flat"))
    assert run(mode="dual",rules=rules,decision_only=True)["status"]=="wait"


def test_dual_censors_missing_leg_without_assuming_atomic_fill():
    obs=sample()
    obs[-1].frame["expiries"][0]["rows"][0]["put_depth"]=None
    obs.append(frame(5,105,60,140,15))
    r=run(obs,mode="dual")
    assert r["status"]=="incomplete" and r["net_pnl"] is None
    assert r["entry_ms"] is not None
    assert r["decision"]==run(mode="dual")["decision"]


def test_dual_rejects_unequal_lot_sizes():
    obs=sample()
    for o in obs:
        o.frame["expiries"][0]["rows"][0]["put_units"]=25
    assert run(obs,mode="dual",decision_only=True)["status"]=="wait"


@pytest.mark.parametrize("overrides",[
    {"calendar_allows":lambda scope,p:False},
    {"plan":replace(PLAN,settlement_kind="physical")},
    {"plan":replace(PLAN,expiry_cutoff_ms=T+1000)},
    {"valuations":[replace(CE,strike=105)]},
    {"valuations":[replace(CE,available_ms=T+2101)]},
    {"rules":replace(RULES,loss_budget=100)},
    {"rules":replace(RULES,min_gamma=1e6)},
    {"rules":replace(RULES,max_theta_cost_per_day=.00001)},
    {"rules":replace(RULES,min_wall_reduction=.5)},
    {"rules":replace(RULES,min_minutes_to_expiry=20)},
])
def test_expiry_admission_fail_closed(overrides):
    assert run(decision_only=True,**overrides)["status"]=="wait"


def test_explicit_exit_window_and_terminal_censoring():
    obs=sample()[:4]+[frame(4,103,70,130,11)]
    assert run(obs)["status"]=="incomplete"
    assert run(obs)["last_mark"]==-10
    obs.append(frame(20,103,70,130,11))
    r=run(obs)
    assert r["reason"]=="cutoff_observed" and r["net_pnl"]==-10


def test_hero_zero_is_restricted_single_lot_and_caps_entry():
    r=run(mode="hero_zero",rules=replace(RULES,loss_budget=600))
    assert r["decision"]["status"]=="candidate" and r["net_pnl"]==90
    assert run(mode="hero_zero",rules=replace(RULES,max_hero_premium=10),decision_only=True)["status"]=="wait"
    with pytest.raises(ReplayError):
        run(mode="hero_zero",rules=replace(RULES,lots=2),decision_only=True)


def test_worthless_settlement_is_separate_from_censored_replay():
    settlement=Settlement("kite","NIFTY","NFO",EXP,99,T+601000,"fixture-final-settlement")
    args=dict(entry_debit=550,quantity=50,strike=100,side="call",cost=10,
              scope=("kite","NIFTY","NFO"),expiry=EXP,cutoff_ms=PLAN.expiry_cutoff_ms)
    r=hero_settlement_scenario(**args,settlement=settlement)
    assert r["worthless"] and r["net_pnl"]==-560 and not r["settlement_provenance_verified"]
    assert hero_settlement_scenario(**args,settlement=replace(settlement,price=110))["net_pnl"]==-60
    with pytest.raises(ReplayError):
        hero_settlement_scenario(**args,settlement=replace(settlement,published_ms=T))
    with pytest.raises(ReplayError):
        hero_settlement_scenario(**args,settlement=None)


def test_loss_summary_does_not_impute_missing_values():
    outcomes=[{"qualified":False,"status":"completed","net_pnl":v} for v in [-560,-100,90]]
    outcomes += [{"qualified":False,"status":"incomplete","net_pnl":None},
                 {"qualified":False,"status":"missed_entry","net_pnl":None}]
    r=loss_summary(outcomes)
    assert r["observed_net_pnl"]==-570 and r["observed_losses"]==2
    assert r["observed_worst_5pct_mean"]==-560 and r["censored"]==1
    assert r["all_candidate_net_pnl"] is None and not r["distribution_complete"]


def test_pair_partial_fill_stress_preserves_unmatched_exposure():
    from app.engines.pcr.expiry_research import pair_partial_fill_scenario
    args=dict(requested_units=50,call_filled=50,put_filled=20,call_entry=11,put_entry=10,
              call_unwind=8,put_unwind=9,cost=10)
    r=pair_partial_fill_scenario(**args)
    assert r["unmatched_units"]==30 and r["matched_units"]==20
    assert r["hypothetical_unwind_pnl"]==-180 and r["full_loss_bound"]==-760
    assert r["actual_fills_verified"] is False and r["automatic_retry"] is False
    assert pair_partial_fill_scenario(**{**args,"put_unwind":None})["hypothetical_unwind_pnl"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,expected",[("directional",90),("dual",190),("hero_zero",90)])
async def test_contextual_expiry_publication_uses_owned_receipts(monkeypatch,tmp_path,mode,expected):

    from app.services import db,research_workspace as store,pcr_opportunity_ledger as ledger
    from app.services.pcr_contextual_publication import evaluate_and_publish
    from app.engines.pcr.recorder import Receipt
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"contextual.db"))
    monkeypatch.setattr(db,"_available",True)
    async def allow(*args):
        return True

    data=sample()
    ids=[]
    for o in data:
        a=o.available_ms
        monkeypatch.setattr(store.time,"time",lambda:a/1000+1)
        ids.append(store.archive("u","a",o.frame,receipt=Receipt(a-100,a-50,a))["id"])
        store.archive("other","a",o.frame)
    async def load(*args):
        assert args[-1]==data[2].available_ms
        return {"valuations":[CE,PE] if mode=="dual" else [CE]}
    rules=replace(RULES,planning_scenarios=("up","down")) if mode=="dual" else RULES
    kw=dict(underlying="NIFTY",exchange="NFO",expiry_date=EXP,mode=mode,start_ms=T,end_ms=T+4000,
            authorize=allow,load_context=load,rules=rules,plan=PLAN,scenarios=SCENARIOS,
            calendar_allows=lambda s,p:True,session_allowed=lambda t,e:True)
    saved=await evaluate_and_publish("u","a",**kw)
    r=saved["reply"]["result"]
    assert r["outcome"]["net_pnl"]==expected,r
    assert saved["reply"]["request"]["decision_ids"]==ids[:3]
    assert saved["reply"]["later_snapshot_ids"]==ids[3:]
    assert r["actual_net_pnl"] is None and not r["qualified"]
    assert await evaluate_and_publish("u","a",**kw)==saved
    assert ledger.index("other","a")["rows"]==[]
    assert ledger.index("u","a")["rows"][0]["result"]["selection"]["strike"]==100


@pytest.mark.parametrize("mode",["directional","dual","hero_zero"])
def test_foreground_expiry_uses_observed_books_and_conditional_valuation(mode):
    from app.services.pcr_foreground_expiry import evaluate as foreground
    from app.engines.pcr.strike_comparison import Rules as ComparisonRules
    from app.engines.pcr.recorder import Receipt
    data=sample()[:3]
    frames=[o.frame for o in data]
    # Near-expiry ATM quotes must admit plausible conditional IV bands.
    for i,f in enumerate(frames):
        row=f["expiries"][0]["rows"][0]
        bid=(.25,.30,.40)[i]
        ask=round(bid+.05,2)
        for side in ("call","put"):
            row.update({side+"_price":(bid+ask)/2,side+"_bid":bid,side+"_ask":ask,
                        side+"_depth":{"buy":[{"price":bid,"quantity":50,"orders":1}],
                                       "sell":[{"price":ask,"quantity":50,"orders":1}]}})
    receipts=[Receipt(o.available_ms-200,o.available_ms-100,o.available_ms) for o in data]
    curve={"kind":"curve","source":"authenticated_broker_master_and_quotes",
           "underlying":"NIFTY","exchange":"NFO","asof_ms":T+2000,
           "spot":{"price":102,"asof_ms":T+2000},
           "contracts":[{"contract":"FUT","expiry":EXP,"price":100,"asof_ms":T+2000}]}
    rules=ComparisonRules(1,10,50,2000,3,0,PLAN.expiry_cutoff_ms,PLAN.scenario_ms,2000,4000,-4000,0)
    args=dict(expiry=EXP,rules=rules,expiry_rules=RULES,plan=PLAN,mode=mode,now=T+2100,
              session_allowed=lambda t,e:True,forward_method="futures")
    x=foreground(frames,receipts,curve,**args)
    assert x["status"]=="candidate",x
    assert x["card"]["side"]==("dual" if mode=="dual" else "call")
    assert x["card"]["entry_reference"]==pytest.approx(.90 if mode=="dual" else .45)
    assert x["card"]["entry_reference"]<=x["card"]["max_entry"]
    assert len(x["card"]["valuation_source_id"])==64
    assert x["decision"]["qualified"] is False and not x["decision"]["atomic_fill_assumed"]
    assert foreground(frames,[None,*receipts[1:]],curve,**args)["status"]=="wait"
    assert foreground(frames,receipts,curve,**{**args,"now":PLAN.entry_cutoff_ms})["status"]=="wait"
    bad=replace(RULES,loss_budget=20)
    assert foreground(frames,receipts,curve,**{**args,"expiry_rules":bad})["status"]=="wait"
