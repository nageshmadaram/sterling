from dataclasses import replace
from datetime import datetime
import pytest

from app.engines.pcr.intraday_research import MarketContext, Rules, discover, experiment
from app.engines.pcr.sampled_replay import ReplayError

T=int(datetime.fromisoformat("2026-11-17T10:00:00+05:30").timestamp()*1000)
EXP="2026-11-26"
RULES=Rules(min_spot_bps=10,min_imbalance=.1,min_relative_volume=1.5,
            min_directional_breadth=.6,min_wall_reduction_fraction=.1,
            max_context_age_ms=30000,breakout_buffer_bps=0)
MARKET=MarketContext("kite","NIFTY","NFO",T+2000,T-60000,99,101,100,2,.7,"trend_up","fixture")
REPLAY=dict(lots=1,cost_rupees=10,target_rupees=50,stop_rupees=100,
            max_gap_ms=30000,min_delay_ms=1000,max_entry_delay_ms=20000)


def frame(i,spot,c,p,bid):
    t=T+i*1000
    row={"strike":100}
    for side,token,oi in (("call",1,c),("put",2,p)):
        row.update({side+"_symbol":side.upper(),side+"_token":token,side+"_units":50,
                    side+"_asof_ms":t,side+"_oi":oi,side+"_price":bid+.5,
                    side+"_bid":bid,side+"_ask":bid+1,side+"_tick_size":.05,
                    side+"_depth":{"buy":[{"price":bid,"quantity":50,"orders":1}],
                                   "sell":[{"price":bid+1,"quantity":50,"orders":1}]}})
    return {"kind":"chain","provider":"kite","quote_evidence_version":1,
            "underlying":"NIFTY","exchange":"NFO","asof_ms":t,"spot":spot,"spot_asof_ms":t,
            "expiries":[{"expiry":EXP,"rows":[row]}]}


def sample(spots=(99,100,102),side="call"):
    return [frame(i,s,100-i*10 if side=="call" else 100+i*10,
                  100+i*10 if side=="call" else 100-i*10,9+(i==2))
            for i,s in enumerate(spots)]


def decide(frames=None,mode="continuation",market=MARKET,rules=RULES):
    return discover(sample() if frames is None else frames,mode=mode,expiry=EXP,
                    rules=rules,market_context=market,session_allowed=lambda t,e:True)


def test_continuation_preserves_original_model_and_context():
    d=decide()
    assert d["candidate"] and d["status"]=="candidate" and d["qualified"] is False
    assert d["side"]=="call"
    assert d["checks"]["original_pcr_challenger"]
    assert d["wall_observations"][0]["reduction_fraction"]==pytest.approx(10/90)
    assert d["market_adapter_verified"] is False


def test_breakout_requires_crossing_opening_range_and_prior_oi_wall():
    d=decide(mode="breakout")
    assert d["candidate"] and d["wall_observations"][0]["crossed"]
    d=decide(mode="breakout",market=replace(MARKET,opening_high=103))
    assert not d["candidate"] and not d["checks"]["price_pattern"]
    d=decide(sample((99,101.5,102)),mode="breakout",market=replace(MARKET,opening_high=101.8))
    assert not d["candidate"] and not d["checks"]["opposing_oi_concentration_reduction"]


@pytest.mark.parametrize("side,spots,market",[
    ("call",(100,98,100),replace(MARKET,vwap=99,regime="range")),
    ("put",(100,102,100),replace(MARKET,vwap=101,regime="transition",advancing_fraction=.3)),
])
def test_reversal_is_distinct_and_symmetric(side,spots,market):
    frames=sample(spots,side)
    d=decide(frames,mode="reversal",market=market)
    assert d["candidate"] and d["side"]==side
    assert not decide(frames,mode="continuation",market=market)["candidate"]


@pytest.mark.parametrize("market",[
    None,replace(MARKET,asof_ms=T+2001),
    replace(MARKET,asof_ms=T-30001),replace(MARKET,underlying="SENSEX"),
    replace(MARKET,opening_range_end_ms=T+1500),replace(MARKET,relative_volume=float("nan")),
    replace(MARKET,source_id=""),
])
def test_missing_mismatched_or_future_context_waits(market):
    d=decide(market=market)
    assert not d["candidate"] and d["status"]=="wait"
    assert not d["market_context_available"]


