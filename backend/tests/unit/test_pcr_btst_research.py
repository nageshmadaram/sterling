from dataclasses import replace
from datetime import datetime
import pytest

from app.engines.pcr.btst_research import (
    Observation, SessionPlan, DailyContext, Valuation, Scenario, Rules, discover, evaluate,
)

def stamp(s):
    return int(datetime.fromisoformat(s+"+05:30").timestamp()*1000)

T=stamp("2026-11-17T15:20:00")
OPEN=stamp("2026-11-18T09:15:00")
EXP="2026-11-26"
PLAN=SessionPlan("2026-11-17","2026-11-18",T-600000,T+300000,
                 OPEN,OPEN+300000,stamp(EXP+"T15:30:00"),"fixture-calendar")
DAILY=DailyContext("kite","NIFTY","NFO",T+2000,T+2050,97,103,95,99,.7,.75,
                   "clear",PLAN.exit_cutoff_ms,"daily-fixture")
VALUE=Valuation("kite","NIFTY","NFO",EXP,100,"call",110,20,0,T+2000,T+2050,"pricing-fixture")
SCENARIOS=[Scenario("plan",1000,0),Scenario("adverse",-1000,-5),Scenario("flat",0,0)]
RULES=Rules(1,10,1,2000,2,10,.1,.8,.6,30000,1000,30000,3,False,"plan")

def frame(t,spot,c,p,bid):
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
    return [frame(T,99,100,100,9),frame(T+1000,100,90,110,9),
            frame(T+2000,102,80,120,10),frame(T+3000,103,70,130,10),
            frame(OPEN+1000,99,60,140,8)]

def run(obs=None,*,decision_only=False,**overrides):
    args=dict(expiry=EXP,rules=RULES,plan=PLAN,daily=DAILY,valuation=VALUE,scenarios=SCENARIOS,
              next_session=lambda d,e:"2026-11-18",session_allowed=lambda t,e:True)
    args.update(overrides)
    values=sample() if obs is None else obs
    return discover(values[:3],**args) if decision_only else evaluate(values,**args)

def test_overnight_adverse_gap_is_observed_not_stop_filled():
    result=run()
    assert result["decision"]["status"]=="candidate",result
    assert result["decision"]["qualified"] is False
    assert result["entry_ms"]==T+3100
    assert result["exit_ms"]==OPEN+1100
    assert result["net_pnl"]==-160
    assert result["sampled_spot_gap_bps"]==pytest.approx((99/103-1)*10000)
    assert result["overnight_stop_guaranteed"] is False

def test_first_exit_not_best_later_quote():
    obs=sample()+[frame(OPEN+2000,105,60,140,15)]
    assert run(obs)["net_pnl"]==-160
    assert run(obs)["decision"]==run()["decision"]

def test_explicit_scenarios_and_decomposition():
    d=run(decision_only=True)
    assert d["status"]=="candidate",d
    assert len(d["scenarios"])==3
    s={x["name"]:x for x in d["scenarios"]}
    assert s["plan"]["model_exit_price"]>s["adverse"]["model_exit_price"]
    assert s["flat"]["forward_component"]==0
    assert s["flat"]["iv_component"]==0
    assert s["flat"]["elapsed_time_component"]<0
    assert d["model_only"] is True
    assert d["entry_cap"]>=11

@pytest.mark.parametrize("daily",[
    None,replace(DAILY,event_status="unknown"),replace(DAILY,event_status="scheduled"),
    replace(DAILY,event_coverage_through_ms=OPEN),
    replace(DAILY,sector_advancing_fraction=.5),
    replace(DAILY,market_advancing_fraction=.5),
    replace(DAILY,day_open=103),replace(DAILY,vwap=103),
    replace(DAILY,available_ms=T+2101),
])
def test_missing_or_failed_daily_context_waits(daily):
    assert run(decision_only=True,daily=daily)["status"]=="wait"

