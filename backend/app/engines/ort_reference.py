"""Causal Indian ORT reference reconstruction (research/signal-only).

Primary evidence: Noa Telegram #1976, #2636, #7237, #10036, #11677,
#12023; ORT final PDF pp.2-5; NOA Trading Insight pp.2-3.
Not a verified author replica. No order placement or performance claims.
"""
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from math import isfinite
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
OPEN, ANCHOR, CLOSE = 555, 570, 930
QUARTERS = ((570,660),(660,750),(750,840),(840,930))
MANIPULATION_TIMES = (630,705,750,870)  # earlier classical model, not a later-model gate
VERSION = "ORT_REFERENCE_5"
LIMITATIONS = (
    "Model #1 body boundary, SMT measurement and entry price are reconstructed, not author-verified.",
    "Classical 1H/5M is a separate reconstruction: session-aligned hour, exact manipulation candle, 5-point SMT; author key-level selection remains unknown.",
    "HTF direction and exact OTE/KOD author settings are not formalized. Continuation observations use explicitly labelled supporting CRT/ICT research profiles.",
    "Previous-day quarters and two-SMT exceptions are separate research variants; exact historical fidelity remains unverified.",
    "Nearest listed expiry is a provisional policy; expiry-day decay and alternate expiry rules need author verification.",
    "GIFT Nifty is supplementary observed evidence; all-TS cross-index premium confirmation is not formalized.",
    "Q4 is observation only; source preference is Q2/Q3. No live execution.",
)


@dataclass(frozen=True)
class Bar:
    minute: int
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class Reference:
    name: str
    start: int
    end: int
    active_start: int
    model: str
    divergence: str
    minimum: float
    upper: float
    prior: bool = False
    manipulation: int | None = None


@dataclass(frozen=True)
class Contract:
    symbol: str
    token: int
    strike: float
    expiry: str
    side: str
    tick: float | None = None


