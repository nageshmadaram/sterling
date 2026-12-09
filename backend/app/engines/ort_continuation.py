"""Source-separated ORT continuation observations, never execution signals.

Noa #8741: OTE of large Model #1 / purge formation, no numerical cutoffs.
Noa #9615: KOD near an unfinished higher-timeframe target after TS/SMT/M1.
Sham (@SpeculatorFL), 2024-09-14: KOD is a late counter-move/Turtle Soup in
the second half of the CRT range, with entry after TS or order-block confirmation.
ICT OTE Primer: 62%, 70.5%, 79%. These ratios are SUPPORTING ICT, not Noa rules.
All exact geometry below is an explicit causal research mapping.
"""
from math import isfinite

ICT_RATIOS=(0.62,0.705,0.79)
PROFILE="SUPPORTING_CRT_ICT_NOT_NOA_VERIFIED"


def ote_levels(low,high,ratios=ICT_RATIOS):
    """Freeze the completed bullish premium formation; never re-anchor later."""
    if not all(isfinite(v) for v in (low,high,*ratios)) or not 0<low<high:
        raise ValueError("Invalid impulse")
    if len(ratios)!=3 or not 0<ratios[0]<ratios[1]<ratios[2]<1:
        raise ValueError("Invalid OTE profile")
    return tuple(round(high-(high-low)*r,8) for r in ratios)


def observations(parent,bars,cutoff):
    """Return observations attached to an existing ORT candidate.

    Both CE and PE are long premium series. A zone touch is not a fill.
    KOD is only a candidate: the 'last' pullback cannot be known prospectively.
    Parent target or invalidation ends the watch. Never bridge missing bars.
    """
    if parent.get("author_verified") is not False or parent.get("live_execution") is not False:
        raise ValueError("Reference-only parent required")
    confirm=parent["confirmation_minute"]
    sweep=parent.get("sweep_minute",parent["purge_minute"])
    primary_close=parent.get("model_one_closes",{}).get("primary")
    if primary_close is None:
        primary_close=confirm
    if not sweep<=primary_close<=confirm:
        return {"profile":PROFILE,"status":"INVALID_ANCHORS","events":[]}
    formation=[bars.get(m) for m in range(sweep,primary_close+5,5)]
    if not formation or any(b is None for b in formation):
        return {"profile":PROFILE,"status":"MISSING_FORMATION","events":[]}
    low=parent["stop"]
    high=max(b.high for b in formation)
    target=parent["target"]
    midpoint=(parent["range_low"]+parent["range_high"])/2
    if not 0<low<high<target:
        return {"profile":PROFILE,"status":"INVALID_ANCHORS","events":[]}
    upper,center,lower=ote_levels(low,high)
    out={"profile":PROFILE,"status":"WATCHING","impulse_low":low,
         "impulse_high":high,"ratios":list(ICT_RATIOS),
         "ote_upper":upper,"ote_center":center,"ote_lower":lower,
         "ote_size_qualification":"UNKNOWN_AUTHOR_SIZE_THRESHOLD",
         "midpoint":midpoint,"events":[]}
    # Earlier primary confirmation may precede the final correlated close.
    # Never retroactively label a continuation before the parent was available.
    midpoint_seen=any(b.close>midpoint for b in formation)
    pivot=None
    pivot_consumed=set()
    ote_seen=False
    prior=[]
    for m in range(confirm+5,cutoff,5):
        b=bars.get(m)
        if b is None:
            out["status"]="COVERAGE_GAP"
            break
        if b.low<=low or b.high>=target:
            out["status"]="PARENT_INVALIDATED_OR_TARGET_TOUCHED"
            break
        # Require an earlier closed bar beyond the midpoint. A same-bar
        # crossing and reversal has unknown intrabar order.
        if midpoint_seen and pivot and pivot.minute not in pivot_consumed and b.low<pivot.low<b.close:
            if midpoint<b.close<target:
                out["events"].append({"kind":"KOD_RESEARCH","minute":m,
                    "pivot_minute":pivot.minute,"swept_level":pivot.low,
                    "entry_reference":b.close,"invalidation_reference":b.low,
                    "target_reference":target,"author_verified":False,
                    "live_execution":False})
                pivot_consumed.add(pivot.minute)
        if not ote_seen and b.low<=upper and b.high>=lower:
            out["events"].append({"kind":"OTE_ZONE_TOUCH","minute":m,
                "zone_low":lower,"zone_high":upper,"center":center,
                "close":b.close,"author_verified":False,"live_execution":False})
            ote_seen=True
        if b.close>midpoint:
            midpoint_seen=True
        # A three-bar internal swing is confirmed only after its right-hand
        # candle closes. This operational definition is NOT supplied by Noa.
        prior.append(b)
        if len(prior)>=3:
            a,p,z=prior[-3:]
            if p.low<a.low and p.low<z.low and p.low>midpoint:
                pivot=p
    return out
