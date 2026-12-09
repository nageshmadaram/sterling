"""Source-separated expiry-day and weekly-contract observations for ORT.

Noa #1162-1163: expiry-day direction from index; execute through premium.
Noa #11724-11725: ATM intraday, next-week expiry may serve weekly targets.
The exact index-led confirmation criteria and weekly strike choice are
undisclosed. Outputs are observations, never executable trade signals.
"""
from datetime import timedelta

from app.engines.ort_reference import (
    candidate_references, first_model_close, geometry, select_pair, segment,
)


def weekly_pair(spot,contracts,day):
    """Select actual listed next-calendar-week contracts, not a fabricated expiry.

    The earliest common eligible expiry and ATM floor/ceiling are explicit
    research choices; Noa only confirms the next-week expiry concept.
    """
    start=day+timedelta(days=7-day.weekday())
    end=start+timedelta(days=7)
    eligible=[c for c in contracts if start.isoformat()<=c.expiry<end.isoformat()]
    for expiry in sorted({c.expiry for c in eligible}):
        pair=select_pair(spot,[c for c in eligible if c.expiry==expiry],day)
        if pair:
            return {"status":"LISTED_PAIR","expiry":expiry,
                    "ce_symbol":pair[0].symbol,"pe_symbol":pair[1].symbol,
                    "ce_strike":pair[0].strike,"pe_strike":pair[1].strike,
                    "profile":"WEEKLY_CONTRACT_REFERENCE_NOT_ENTRY",
                    "author_verified":False}
    return {"status":"NO_LISTED_PAIR","profile":"WEEKLY_CONTRACT_REFERENCE_NOT_ENTRY",
            "author_verified":False}


def index_led(spot,gift,contracts,histories,day,cutoff):
    """Find expiry-day index TS + GIFT nonconfirmation + index body close.

    Structural nonconfirmation, prior-range selection and Model #1 geometry
    are research choices. Do not apply premium SMT thresholds to index
    points or manufacture a premium stop/target from the index range.
    """
    expiry_contracts=[c for c in contracts if c.expiry==day.isoformat()]
    result={"profile":"EXPIRY_INDEX_LED_RECONSTRUCTION",
            "status":"NOT_EXPIRY","observations":[],"author_verified":False}
    if not expiry_contracts:
        return result
    if not gift:
        return {**result,"status":"GIFT_UNAVAILABLE"}
    if not spot:
        return {**result,"status":"INDEX_UNAVAILABLE"}
    result["status"]="OBSERVED"
    if any(m not in gift for m in spot if m+5<=cutoff):
        result["status"]="PARTIAL"
    seen=set()
    for purge in sorted(spot):
        if purge+10>cutoff or purge not in gift:
            continue
        pair=select_pair(spot[purge].close,expiry_contracts,day)
        if not pair:
            result["status"]="PARTIAL"
            continue
        for ref in candidate_references(purge):
            if ref.manipulation is not None and purge!=ref.manipulation:
                continue
            for direction in (1,-1):
                own=geometry(spot,ref,purge,direction)
                other=geometry(gift,ref,purge,direction)
                if own is None or other is None:
                    result["status"]="PARTIAL"
                    continue
                if own["kind"]!="TS" or other["kind"]!="SMT":
                    continue
                confirm=first_model_close(spot,purge,cutoff-5,direction)
                if confirm is None or ref not in candidate_references(confirm):
                    continue
                current=geometry(gift,ref,confirm,direction)
                if current is None:
                    result["status"]="PARTIAL"
                    continue
                if current["gap"]<=0 or not own["low"]<spot[confirm].close<own["high"]:
                    continue
                target=own["high"] if direction==1 else own["low"]
                stop=own["extreme"]
                span=segment(spot,purge,confirm+5)
                earlier=segment(spot,ref.end,confirm+5)
                if not span or not earlier:
                    result["status"]="PARTIAL"
                    continue
                if direction==1:
                    if any(b.low<stop for b in span) or any(b.high>=target for b in earlier):
                        continue
                elif any(b.high>stop for b in span) or any(b.low<=target for b in earlier):
                    continue
                contract=pair[0 if direction==1 else 1]
                key=(contract.token,confirm,ref.name,ref.model)
                if key in seen:
                    continue
                seen.add(key)
                premium=histories.get(contract.token,{}).get(confirm)
                if premium is None:
                    result["status"]="PARTIAL"
                result["observations"].append({
                    "symbol":contract.symbol,"side":contract.side,"strike":contract.strike,
                    "expiry":contract.expiry,"range":ref.name,"model":ref.model,
                    "purge_minute":purge,"confirmation_minute":confirm,
                    "index_invalidation":stop,"index_target":target,
                    "index_close":spot[confirm].close,
                    "premium_close_reference":premium.close if premium else None,
                    "premium_stop":None,"premium_target":None,
                    "gift_structure":"SMT","author_verified":False,"live_execution":False,
                })
    return result
