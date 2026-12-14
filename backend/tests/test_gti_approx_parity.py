"""Synthetic comparator checks; these are NOT independent Pine evidence."""
import copy
import pytest
from app.engines import gti_approx_parity as p

DAY="2026-12-14"
SIGNAL=dict(side="CE",signal="A-close",zone="daily_demand",
    signal_at=DAY+"T10:00:00+05:30",status="CLOSED",entry=25000.,stop=24970.,
    target=25051.,exit_bar=DAY+"T10:05:00+05:30",exit_reason="TP",exit_price=25051.)
CONTEXT=dict(date=DAY,compression_count=1,bias=1,no_trade=False,skipped=0)

def fixture(monkeypatch):
    actual={**CONTEXT,"atr":100,"weekly_profile":[1,2,3],"signals":[dict(SIGNAL)]}
    monkeypatch.setattr(p,"replay",lambda *args,**kwargs:{"sessions":[actual]})
    return dict(schema=p.SCHEMA,settings="pine_v6_defaults",interval=5,
        reference_source="synthetic test only",as_of=DAY+"T15:30:00+05:30",
        bars=[[DAY+"T09:15:00+05:30",25000,25010,24990,25005,100]],
        expected_sessions=[{**CONTEXT,"signals":[dict(SIGNAL)]}])

def test_matching_fixture(monkeypatch):
    result=p.compare(fixture(monkeypatch))
    assert result["parity_pass"] and result["matched_signals"]==1
    assert result["reference_authenticity_independently_verified"] is False
    assert result["promotion_eligible"] is False

def test_missing_signal_cannot_pass(monkeypatch):
    d=fixture(monkeypatch)
    d["expected_sessions"][0]["signals"]=[]
    r=p.compare(d)
    assert not r["parity_pass"] and r["differences"][0]["field"]=="signal_count"

def test_level_mismatch_cannot_pass(monkeypatch):
    d=fixture(monkeypatch)
    d["expected_sessions"][0]["signals"][0]["target"]+=1
    r=p.compare(d)
    assert not r["parity_pass"] and r["differences"][0]["field"]=="target"

def test_missing_expected_field_rejected(monkeypatch):
    d=fixture(monkeypatch)
    del d["expected_sessions"][0]["signals"][0]["exit_bar"]
    with pytest.raises(ValueError,match="missing expected signal field"):
        p.compare(d)

def test_timezone_equivalence(monkeypatch):
    d=fixture(monkeypatch)
    d["expected_sessions"][0]["signals"][0]["signal_at"]=DAY+"T04:30:00+00:00"
    assert p.compare(d)["parity_pass"]


def test_no_signal_evidence_is_not_a_parity_pass(monkeypatch):
    d=fixture(monkeypatch)
    d["expected_sessions"][0]["signals"]=[]
    actual={**CONTEXT,"atr":100,"weekly_profile":[1,2,3],"signals":[]}
    monkeypatch.setattr(p,"replay",lambda *args,**kwargs:{"sessions":[actual]})
    r=p.compare(d)
    assert r["context_and_event_match"]
    assert not r["signal_evidence_present"] and not r["parity_pass"]
