"""Higher-timeframe price context for ORT, not a directional signal.

Noa #3413-3414, #9491, #12503-12507 describe HTF highs/lows, SMT, and
weekly/1H confirmation. Calendar week/month are descriptive observations,
not an asserted implementation of his undisclosed quarter boundaries.
"""
from datetime import date, datetime, timedelta
from math import isfinite

from app.engines.ort_reference import IST, OPEN, CLOSE, segment


def daily_rows(raw, day):
    """Only accept explicitly timestamped, completed daily OHLC."""
    if not isinstance(raw,dict) or not isinstance(raw.get("candles"),list):
        raise ValueError("Daily history unavailable")
    out={}
    for row in raw["candles"]:
        if not isinstance(row,(list,tuple)) or len(row)<5:
            raise ValueError("Malformed daily history")
        stamp=datetime.fromisoformat(str(row[0]))
        if stamp.tzinfo is None:
            raise ValueError("Daily candle timezone unavailable")
        d=stamp.astimezone(IST).date()
        if d>=day:
            continue
        o,h,l,c=map(float,row[1:5])
        if d in out or not all(isfinite(x) and x>0 for x in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:
            raise ValueError("Invalid or duplicate daily candle")
        out[d]=(o,h,l,c)
    return out


def _range(rows):
    return {"open":rows[0][0],"high":max(r[1] for r in rows),
            "low":min(r[2] for r in rows),"close":rows[-1][3]}


def _periods(day):
    week=day-timedelta(days=day.weekday())
    month=day.replace(day=1)
    return (("WEEK",week-timedelta(days=7),week),
            ("MONTH",(month-timedelta(days=1)).replace(day=1),month))


def _expected(start,end,is_regular):
    out=[]
    while start<end:
        if is_regular(start):
            out.append(start)
        start+=timedelta(days=1)
    return out


def context(day,cutoff,spot,peer,spot_daily,peer_daily,is_regular):
    """Describe matching period highs/lows; no author-specific entry or bias.

    The calendar callback must reject unknown or special sessions rather
    than silently claiming complete regular-session coverage.
    Current day always uses only closed five-minute bars, not today's daily bar.
    """
    result={"profile":"CALENDAR_RANGE_OBSERVATION_NOT_AUTHOR_QUARTERS",
            "as_of_minute":cutoff,"periods":[],"author_verified":False}
    if not OPEN+5<=cutoff<=CLOSE or cutoff%5:
        return {**result,"status":"INVALID_CUTOFF"}
    a=segment(spot,OPEN,cutoff)
    b=segment(peer,OPEN,cutoff)
    if not a or not b:
        return {**result,"status":"INCOMPLETE_INTRADAY"}
    current=(_range([(x.open,x.high,x.low,x.close) for x in a]),
             _range([(x.open,x.high,x.low,x.close) for x in b]))
    for label,previous_start,start in _periods(day):
        row={"period":label,"reference_start":previous_start.isoformat(),
             "current_start":start.isoformat(),"status":"INCOMPLETE_DAILY"}
        try:
            prior_dates=_expected(previous_start,start,is_regular)
            current_dates=_expected(start,day,is_regular)
        except (LookupError,ValueError):
            row["status"]="CALENDAR_UNKNOWN_OR_SPECIAL"
            result["periods"].append(row)
            continue
        if not prior_dates or any(d not in series for d in prior_dates+current_dates for series in (spot_daily,peer_daily)):
            result["periods"].append(row)
            continue
        prior=[_range([series[d] for d in prior_dates]) for series in (spot_daily,peer_daily)]
        now=[_range([series[d] for d in current_dates]+[(today["open"],today["high"],today["low"],today["close"])])
             for series,today in zip((spot_daily,peer_daily),current)]
        # Compare corresponding calendar ranges, not absolute index points.
        low_break=[n["low"]<p["low"] for n,p in zip(now,prior)]
        high_break=[n["high"]>p["high"] for n,p in zip(now,prior)]
        row.update(status="OBSERVED",spot_prior=prior[0],peer_prior=prior[1],
                   spot_current=now[0],peer_current=now[1],
                   low_nonconfirmation=low_break[0]!=low_break[1],
                   high_nonconfirmation=high_break[0]!=high_break[1],
                   spot_above_open=now[0]["close"]>now[0]["open"],
                   peer_above_open=now[1]["close"]>now[1]["open"])
        if label=="WEEK":
            # Noa, 2026-11-22: Monday extremes probe weekly direction,
            # not targets. Never substitute another weekday for Monday.
            monday={"date":start.isoformat(),"role":"DIRECTION_PROBE_NOT_TARGET",
                    "author_verified":False,"status":"MONDAY_NOT_COMPLETED"}
            if start<day:
                if start not in current_dates:
                    monday["status"]="MONDAY_NOT_REGULAR"
                elif start not in spot_daily or start not in peer_daily:
                    monday["status"]="MONDAY_DATA_MISSING"
                else:
                    sm,pm=spot_daily[start],peer_daily[start]
                    # Strict break, not equal touch; this is a descriptive
                    # geometry convention, not an author entry rule.
                    spot_after=_range([spot_daily[d] for d in current_dates if d>start]+[(current[0]["open"],current[0]["high"],current[0]["low"],current[0]["close"])])
                    peer_after=_range([peer_daily[d] for d in current_dates if d>start]+[(current[1]["open"],current[1]["high"],current[1]["low"],current[1]["close"])])
                    monday.update(status="OBSERVED",spot_high=sm[1],spot_low=sm[2],
                                  peer_high=pm[1],peer_low=pm[2],
                                  spot_high_broken=spot_after["high"]>sm[1],
                                  spot_low_broken=spot_after["low"]<sm[2],
                                  peer_high_broken=peer_after["high"]>pm[1],
                                  peer_low_broken=peer_after["low"]<pm[2])
            row["monday_direction_reference"]=monday
        result["periods"].append(row)
    result["status"]="OBSERVED" if all(r["status"]=="OBSERVED" for r in result["periods"]) else "PARTIAL"
    return result
