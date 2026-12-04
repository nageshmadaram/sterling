from datetime import date
from decimal import Decimal as D

import pytest

from app.engines.apex.adaptive_reference import Policy, Sample, plan
from app.engines.apex.adaptive_report import summarize
from app.engines.apex.capture import Frame
from app.engines.apex.research_tape import ResearchTape, replay
from app.engines.apex.scanner import Contract, Snapshot
from app.engines.apex.universe import Universe

DAY = date(2026,12,4)
C = Contract(123,"TEST26DEC100CE","TEST","NFO","NFO-OPT","CE",
             date(2026,12,29),D("100"),D(".05"),100)
U = Universe((C,),{"TEST":456},1,1)


def policy(budget="500"):
    return Policy(D(budget),D(".15"))


def samples():
    return [Sample(i*1000,D("20")+D(".05")*(i%2),
                   D("100")+D(".10")*(i%2)) for i in range(13)]


def test_wide_stop_and_net_target_with_explicit_risk():
    p, reason = plan(policy(),samples(),entry="20.65",bid="20.60",
                     tick=".05",lot=100,side="CE",now_ms=12000)
    assert reason is None
    assert p["initial_stop"] == D("18.65")
    assert p["initial_distance"] == D("2")
    assert p["planned_risk_rupees"] == D("215")
    assert p["premium_at_risk_rupees"] == D("2080")
    assert p["net_target"] == D("21.80")
    assert p["structure_level"] == D("99.90")
    assert p["trail_distance"] == D("2")


def test_pe_structure_mirrors_ce_and_small_lot_is_admitted():
    kwargs = dict(entry="20.65",bid="20.60",tick=".05",lot=1,now_ms=12000)
    ce,_ = plan(policy(),samples(),side="CE",**kwargs)
    pe,_ = plan(policy(),samples(),side="PE",**kwargs)
    assert ce["initial_stop"] == pe["initial_stop"]
    assert ce["structure_level"] == D("99.90")
    assert pe["structure_level"] == D("100.20")


def test_risk_budget_rejects_instead_of_tightening():
    p, reason = plan(policy("214.99"),samples(),entry="20.65",bid="20.60",
                     tick=".05",lot=100,side="CE",now_ms=12000)
    assert p is None and reason == "RISK_BUDGET_EXCEEDED"


def test_insufficient_future_or_discontinuous_history_is_not_used():
    kwargs = dict(entry="20.65",bid="20.60",tick=".05",lot=100,side="CE",now_ms=12000)
    assert plan(policy(),samples()[-3:],**kwargs)[1] == "INSUFFICIENT_CAUSAL_HISTORY"
    assert plan(policy(),samples()+[Sample(13000,D("21"),D("101"))],**kwargs)[1] == "INSUFFICIENT_CAUSAL_HISTORY"
    broken = samples()[:2]+samples()[8:]
    assert plan(policy(),broken,**kwargs)[1] in {"INSUFFICIENT_CAUSAL_HISTORY","DISCONTINUOUS_HISTORY"}


def test_rejects_fixed_one_point_or_invalid_cost():
    with pytest.raises(ValueError):
        Policy(D("500"),D(".15"),minimum_stop_points=D("1"))
    with pytest.raises(ValueError):
        Policy(D("500"),D("-.01"))