def parse_bars(raw: dict, day: date, cutoff: int) -> dict[int, Bar]:
    """Parse broker candles; refuse invalid/duplicate closed observations."""
    candles = raw.get("candles") if isinstance(raw,dict) else None
    if not isinstance(candles,list):
        raise ValueError("Historical candles unavailable")
    result={}
    for row in candles:
        if not isinstance(row,(list,tuple)) or len(row)<5:
            raise ValueError("Malformed candle")
        stamp=datetime.fromisoformat(str(row[0]))
        if stamp.tzinfo is None:
            raise ValueError("Candle timezone unavailable")
        stamp=stamp.astimezone(IST)
        m=stamp.hour*60+stamp.minute
        if stamp.date()!=day or not OPEN<=m<CLOSE or m+5>cutoff:
            continue
        if stamp.second or stamp.microsecond or m%5 or m in result:
            raise ValueError("Unaligned or duplicate candle")
        o,h,l,c=map(float,row[1:5])
        if not all(isfinite(x) and x>0 for x in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:
            raise ValueError("Invalid OHLC")
        result[m]=Bar(m,o,h,l,c)
    return result


def segment(bars,start,end):
    """Half-open range with every expected closed observation; no forward fill."""
    if end<=start or any(m not in bars for m in range(start,end,5)):
        return []
    return [bars[m] for m in range(start,end,5)]


def bounds(rows):
    return min(b.low for b in rows),max(b.high for b in rows)


def references(m):
    """Later Indian ORT schedule. 30M anchor and opening-reference variants
    are explicit reconstructions. Preserve the published threshold bands."""
    if not OPEN<=m<CLOSE:
        return []
    if m<660:
        start=OPEN+((m-OPEN)//30)*30
        out=[Reference("Opening 15M",OPEN,ANCHOR,ANCHOR,"30M CRT","OPENING",4,5)] if m>=ANCHOR else []
        if start>=OPEN+30:
            out.insert(0,Reference("Previous 30M",start-30,start,start,"30M CRT","SMT",4,5))
        return out
    q=(m-ANCHOR)//90
    start=QUARTERS[q][0]
    out=[Reference(f"Q{q}",*QUARTERS[q-1],start,"90M ORT","SSMT",8,10)]
    if q>=2:
        out.append(Reference(f"Q{q-1}",*QUARTERS[q-2],start,"90M ORT","SMT",8,10))
    out.append(Reference("Opening 15M",OPEN,ANCHOR,start,"90M ORT","OPENING",8,10))
    return out


def previous_references(m):
    """Separate previous-session quarter variant (Noa #9128, #9734, #12474).
    Negative coordinates denote the previous trading session, not calendar day.
    Q4/earlier quarters are enumerated, not claimed equivalent to author choice.
    """
    if not OPEN<=m<CLOSE:
        return []
    return [Reference(f"Previous day Q{i+1}",a-1440,b-1440,OPEN,
                      "Previous-day ORT","PRIOR",8,10,True)
            for i,(a,b) in enumerate(QUARTERS)]


def with_previous(today,previous):
    return {**{m-1440:Bar(m-1440,b.open,b.high,b.low,b.close)
               for m,b in (previous or {}).items()},**today}


def classical_references(m):
    """Early May 1H/5M model (#709/710, #453, #143).
    Use the last fully closed 1H range as a candidate key level; actual
    author key-level selection and manipulation tolerance are unknown.
    The four exact five-minute start times are a disclosed research choice.
    """
    out=[]
    for t in MANIPULATION_TIMES:
        if not t<=m<=t+20:
            continue
        end=OPEN+((t-OPEN)//60)*60
        if end-60>=OPEN:
            out.append(Reference("Previous 1H",end-60,end,end,
                                 "Classical 1H CRT","CLASSICAL",5,5,False,t))
    return out


def candidate_references(m,include_previous=False):
    return references(m)+(previous_references(m) if include_previous else [])+classical_references(m)


def observed_since_reference(rows,ref,confirm):
    if not ref.prior:
        return segment(rows,ref.end,confirm+5)
    tail=segment(rows,ref.end,CLOSE-1440) if ref.end<CLOSE-1440 else []
    if ref.end<CLOSE-1440 and not tail:
        return []
    current=segment(rows,OPEN,confirm+5)
    return tail+current if current else []


def body_level(rows,purge,direction):
    p=rows.get(purge)
    if p is None:
        return None
    prev=rows.get(purge-5)
    level=max(p.open,p.close) if direction==1 else min(p.open,p.close)
    # Noa #10036: a purge close inside the preceding candle also needs its
    # body considered. The exact inclusive geometry is still a hypothesis.
    if prev and prev.low<=p.close<=prev.high:
        level=max(level,prev.open,prev.close) if direction==1 else min(level,prev.open,prev.close)
    return level


def model_one(rows,purge,confirm,direction):
    if not 5<=confirm-purge<=20:
        return False
    span=segment(rows,purge,confirm+5)
    if not span or purge-5 not in rows:
        return False
    level=body_level(rows,purge,direction)
    last=span[-1]
    return (level is not None and direction*(last.close-last.open)>0
            and direction*(last.close-level)>0
            and all(direction*(b.close-level)<=0 for b in span[1:-1]))


def first_model_close(rows,purge,through,direction):
    """Noa #11619: wait for each pair's closing candle; they need not close
    on the same bar. Five-candle formation limit remains #4717.
    """
    for m in range(purge+5,min(purge+20,through)+1,5):
        if model_one(rows,purge,m,direction):
            return m
    return None


def geometry(rows,ref,purge,direction):
    base=segment(rows,ref.start,ref.end)
    active=segment(rows,ref.active_start,purge+5)
    if not base or not active:
        return None
    low,high=bounds(base)
    al,ah=bounds(active)
    b=rows[purge]
    level=low if direction==1 else high
    extreme=al if direction==1 else ah
    gap=(extreme-level)*direction
    touched=b.low==al if direction==1 else b.high==ah
    extreme_minute=max(x.minute for x in active if (x.low==al if direction==1 else x.high==ah))
    kind="TS" if gap<0 and touched else "SMT" if gap>0 else "NONE"
    return {"kind":kind,"gap":round(gap,8),"low":low,"high":high,"extreme":extreme,
            "extreme_minute":extreme_minute}


def aligned_smt(rows,ref,primary,purge,direction):
    """Noa #11677: compare pair candles at the TS instrument's matching times.
    The selected reference extreme's earliest timestamp is a disclosed tie rule.
    Preserve full-range non-confirmation independently of this point measure.
    """
    base=segment(primary,ref.start,ref.end)
    if not base or purge not in rows:
        return None
    anchor=min(base,key=lambda b:(b.low,b.minute)).minute
    if anchor not in rows:
        return None
    old,new=rows[anchor],rows[purge]
    gap=(new.low-old.low) if direction==1 else (old.high-new.high)
    return {"anchor_minute":anchor,"points":round(gap,8)}


def reclaimed(g,b,direction):
    return g["low"]<b.close<g["high"]


def select_pair(spot,contracts,day):
    """Floor CE / ceiling PE from actual listed strikes; nearest common expiry
    and exact-strike equality are documented implementation choices."""
    if not isfinite(spot) or spot<=0:
        return None
    expiries=sorted({c.expiry for c in contracts if c.expiry>=day.isoformat()})
    if not expiries:
        return None
    expiry=expiries[0]
    ce=[c for c in contracts if c.expiry==expiry and c.side=="CE" and c.strike<=spot]
    pe=[c for c in contracts if c.expiry==expiry and c.side=="PE" and c.strike>=spot]
    if not ce or not pe:
        return None
    return max(ce,key=lambda c:c.strike),min(pe,key=lambda c:c.strike)


def evaluate(spot,ce,pe,pair,day,purge,confirm,ref,side,stats,*,gift=None):
    """Evaluate one candidate using only candles available by confirm close."""
    if not ref.end<=purge<confirm or purge<ref.active_start or confirm>=CLOSE:
        return None
    if ref not in candidate_references(confirm,ref.prior) or ref not in candidate_references(purge,ref.prior):
        return None
    if ref.manipulation is not None and purge!=ref.manipulation:
        return None
    if not all(purge in x and confirm in x for x in (spot,ce,pe)):
        stats["missing_aligned_candles"]+=1
        return None
    primary,opposite=(ce,pe) if side=="CE" else (pe,ce)
    contract=pair[0] if side=="CE" else pair[1]
    direction=1 if side=="CE" else -1
    own=geometry(primary,ref,purge,1)
    other=geometry(opposite,ref,purge,-1)
    index=geometry(spot,ref,purge,direction)
    if not own or not other or not index:
        stats["missing_range_candles"]+=1
        return None
    stats["range_checks"]+=1
    # #6203-6210 distinguish the Model #1 purge from the original range tap.
    # Enumerate a later adverse purge within the formation, without rewriting
    # the actual swept extreme. The 20-minute bound is a research mapping.
    sweep=own["extreme_minute"]
    later_purge=(own["gap"]<0 and 0<purge-sweep<=20
                 and primary[purge].close<primary[purge].open
                 and first_model_close(primary,sweep,purge,1) is None)
    if own["kind"]!="TS" and not later_purge:
        return None
    own["kind"]="TS"
    stats["premium_sweeps"]+=1
    if other["kind"]!="SMT":
        if other["kind"]==index["kind"]=="TS":
            stats["external_confirmation_required"]+=1
        return None
    if index["kind"]=="NONE" and index["gap"]<0 and 0<=purge-index["extreme_minute"]<=20:
        index["kind"]="TS"
    if index["kind"] not in ("TS","SMT"):
        return None
    # Noa #10199 permits two TS or two SMT configurations. A PE with
    # index TS is separately labelled as a symmetric reconstruction.
    aligned=aligned_smt(opposite,ref,primary,purge,-1)
    if aligned is None:
        stats["missing_aligned_candles"]+=1
        return None
    if aligned["points"]<ref.minimum or other["gap"]<ref.minimum:
        stats["below_smt_band"]+=1
        return None
    stats["smt_checks_passed"]+=1
    if not reclaimed(own,primary[confirm],1):
        return None
    if index["kind"]=="TS" and not reclaimed(index,spot[confirm],direction):
        return None
    primary_close=first_model_close(primary,purge,confirm,1)
    opposite_close=first_model_close(opposite,purge,confirm,-1)
    index_close=first_model_close(spot,purge,confirm,direction)
    primary_model=primary_close is not None
    opposite_model=opposite_close is not None
    index_model=index_close is not None
    other_now=geometry(opposite,ref,confirm,-1)
    index_now=geometry(spot,ref,confirm,direction)
    if not other_now or other_now["gap"]<ref.minimum or not index_now:
        return None
    if not primary_model:
        stats["primary_model_one_missing"]+=1
        return None
    # Strict model requires all three charts; #11620/#12489 allow a
    # separate two-SMT variant when Model #1 is not perfect across all.
    two_smt=index["kind"]=="SMT" and index_now["gap"]>0
    if opposite_model and index_model:
        if max(primary_close,opposite_close,index_close)!=confirm:
            return None
        variant=("STRICT_MODEL_ONE" if primary_close==opposite_close==index_close
                 else "STAGGERED_MODEL_ONE")
    elif two_smt and primary_close==confirm and ref.manipulation is None:
        variant="TWO_SMT_EXCEPTION"
        stats["two_smt_exception"]+=1
    else:
        stats["model_one_not_synchronized"]+=1
        return None
    symmetric_pe=side=="PE" and index["kind"]=="TS"
    observed=observed_since_reference(primary,ref,confirm)
    if not observed:
        stats["missing_range_candles"]+=1
        return None
    if any(b.high>=own["high"] for b in observed):
        stats["target_already_touched"]+=1
        return None
    current=segment(primary,sweep,confirm+5)
    if not current or any(b.low<own["extreme"] for b in current):
        return None
    entry=primary[confirm].close
    stop=own["extreme"]  # sweep invalidation reference, NOT executable SL fill
    target=own["high"]
    if not 0<stop<entry<target:
        return None
    at=datetime(day.year,day.month,day.day,confirm//60,confirm%60,tzinfo=IST)
    ts=int(at.timestamp()*1000)+300000
    gift_structure=None
    if gift:
        g=geometry(gift,ref,purge,direction)
        g_now=geometry(gift,ref,confirm,direction)
        if g and g_now:
            gift_structure={"kind":g["kind"],"gap":g["gap"],
                            "model_one":model_one(gift,purge,confirm,direction),
                            "nonconfirmation_at_close":g_now["gap"]>0}
    smt_points=min(aligned["points"],other["gap"],other_now["gap"])
    return {
        "id":f"{day}:{contract.token}:{purge}:{confirm}:{ref.start}:{ref.end}",
        "symbol":contract.symbol,"token":contract.token,"side":side,"strike":contract.strike,
        "expiry":contract.expiry,"timestamp_ms":ts,"purge_minute":purge,
        "confirmation_minute":confirm,"entry":entry,"stop":stop,"target":target,
        "spot_at_signal":spot[confirm].close,"range":ref.name,"range_low":own["low"],
        "opposite_token":pair[1].token if side=="CE" else pair[0].token,
        "opposite_strike":pair[1].strike if side=="CE" else pair[0].strike,
        "opposite_expiry":pair[1].expiry if side=="CE" else pair[0].expiry,
        "opposite_range_low":other["low"],"opposite_range_high":other["high"],
        "index_range_low":index["low"],"index_range_high":index["high"],
        "expiry_day":contract.expiry==day.isoformat(),
        "range_high":own["high"],"model":ref.model,"divergence":ref.divergence,
        "manipulation_minute":ref.manipulation,
        "classical_research":ref.manipulation is not None,
        "index_structure":index["kind"],"ce_structure":own["kind"] if side=="CE" else other["kind"],
        "pe_structure":own["kind"] if side=="PE" else other["kind"],
        "smt_points":smt_points,"smt_aligned_points":aligned["points"],
        "smt_anchor_minute":aligned["anchor_minute"],"smt_range_gap":other["gap"],
        "gift_structure":gift_structure,"variant":variant,
        "model_one_pairs":{"primary":primary_model,"opposite":opposite_model,"index":index_model},
        "model_one_closes":{"primary":primary_close,"opposite":opposite_close,"index":index_close},
        "sweep_minute":sweep,"later_purge_reference":later_purge,"symmetric_pe_reference":symmetric_pe,
        "prior_reference":ref.prior,
        "smt_minimum":ref.minimum,"smt_upper":ref.upper,
        "threshold_status":"UPPER_BAND_MET" if smt_points>=ref.upper else "WITHIN_STATED_BAND",
        "model_one_level":body_level(primary,purge,1),
        "entry_geometry":{
            "purge_open":primary[purge].open,"purge_high":primary[purge].high,
            "purge_low":primary[purge].low,"purge_close":primary[purge].close,
            "primary_confirmation_close":primary[primary_close].close,
            "primary_confirmation_open":primary[primary_close].open,
            "primary_confirmation_high":primary[primary_close].high,
            "primary_confirmation_low":primary[primary_close].low,
            "selection":"UNRESOLVED_AUTHOR_ENTRY_VARIANT",
            "reference_policy":"LAST_CORRELATED_CONFIRMATION_CLOSE",
            "intrabar_order":"UNKNOWN_FROM_OHLC"
        },
        "model_one_span":confirm-purge+5,
        "invalidation_pct":round(100*(entry-stop)/entry,4),
        "ote_kod_status":"SUPPORTING_RESEARCH_ONLY",
        "q4":confirm>=840,"state":"REFERENCE_CANDIDATE","author_verified":False,
        "live_execution":False,
    }


def replay(spot,contracts,histories,day,cutoff,*,previous_spot=None,previous_histories=None,gift=None,previous_gift=None):
    """Causal intraday replay using the exact contract selected at purge close."""
    signals={}
    missing=set()
    stats=Counter()
    include_previous=bool(previous_spot)
    all_spot=with_previous(spot,previous_spot)
    all_gift=with_previous(gift or {},previous_gift)
    all_histories={token:with_previous(rows,(previous_histories or {}).get(token)) for token,rows in histories.items()}
    if cutoff>=OPEN+5 and not segment(spot,OPEN,cutoff):
        missing.add("INDEX_HISTORY_GAP")
    for purge in sorted(spot):
        if purge+5>cutoff:
            continue
        refs=candidate_references(purge,include_previous)
        if not refs:
            continue
        pair=select_pair(spot[purge].close,contracts,day)
        if pair is None:
            missing.add("ATM_PAIR_UNAVAILABLE")
            continue
        ce,pe=(all_histories.get(c.token) for c in pair)
        if not ce or not pe:
            missing.add("OPTION_HISTORY_UNAVAILABLE")
            continue
        for confirm in range(purge+5,min(purge+20,cutoff-5)+1,5):
            for ref in refs:
                for side in ("CE","PE"):
                    row=evaluate(all_spot,ce,pe,pair,day,purge,confirm,ref,side,stats,gift=all_gift)
                    if row:
                        signals[row["id"]]=row
    grouped={}
    # Adjacent quarter / previous CRT is the documented primary target.
    # Retain alternate reference levels rather than silently substituting them.
    priority={"SSMT":0,"SMT":1,"OPENING":2,"PRIOR":3,"CLASSICAL":4}
    for row in sorted(signals.values(),key=lambda r:(r["timestamp_ms"],priority[r["divergence"]],r["id"])):
        key=(row["token"],row["timestamp_ms"],row["model"],row["variant"])
        if key in grouped:
            grouped[key]["alternate_references"].append(row["range"])
            grouped[key]["alternate_ranges"].append({
                "range":row["range"],"divergence":row["divergence"],
                "low":row["range_low"],"high":row["range_high"],
                "stop":row["stop"],"target":row["target"],
                "smt_points":row["smt_points"],
            })
        else:
            row["alternate_references"]=[]
            row["alternate_ranges"]=[]
            grouped[key]=row
    for row in grouped.values():
        subsequent=histories[row["token"]]
        from app.engines.ort_management import management
        row["management"]=management(row,subsequent,histories.get(row["opposite_token"],{}),
                                     spot,cutoff,first_model_close)
        row["outcome"]=row["management"]["fixed_range_outcome"]
        from app.engines.ort_continuation import observations
        row["continuation_research"]=observations(row,subsequent,cutoff)
        last=subsequent.get(cutoff-5)
        row["last_closed_price"]=last.close if last else None
    if stats["missing_aligned_candles"] or stats["missing_range_candles"]:
        missing.add("ALIGNED_CANDLE_COVERAGE_INCOMPLETE")
    return sorted(grouped.values(),key=lambda r:(r["timestamp_ms"],r["id"]),reverse=True),sorted(missing),dict(stats)
