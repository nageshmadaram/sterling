"""Focused ORT reference semantics. Synthetic candles are not historical evidence."""
from collections import Counter
from datetime import date

import pytest

from app.engines.ort_reference import (
    Bar, Contract, body_level, evaluate, model_one, parse_bars, references,
    replay, select_pair,
)

DAY=date(2026,9,11)


def fixture():
    spot={m:Bar(m,110,120,100,110) for m in range(555,660,5)}
    ce={m:Bar(m,75,100,50,75) for m in range(555,660,5)}
    pe={m:Bar(m,75,100,50,75) for m in range(555,660,5)}
    spot.update({660:Bar(660,105,108,98,99),665:Bar(665,99,112,99,110)})
    ce.update({660:Bar(660,56,57,45,48),665:Bar(665,48,68,48,65)})
    pe.update({660:Bar(660,80,89,79,84),665:Bar(665,84,85,69,70)})
    contracts=[Contract("NFO:TEST90CE",1,90,"2026-09-17","CE"),
               Contract("NFO:TEST120PE",2,120,"2026-09-17","PE")]
    return spot,ce,pe,contracts


def test_time_windows():
    assert not references(565)
    assert references(630)[0].model=="30M CRT"
    assert references(660)[0].name=="Q1"
    assert [(r.name,r.divergence) for r in references(750)[:2]]==[("Q2","SSMT"),("Q1","SMT")]
    assert references(840)[0].name=="Q3"
    assert not references(930)


def test_actual_listed_floor_ce_ceiling_pe_and_common_expiry():
    cs=[Contract(f"X:{k}{s}",i+1,k,"2026-09-17",s)
        for i,(k,s) in enumerate((k,s) for k in (23200,23250,23300) for s in ("CE","PE"))]
    ce,pe=select_pair(23210,cs,DAY)
    assert (ce.strike,pe.strike)==(23200,23250)
    ce,pe=select_pair(23250,cs,DAY)
    assert (ce.strike,pe.strike)==(23250,23250)


def test_unfinished_candle_is_excluded():
    raw={"candles":[["2026-09-11T09:15:00+05:30",10,12,9,11,100],
                    ["2026-09-11T09:20:00+05:30",11,13,10,12,200]]}
    assert list(parse_bars(raw,DAY,560))==[555]
    with pytest.raises(ValueError):
        parse_bars({"candles":[raw["candles"][0]]*2},DAY,560)


def test_inside_purge_requires_previous_body_boundary():
    rows={655:Bar(655,80,90,60,70),660:Bar(660,74,76,55,65),
          665:Bar(665,65,79,64,78)}
    assert body_level(rows,660,1)==80
    assert not model_one(rows,660,665,1)
    rows[665]=Bar(665,65,83,64,82)
    assert model_one(rows,660,665,1)


def test_reference_candidate_uses_premium_range_and_completed_confirmation():
    spot,ce,pe,contracts=fixture()
    rows,missing,stats=replay(spot,contracts,{1:ce,2:pe},DAY,670)
    matches=[r for r in rows if r["side"]=="CE" and r["confirmation_minute"]==665]
    assert len(matches)==1
    row=matches[0]
    assert row["range"]=="Q1"
    assert (row["entry"],row["stop"],row["target"])==(65,45,100)
    assert row["smt_points"]==11
    assert not row["author_verified"] and not row["live_execution"]
    assert replay(spot,contracts,{1:ce,2:pe},DAY,665)[0]==[]


def test_no_smt_no_candidate_and_missing_candles_not_filled():
    spot,ce,pe,contracts=fixture()
    pe[660]=Bar(660,80,101,79,84)
    assert evaluate(spot,ce,pe,contracts,DAY,660,665,references(660)[0],"CE",Counter()) is None
    spot,ce,pe,contracts=fixture()
    del ce[600]
    assert evaluate(spot,ce,pe,contracts,DAY,660,665,references(660)[0],"CE",Counter()) is None


def test_same_bar_stop_and_target_is_not_a_claimed_win():
    spot,ce,pe,contracts=fixture()
    spot[670]=Bar(670,110,115,105,110)
    ce[670]=Bar(670,65,105,40,80)
    pe[670]=Bar(670,70,80,60,65)
    rows,_,_=replay(spot,contracts,{1:ce,2:pe},DAY,675)
    match=next(r for r in rows if r["side"]=="CE" and r["confirmation_minute"]==665)
    assert match["outcome"]=="AMBIGUOUS_SAME_BAR"