def make_tape(tmp_path, tail, *, disconnect=False):
    tape = ResearchTape(tmp_path/"adaptive.jsonl.gz",U,DAY,1,min_free_bytes=0)
    rows = [(D("20"),D("100"))]*12 + [(D("20.60"),D("100.10"))]+tail
    records = [{"kind":"sync","connected":True,"epoch":2}]
    seq = 0
    for i,(bid,spot) in enumerate(rows):
        t = 1000000+i*1000
        stock = {"instrument_token":456,"mode":"full","tradable":True,
                 "exchange_timestamp":t//1000,"last_price":str(spot)}
        option = {"instrument_token":123,"mode":"full","tradable":True,
                  "exchange_timestamp":t//1000,"volume_traded":1000+i*100,
                  "depth":{"buy":[{"price":str(bid),"quantity":100}],
                           "sell":[{"price":str(bid+D(".05")),"quantity":100}]}}
        for tick,clock in ((stock,t),(option,t+1)):
            seq += 1
            records.append({"kind":"frame","frame":Frame(seq,clock,Snapshot(tick,clock,2)),
                            "now_ms":clock,"connected":True,"epoch":2})
    if disconnect:
        records.append({"kind":"sync","connected":False,"epoch":3})
    records.append({"kind":"reset","reason":"SCANNER_STOPPED"})
    tape.offer(records)
    assert tape.close()["finished"]
    return tape.path


def test_replay_keeps_baseline_identical_and_tracks_recovery_after_stop(tmp_path):
    path = make_tape(tmp_path,[(D("19.50"),D("100.02")),
                              (D("21.80"),D("100.20")),
                              (D("24.65"),D("100.30")),
                              (D("22.60"),D("100.15"))])
    baseline = replay(path)
    challenger = replay(path,adaptive_policy=policy())
    assert baseline == {k:v for k,v in challenger.items() if k!="adaptive_reference"}
    first = baseline["signals"][0]
    out = next(r for r in challenger["adaptive_reference"]["outcomes"]
               if r["signal_id"] == first["signal_id"])
    base_exit = next(r for r in baseline["progress"] if r["signal_id"] == first["signal_id"])
    assert base_exit["outcome_state"] == "STOP_OBSERVED"
    assert out["state"] == "TRAIL_OBSERVED"
    assert D(out["initial_stop"]) == D("18.65")
    assert D(out["stop"]) == D("22.65")
    assert D(out["exit_reference"]) == D("22.60")
    assert D(out["net_points"]) == D("1.80")
    assert out["target_observed"] is True
    report = summarize(challenger)
    assert report["both_exits_observed"] >= 1
    assert report["paired_improved"] >= 1
    assert report["unrestricted_lot_coverage"] is True
    assert report["execution"] == "NOT_MODELED"


def test_disconnect_censors_without_invented_exit(tmp_path):
    path = make_tape(tmp_path,[(D("19.50"),D("100.02"))],disconnect=True)
    result = replay(path,adaptive_policy=policy())
    out = result["adaptive_reference"]["outcomes"][0]
    assert out["state"] == "COVERAGE_INTERRUPTED"
    assert "exit_reference" not in out
    assert "net_points" not in out
    assert summarize(result)["both_exits_observed"] == 0


def test_structure_failure_can_exit_before_wide_hard_stop(tmp_path):
    path = make_tape(tmp_path,[(D("20.10"),D("99.90"))])
    result = replay(path,adaptive_policy=policy())
    out = result["adaptive_reference"]["outcomes"][0]
    assert out["state"] == "STRUCTURE_EXIT_OBSERVED"
    assert D(out["exit_reference"]) > D(out["initial_stop"])
    assert D(out["net_points"]) == D("-.70")
    assert out["days_to_expiry"] == 25


def test_hard_stop_observes_gap_price_not_nominal_stop(tmp_path):
    path = make_tape(tmp_path,[(D("18.00"),D("99.80"))])
    result = replay(path,adaptive_policy=policy())
    out = result["adaptive_reference"]["outcomes"][0]
    assert out["state"] == "STOP_OBSERVED"
    assert D(out["exit_reference"]) < D(out["initial_stop"])
    assert -D(out["net_rupees"]) > D(out["planned_risk_rupees"])


def test_recovery_is_not_automatically_guaranteed_by_wider_stop(tmp_path):
    path = make_tape(tmp_path,[(D("19.50"),D("100.02")),
                              (D("18.50"),D("100.01"))])
    result = replay(path,adaptive_policy=policy())
    out = result["adaptive_reference"]["outcomes"][0]
    assert out["state"] == "STOP_OBSERVED"
    assert out["target_observed"] is False
    assert D(out["net_points"]) < D("-2")
    assert summarize(result)["paired_worse"] == 1


@pytest.mark.parametrize("mode,expected",[
    ("wide_trail","COVERAGE_INTERRUPTED"),
    ("net_floor","TRAIL_OBSERVED"),
    ("target_delayed","TARGET_DELAYED_EXIT_OBSERVED"),
])
def test_profit_policy_separates_initial_room_from_target_protection(tmp_path,mode,expected):
    path = make_tape(tmp_path,[(D("21.80"),D("100.20")),
                               (D("21.65"),D("100.20"))])
    result = replay(path,adaptive_policy=Policy(D("500"),D(".15"),profit_mode=mode))
    row = result["adaptive_reference"]["outcomes"][0]
    assert D(row["initial_stop"]) == D("18.65")
    assert row["target_observed"]
    assert D(row["target_first_bid"]) == D("21.80")
    assert row["state"] == expected
    if mode != "wide_trail":
        assert D(row["exit_reference"]) == D("21.65")
        assert D(row["net_points"]) == D(".85")
        metrics = summarize(result)["profit_protection"]
        assert metrics["target_observed_then_below_one_net"] == 1
        assert metrics["net_one_point_exits"] == 0


def test_delayed_target_without_next_quote_is_censored(tmp_path):
    path = make_tape(tmp_path,[(D("21.80"),D("100.20"))],disconnect=True)
    result = replay(path,adaptive_policy=Policy(D("500"),D(".15"),profit_mode="target_delayed"))
    row = result["adaptive_reference"]["outcomes"][0]
    assert row["target_observed"]
    assert row["state"] == "COVERAGE_INTERRUPTED"
    assert "net_points" not in row


def test_invalid_profit_policy_rejected():
    with pytest.raises(ValueError):
        Policy(D("500"),D(".15"),profit_mode="guaranteed")
    with pytest.raises(ValueError):
        Policy(D("500"),D(".15"),target_exit_delay_ms=0)