@pytest.mark.parametrize("market,gate",[
    (replace(MARKET,advancing_fraction=.5),"breadth"),
    (replace(MARKET,vwap=103),"vwap_alignment"),
    (replace(MARKET,relative_volume=1),"relative_volume"),
    (replace(MARKET,regime="range"),"market_regime"),
])
def test_context_gates_are_not_compensated_by_oi(market,gate):
    d=decide(market=market)
    assert not d["candidate"] and not d["checks"][gate]


def test_replay_future_does_not_influence_decision_and_missing_depth_censors():
    frames=sample()+[frame(3,103,70,130,10),frame(4,104,60,140,13)]
    def trial(f):
        return experiment(f,mode="continuation",expiry=EXP,rules=RULES,
                          market_context=MARKET,session_allowed=lambda t,e:True,replay_rules=REPLAY)
    good=trial(frames)
    assert good["outcome"]["net_pnl"]==90
    frames[-1]["expiries"][0]["rows"][0]["call_depth"]=None
    bad=trial(frames)
    assert bad["decision"]==good["decision"]
    assert bad["outcome"]["net_pnl"] is None
    assert bad["outcome"]["status"]=="incomplete"


def test_invalid_rules_and_identity_rejected():
    with pytest.raises(ReplayError):
        decide(rules=replace(RULES,min_directional_breadth=.2))
    frames=sample()
    frames[-1]["expiries"][0]["rows"][0]["call_token"]=99
    with pytest.raises(ReplayError):
        decide(frames)


def test_replay_arguments_cannot_override_decision():
    frames=sample()+[frame(3,103,70,130,10),frame(4,104,60,140,13)]
    with pytest.raises(ReplayError,match="decision scope"):
        experiment(frames,mode="continuation",expiry=EXP,rules=RULES,
                   market_context=MARKET,session_allowed=lambda t,e:True,
                   replay_rules={**REPLAY,"decision_available_ms":T-1})


@pytest.mark.asyncio
@pytest.mark.parametrize("mode",["continuation","breakout","reversal"])
async def test_contextual_intraday_publication_is_decision_only(monkeypatch,tmp_path,mode):

    from app.services import db,research_workspace as store,pcr_opportunity_ledger as ledger
    from app.services.pcr_contextual_publication import evaluate_and_publish
    from app.engines.pcr.recorder import Receipt
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"contextual.db"))
    monkeypatch.setattr(db,"_available",True)
    async def allow(*args):
        return True

    data=sample((100,98,100)) if mode=="reversal" else sample()
    market=replace(MARKET,vwap=99,regime="range") if mode=="reversal" else MARKET
    for f in data:
        a=f["asof_ms"]+100
        monkeypatch.setattr(store.time,"time",lambda:a/1000+1)
        store.archive("u","a",f,receipt=Receipt(a-100,a-50,a))
    async def load(*args):
        return {"market_context":market}
    kw=dict(underlying="NIFTY",exchange="NFO",expiry_date=EXP,mode=mode,start_ms=T,end_ms=T+2000,
            authorize=allow,load_context=load,rules=RULES,session_allowed=lambda t,e:True)
    saved=await evaluate_and_publish("u","a",**kw)
    assert saved["reply"]["result"]["status"]=="candidate",saved
    assert saved["reply"]["result"]["outcome"] is None
    assert saved["subtype"]=="context_"+mode
    async def deny(*args):
        return False
    with pytest.raises(store.ResearchError,match="authorization"):
        await evaluate_and_publish("u","a",**{**kw,"authorize":deny})
    assert len(ledger.index("u","a")["rows"])==1

@pytest.mark.asyncio
async def test_contextual_legacy_receipts_remain_wait(monkeypatch,tmp_path):

    from app.services import db,research_workspace as store,pcr_opportunity_ledger as ledger
    from app.services.pcr_contextual_publication import evaluate_and_publish
    from app.engines.pcr.recorder import Receipt
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"contextual.db"))
    monkeypatch.setattr(db,"_available",True)
    async def allow(*args):
        return True

    for f in sample():
        store.archive("u","a",f)
    async def load(*args):
        raise AssertionError("Missing receipts must block context loading")
    saved=await evaluate_and_publish("u","a",underlying="NIFTY",exchange="NFO",expiry_date=EXP,
        mode="breakout",start_ms=T,end_ms=T+2000,authorize=allow,load_context=load,rules=RULES,
        session_allowed=lambda t,e:True)
    assert saved["reply"]["result"]["status"]=="wait"
    assert saved["reply"]["result"]["reason"]=="Stored decision availability evidence missing"
    assert saved["reply"]["result"]["outcome"] is None
