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
VERSION = "ORT_REFERENCE_1"
LIMITATIONS = (
    "Model #1 body boundary, SMT measurement and entry price are reconstructed, not author-verified.",
    "HTF narrative, OTE, KOD, previous-day targets and alternate confirmation variants are not yet formalized.",
    "Nearest listed expiry is a provisional contract policy; GIFT Nifty and all-TS external confirmation are unavailable in this Kite scan.",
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
    kind="TS" if gap<0 and touched else "SMT" if gap>0 else "NONE"
    return {"kind":kind,"gap":round(gap,8),"low":low,"high":high,"extreme":extreme}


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


def evaluate(spot,ce,pe,pair,day,purge,confirm,ref,side,stats):
    """Evaluate one candidate using only candles available by confirm close."""
    if not ref.end<=purge<confirm or purge<ref.active_start or confirm>=CLOSE:
        return None
    if ref not in references(confirm) or ref not in references(purge):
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
    if own["kind"]!="TS":
        return None
    stats["premium_sweeps"]+=1
    if other["kind"]!="SMT":
        if other["kind"]==index["kind"]=="TS":
            stats["external_confirmation_required"]+=1
        return None
    if index["kind"] not in ("TS","SMT"):
        return None
    if side=="PE" and index["kind"]!="SMT":
        stats["undocumented_pe_index_variant"]+=1
        return None
    if other["gap"]<ref.minimum:
        stats["below_smt_band"]+=1
        return None
    stats["smt_checks_passed"]+=1
    if not reclaimed(own,primary[confirm],1):
        return None
    if index["kind"]=="TS" and not reclaimed(index,spot[confirm],direction):
        return None
    if not model_one(primary,purge,confirm,1) or not model_one(opposite,purge,confirm,-1):
        stats["model_one_not_synchronized"]+=1
        return None
    other_now=geometry(opposite,ref,confirm,-1)
    if not other_now or other_now["gap"]<ref.minimum:
        return None
    observed=segment(primary,ref.end,confirm+5)
    if not observed:
        stats["missing_range_candles"]+=1
        return None
    if any(b.high>=own["high"] for b in observed):
        stats["target_already_touched"]+=1
        return None
    current=segment(primary,purge,confirm+5)
    if not current or any(b.low<own["extreme"] for b in current):
        return None
    entry=primary[confirm].close
    stop=own["extreme"]  # sweep invalidation reference, NOT executable SL fill
    target=own["high"]
    if not 0<stop<entry<target:
        return None
    at=datetime(day.year,day.month,day.day,confirm//60,confirm%60,tzinfo=IST)
    ts=int(at.timestamp()*1000)+300000
    return {
        "id":f"{day}:{contract.token}:{purge}:{confirm}:{ref.start}:{ref.end}",
        "symbol":contract.symbol,"token":contract.token,"side":side,"strike":contract.strike,
        "expiry":contract.expiry,"timestamp_ms":ts,"purge_minute":purge,
        "confirmation_minute":confirm,"entry":entry,"stop":stop,"target":target,
        "spot_at_signal":spot[confirm].close,"range":ref.name,"range_low":own["low"],
        "range_high":own["high"],"model":ref.model,"divergence":ref.divergence,
        "index_structure":index["kind"],"ce_structure":own["kind"] if side=="CE" else other["kind"],
        "pe_structure":own["kind"] if side=="PE" else other["kind"],
        "smt_points":min(other["gap"],other_now["gap"]),
        "smt_minimum":ref.minimum,"smt_upper":ref.upper,
        "threshold_status":"UPPER_BAND_MET" if min(other["gap"],other_now["gap"])>=ref.upper else "WITHIN_STATED_BAND",
        "model_one_level":body_level(primary,purge,1),
        "q4":confirm>=840,"state":"REFERENCE_CANDIDATE","author_verified":False,
        "live_execution":False,
    }


def replay(spot,contracts,histories,day,cutoff):
    """Causal intraday replay using the exact contract selected at purge close."""
    signals={}
    missing=set()
    stats=Counter()
    if cutoff>=OPEN+5 and not segment(spot,OPEN,cutoff):
        missing.add("INDEX_HISTORY_GAP")
    for purge in sorted(spot):
        if purge+5>cutoff:
            continue
        refs=references(purge)
        if not refs:
            continue
        pair=select_pair(spot[purge].close,contracts,day)
        if pair is None:
            missing.add("ATM_PAIR_UNAVAILABLE")
            continue
        ce,pe=(histories.get(c.token) for c in pair)
        if not ce or not pe:
            missing.add("OPTION_HISTORY_UNAVAILABLE")
            continue
        for confirm in range(purge+5,min(purge+20,cutoff-5)+1,5):
            for ref in refs:
                for side in ("CE","PE"):
                    row=evaluate(spot,ce,pe,pair,day,purge,confirm,ref,side,stats)
                    if row:
                        signals[row["id"]]=row
    grouped={}
    # Adjacent quarter / previous CRT is the documented primary target.
    # Retain alternate reference levels rather than silently substituting them.
    priority={"SSMT":0,"SMT":1,"OPENING":2}
    for row in sorted(signals.values(),key=lambda r:(r["timestamp_ms"],priority[r["divergence"]],r["id"])):
        key=(row["token"],row["timestamp_ms"])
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
        outcome="OPEN_OR_UNOBSERVED"
        for m in range(row["confirmation_minute"]+5,cutoff,5):
            b=subsequent.get(m)
            if b is None:
                outcome="COVERAGE_GAP"
                break
            stop=b.low<=row["stop"]; target=b.high>=row["target"]
            if stop or target:
                outcome="AMBIGUOUS_SAME_BAR" if stop and target else "STOP_TOUCHED" if stop else "TARGET_TOUCHED"
                break
        row["outcome"]=outcome
        last=subsequent.get(cutoff-5)
        row["last_closed_price"]=last.close if last else None
    if stats["missing_aligned_candles"] or stats["missing_range_candles"]:
        missing.add("ALIGNED_CANDLE_COVERAGE_INCOMPLETE")
    return sorted(grouped.values(),key=lambda r:(r["timestamp_ms"],r["id"]),reverse=True),sorted(missing),dict(stats)
