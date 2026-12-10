"""Focused synthetic tests: not real market validation or author alignment."""
from datetime import date, timedelta

import pytest

from app.engines.ort_reference import Bar, Contract, classical_references
from app.engines.ort_expiry import index_led, weekly_pair
from app.engines.ort_htf import context, daily_rows

DAY=date(2026,9,11)


def test_classical_reference_is_closed_and_timed():
    assert not classical_references(625)
    ref=classical_references(630)[0]
    assert (ref.start,ref.end,ref.manipulation,ref.minimum)==(555,615,630,5)
    assert classical_references(650)==[ref]
    assert not classical_references(655)
    assert [classical_references(m)[0].manipulation for m in (630,705,750,870)]==[630,705,750,870]


def test_next_week_expiry_uses_actual_listed_pair():
    contracts=[Contract(f"NFO:TEST{d}{k}{s}",i+1,k,d,s)
               for i,(d,k,s) in enumerate((d,k,s) for d in ("2026-09-11","2026-09-17","2026-09-24")
                                          for k in (100,120) for s in ("CE","PE"))]
    pair=weekly_pair(110,contracts,DAY)
    assert pair["expiry"]=="2026-09-17"
    assert (pair["ce_strike"],pair["pe_strike"])==(100,120)
    assert not pair["author_verified"]
    assert weekly_pair(110,[c for c in contracts if c.expiry!="2026-09-17"],DAY)["status"]=="NO_LISTED_PAIR"


def test_index_led_expiry_does_not_fabricate_option_levels():
    spot={m:Bar(m,110,120,100,110) for m in range(555,660,5)}
    gift={m:Bar(m,210,220,200,210) for m in range(555,660,5)}
    spot.update({660:Bar(660,105,108,98,99),665:Bar(665,99,112,99,110)})
    gift.update({660:Bar(660,215,218,205,213),665:Bar(665,213,216,205,215)})
    cs=[Contract("NFO:TEST90CE",1,90,DAY.isoformat(),"CE"),
        Contract("NFO:TEST120PE",2,120,DAY.isoformat(),"PE")]
    result=index_led(spot,gift,cs,{1:{665:Bar(665,60,70,59,65)}},DAY,670)
    row=next(r for r in result["observations"] if r["range"]=="Q1")
    assert row["side"]=="CE" and row["premium_close_reference"]==65
    assert (row["index_invalidation"],row["index_target"])==(98,120)
    assert row["premium_stop"] is None and row["premium_target"] is None
    assert row["live_execution"] is False
    assert not index_led(spot,gift,cs,{},DAY,665)["observations"]
    assert index_led(spot,{},cs,{},DAY,670)["status"]=="GIFT_UNAVAILABLE"
    assert index_led(spot,gift,[],{},DAY,670)["status"]=="NOT_EXPIRY"


def is_regular(d):
    return d.weekday()<5


def fixture():
    a={};b={}
    d=date(2026,8,1)
    while d<DAY:
        if is_regular(d):
            a[d]=(110,120,100,110)
            b[d]=(210,220,200,210)
        d+=timedelta(days=1)
    return a,b,{555:Bar(555,110,115,95,105)},{555:Bar(555,210,218,205,215)}


def test_htf_uses_completed_daily_and_current_intraday_only():
    a,b,spot,peer=fixture()
    r=context(DAY,560,spot,peer,a,b,is_regular)
    assert r["status"]=="OBSERVED"
    assert all(p["low_nonconfirmation"] and not p["high_nonconfirmation"] for p in r["periods"])
    assert all(p["spot_current"]["low"]==95 for p in r["periods"])
    assert all(p["spot_prior"]["low"]==100 for p in r["periods"])
    assert not r["author_verified"]


def test_htf_missing_session_and_special_calendar_remain_unknown():
    a,b,spot,peer=fixture()
    del b[date(2026,9,2)]
    r=context(DAY,560,spot,peer,a,b,is_regular)
    assert r["status"]=="PARTIAL"
    assert r["periods"][0]["status"]=="INCOMPLETE_DAILY"
    assert "low_nonconfirmation" not in r["periods"][0]
    def special(d):
        if d==date(2026,9,2):
            raise ValueError("special")
        return is_regular(d)
    assert context(DAY,560,spot,peer,a,b,special)["periods"][0]["status"]=="CALENDAR_UNKNOWN_OR_SPECIAL"
    assert context(DAY,565,spot,peer,a,b,is_regular)["status"]=="INCOMPLETE_INTRADAY"


