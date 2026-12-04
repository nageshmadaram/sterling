from dataclasses import replace
from datetime import datetime,timedelta,date
from zoneinfo import ZoneInfo
from app.engines.vector import Fact,Play,Regime,Candidate,evaluate
from app.engines.vector.episodic import EPEntry
from app.engines.vector.playbook_patterns import Fade
from app.engines.vector.playbook_pipeline import measured_entry,consider
from app.engines.vector.pipeline import Context
from app.engines.vector.scanner import Scanner,ScanPolicy,Spot
from app.engines.vector.journal import Journal
from app.engines.vector.option_reference import ContractQuote,Policy

T=datetime(2026,12,3,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))
M=timedelta(minutes=1)
COMMON=("causal_data","regime_confirmed","active_universe","location_valid",
        "context_valid","nature_valid","trigger_confirmed","structural_stop",
        "room_for_trade","not_chasing")

def facts(extra):
    return {k:Fact(True,T,"synthetic reviewed fixture") for k in (*COMMON,*extra)}

def test_midmarket_sip_cannot_bypass_vcp_requirements():
    c=Candidate("FIXTURE","STOCK",Play.SIP,T,Regime.BULL,
                facts(("earnings_reaction","sip_classified","valid_ep_entry",
                       "valid_ep_stop","midmarket_vcp_entry")),100,99)
    d=evaluate(c)
    assert not d.eligible and "RVOL30_BELOW_2_OR_UNKNOWN" in d.reasons
    c=replace(c,facts={**c.facts,**facts(("fresh_base","near_avwap","no_near_resistance"))},
              rvol30=2,base_minutes=60)
    assert evaluate(c).eligible

def test_fade_measurement_requires_reviewed_context_and_selects_pe(tmp_path):
    m=measured_entry(1,"FIXTURE",T-M,Fade(100,101,T,"fixture"),"fixture")
    assert m is not None
    s=Scanner(Journal(tmp_path/"vector.sqlite3"),"owner","account",
              ScanPolicy("fixture",5,2,5,3,reduced_risk_max_premium_cost=1000))
    spot=Spot("FIXTURE",1,99,T,T)
    q=ContractQuote(2,"FIXTURE","FIXTURE-PE","PE",100,date(2026,12,31),
                    25,10,10.1,100,100,T,T)
    option=Policy("fixture",5,5,1000,5,T.date(),1)
    c=Context("FIXTURE",T,Regime.BEAR,facts(()),{},"fixture")
    assert not consider(m,c,s,spot,(q,),option,T).new
    c=replace(c,facts=facts(("earnings_reaction","upward_reaction",
                            "major_resistance","bearish_structure_near_or_below_vwap")))
    result=consider(m,c,s,spot,(q,),option,T)
    assert result.new
    assert s.journal.read_entry(s.owner,s.account,result.signal_id).side=="PE"
    assert not consider(m,c,s,spot,(q,),option,T).new

def test_swing_ep_cannot_use_intraday_tighter_stop():
    m=measured_entry(1,"FIXTURE",T-M,
                     EPEntry("SWING_EP",100,99,T,"CONFIRMED_1M_STRUCTURE"),"fixture")
    assert m is None
