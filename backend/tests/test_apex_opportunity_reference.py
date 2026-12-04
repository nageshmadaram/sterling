from datetime import date
from decimal import Decimal as D

from app.engines.apex.adaptive_reference import Policy, Sample
from app.engines.apex.adaptive_report import summarize_independent
from app.engines.apex.capture import Frame
from app.engines.apex.opportunity_reference import entry_features
from app.engines.apex.research_tape import ResearchTape, replay
from app.engines.apex.scanner import Contract, Snapshot
from app.engines.apex.universe import Universe

DAY = date(2026,12,4)
C = Contract(123,"TEST26DEC100CE","TEST","NFO","NFO-OPT","CE",
             date(2026,12,29),D("100"),D(".05"),100)
U = Universe((C,),{"TEST":456},1,1)
POLICY = Policy(D("500"),D(".15"))


def test_multihorizon_features_use_causal_boundaries_and_pe_direction():
    h = [Sample(i*1000,D("20")+D(".10")*i,D("100")-D(".02")*i)
         for i in range(21)]
    args = dict(entry=D("22.05"),bid=D("22"),tick=D(".05"),costs=D(".15"))
    pe = entry_features(h,side="PE",**args)
    ce = entry_features(h,side="CE",**args)
    assert list(map(D,pe["bid_changes"])) == [D(".5"),D("1"),D("2")]
    assert D(pe["movement_to_friction"]) == 4
    assert D(pe["median_directional_stock_return"]) > 0
    assert D(ce["median_directional_stock_return"]) < 0
    assert entry_features(h[1:],side="PE",**args) is None


def make_tape(tmp_path, *, invalid=False):
    tape = ResearchTape(tmp_path/"opportunities.jsonl.gz",U,DAY,1,min_free_bytes=0)
    events = [{"kind":"sync","connected":True,"epoch":2}]
    seq = 0
    for i in range(26):
        t = 1000000+i*1000
        bid = D("20")+D(".10")*i
        stock = {"instrument_token":456,"mode":"full","tradable":True,
                 "exchange_timestamp":t//1000,"last_price":str(D("100")+D(".02")*i)}
        option = {"instrument_token":123,"mode":"full","tradable":True,
                  "exchange_timestamp":t//1000,"volume_traded":1000+i*100,
                  "depth":{"buy":[{"price":str(bid),"quantity":100}],
                           "sell":[{"price":str(bid+D(".05")),"quantity":100}]}}
        if invalid and i==23:
            option["depth"]["sell"] = []
        for tick,clock in ((stock,t),(option,t+1)):
            seq += 1
            events.append({"kind":"frame","frame":Frame(seq,clock,Snapshot(tick,clock,2)),
                           "now_ms":clock,"connected":True,"epoch":2})
    events.append({"kind":"reset","reason":"SCANNER_STOPPED"})
    tape.offer(events)
    assert tape.close()["finished"]
    return tape.path


def test_independent_entry_can_find_persistent_momentum_missed_by_baseline(tmp_path):
    path = make_tape(tmp_path)
    base = replay(path)
    result = replay(path,adaptive_policy=POLICY,independent_entry_score=D("1"))
    assert base == {k:v for k,v in result.items() if k!="adaptive_reference"}
    assert base["signals"] == []
    out = result["adaptive_reference"]["outcomes"]
    assert len(out) == 1
    assert out[0]["timestamp_ms"] == 1020001
    assert out[0]["state"] == "COVERAGE_INTERRUPTED"
    assert "net_points" not in out[0]
    assert D(out[0]["initial_distance"]) > 1
    report = summarize_independent(result)
    assert report["baseline"]["admitted"] == 0
    assert report["challenger"]["admitted"] == 1
    assert report["challenger"]["unresolved"] == 1


def test_invalid_option_book_censors_independent_shadow(tmp_path):
    path = make_tape(tmp_path,invalid=True)
    result = replay(path,adaptive_policy=POLICY,independent_entry_score=D("1"))
    out = result["adaptive_reference"]["outcomes"]
    assert len(out) == 1
    assert out[0]["state"] == "COVERAGE_INTERRUPTED"
    assert out[0]["reason"] == "INVALID_OR_REJECTED_OPTION_FRAME"
    assert "net_points" not in out[0]


def test_high_score_rejects_slow_momentum_scenario(tmp_path):
    path = make_tape(tmp_path)
    result = replay(path,adaptive_policy=POLICY,independent_entry_score=D("100"))
    assert not result["adaptive_reference"]["outcomes"]