def test_daily_parser_excludes_current_day_and_rejects_duplicate():
    prior=["2026-09-10T00:00:00+05:30",100,120,90,110]
    today=["2026-09-11T00:00:00+05:30",110,130,100,120]
    assert list(daily_rows({"candles":[prior,today]},DAY))==[date(2026,9,10)]
    with pytest.raises(ValueError):
        daily_rows({"candles":[prior,prior]},DAY)


def test_monday_extremes_are_directional_references_not_targets():
    a,b,spot,peer=fixture()
    row=context(DAY,560,spot,peer,a,b,is_regular)["periods"][0]
    monday=row["monday_direction_reference"]
    assert monday["date"]=="2026-09-07"
    assert monday["role"]=="DIRECTION_PROBE_NOT_TARGET"
    assert monday["status"]=="OBSERVED"
    assert monday["spot_low"]==100 and monday["spot_low_broken"]
    assert not monday["spot_high_broken"] and not monday["peer_low_broken"]
    assert not monday["peer_high_broken"] and not monday["author_verified"]
    assert "target" not in monday


def test_monday_reference_never_substitutes_another_session():
    a,b,spot,peer=fixture()
    def monday_holiday(d):
        return is_regular(d) and d!=date(2026,9,7)
    r=context(DAY,560,spot,peer,a,b,monday_holiday)
    assert r["periods"][0]["monday_direction_reference"]["status"]=="MONDAY_NOT_REGULAR"
    monday_day=date(2026,9,7)
    r=context(monday_day,560,spot,peer,a,b,is_regular)
    assert r["periods"][0]["monday_direction_reference"]["status"]=="MONDAY_NOT_COMPLETED"


def test_htf_archive_replay_uses_frozen_calendar_and_detects_mismatch():
    from app.engines.ort_verify import replay_htf
    a,b,spot,peer=fixture()
    decisions={}
    def recorded_regular(d):
        decisions[d.isoformat()]=is_regular(d)
        return decisions[d.isoformat()]
    expected=context(DAY,560,spot,peer,a,b,recorded_regular)
    expected["peer_market"]="BANKNIFTY"
    evidence={
        "peer_market":"BANKNIFTY",
        "spot_daily":{d.isoformat():list(v) for d,v in a.items()},
        "peer_daily":{d.isoformat():list(v) for d,v in b.items()},
        "peer_intraday":[[m,x.open,x.high,x.low,x.close] for m,x in sorted(peer.items())],
        "calendar_decisions":decisions,
        "observation":expected,
    }
    payload={"htf_context_evidence":evidence}
    result=replay_htf(payload,DAY,560,spot)
    assert result["status"]=="HTF_REPLAY_MATCH"
    assert result["reconstructed"]==expected
    assert result["author_verified"] is False
    evidence["observation"]={**expected,"status":"CHANGED"}
    assert replay_htf(payload,DAY,560,spot)["status"]=="HTF_REPLAY_MISMATCH"
    del decisions["2026-09-07"]
    result=replay_htf(payload,DAY,560,spot)
    assert result["status"]=="HTF_INCOMPLETE_CALENDAR"
    assert result["missing_calendar_dates"]==["2026-09-07"]
    del evidence["calendar_decisions"]
    assert replay_htf(payload,DAY,560,spot)["status"]=="HTF_NOT_REPLAYABLE"


def test_htf_archive_replay_rejects_malformed_calendar():
    from app.engines.ort_verify import replay_htf
    _,_,spot,_=fixture()
    payload={"htf_context_evidence":{"calendar_decisions":{"2026-09-07":1}}}
    result=replay_htf(payload,DAY,560,spot)
    assert result["reason"]=="INVALID_ARCHIVED_EVIDENCE"