@pytest.mark.parametrize("overrides",[
    {"valuation":None},
    {"valuation":replace(VALUE,strike=105)},
    {"valuation":replace(VALUE,side="put")},
    {"valuation":replace(VALUE,available_ms=T+2101)},
    {"scenarios":[]},
    {"scenarios":[Scenario("adverse",-1000,0)]},
    {"rules":replace(RULES,loss_budget=100)},
    {"next_session":lambda d,e:"2026-11-19"},
    {"plan":replace(PLAN,expiry_cutoff_ms=OPEN+600000)},
    {"plan":replace(PLAN,entry_start_ms=T+4000)},
])
def test_missing_pricing_calendar_or_budget_waits(overrides):
    assert run(decision_only=True,**overrides)["status"]=="wait"

def test_nonconsecutive_session_requires_explicit_permission():
    start=stamp("2026-11-20T15:20:00")
    next_open=stamp("2026-11-23T09:15:00")
    plan=SessionPlan("2026-11-20","2026-11-23",start-600000,start+300000,
                     next_open,next_open+300000,PLAN.expiry_cutoff_ms,"fixture-calendar")
    daily=replace(DAILY,asof_ms=start+2000,available_ms=start+2050,event_coverage_through_ms=plan.exit_cutoff_ms)
    value=replace(VALUE,asof_ms=start+2000,available_ms=start+2050)
    obs=[frame(start,99,100,100,9),frame(start+1000,100,90,110,9),
         frame(start+2000,102,80,120,10),frame(start+3000,103,70,130,10),
         frame(next_open+1000,99,60,140,8)]
    args=dict(plan=plan,daily=daily,valuation=value,next_session=lambda d,e:"2026-11-23")
    assert run(obs,**args)["status"]=="no_candidate"
    result=run(obs,**args,rules=replace(RULES,allow_nonconsecutive_dates=True))
    assert result["status"]=="completed",result
    assert result["decision"]["calendar_nights"]==3

def test_missing_exit_depth_censors_and_does_not_cherry_pick():
    obs=sample()
    obs[-1].frame["expiries"][0]["rows"][0]["call_depth"]=None
    obs.append(frame(OPEN+2000,105,60,140,15))
    result=run(obs)
    assert result["status"]=="incomplete" and result["net_pnl"] is None
    assert result["entry_ms"] is not None

def test_entry_above_cap_and_late_exit_are_not_imputed():
    obs=sample()
    obs[3]=frame(T+3000,103,70,130,50)
    result=run(obs)
    assert result["status"]=="missed_entry" and result["entry_ms"] is None
    obs=sample()
    obs[-1]=frame(PLAN.exit_cutoff_ms+1000,105,60,140,15)
    result=run(obs)
    assert result["status"]=="incomplete" and result["net_pnl"] is None

def test_scope_and_carry_to_expiry_refused():
    obs=sample()
    for o in obs:
        o.frame["underlying"]="AXISBANK"
    assert run(obs,decision_only=True)["status"]=="wait"
    obs=sample()
    for o in obs:
        o.frame["expiries"][0]["expiry"]="2026-11-18"
    assert run(obs,decision_only=True,expiry="2026-11-18",
               plan=replace(PLAN,expiry_cutoff_ms=OPEN+21600000))["status"]=="wait"


@pytest.mark.asyncio
async def test_contextual_btst_publication_preserves_overnight_exit(monkeypatch,tmp_path):

    from app.services import db,research_workspace as store,pcr_opportunity_ledger as ledger
    from app.services.pcr_contextual_publication import evaluate_and_publish
    from app.engines.pcr.recorder import Receipt
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"contextual.db"))
    monkeypatch.setattr(db,"_available",True)
    async def allow(*args):
        return True

    data=sample()
    for o in data:
        a=o.available_ms
        monkeypatch.setattr(store.time,"time",lambda:a/1000+1)
        store.archive("u","a",o.frame,receipt=Receipt(a-100,a-50,a))
    async def load(*args):
        return {"daily":DAILY,"valuation":VALUE}
    saved=await evaluate_and_publish("u","a",underlying="NIFTY",exchange="NFO",expiry_date=EXP,
        mode="btst",start_ms=T,end_ms=OPEN+1000,authorize=allow,load_context=load,rules=RULES,
        plan=PLAN,scenarios=SCENARIOS,next_session=lambda d,e:"2026-11-18",session_allowed=lambda t,e:True)
    r=saved["reply"]["result"]
    assert r["outcome"]["net_pnl"]==-160,r
    assert r["outcome"]["overnight_stop_guaranteed"] is False
    assert saved["strategy"]=="BTST" and not saved["live"]
