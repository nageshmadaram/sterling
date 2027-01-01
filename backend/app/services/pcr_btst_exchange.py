"""Convert authorized exchange deliveries to account-scoped BTST context.

The private publisher supplies the source clock, completeness and coverage.
Never infer event clearance from an empty web response or a local file clock.
"""
import hashlib
import json
import re
from app.engines.pcr.sampled_replay import ReplayError,day

INDICES={("NIFTY","NFO"):("NSE",50),("SENSEX","BFO"):("BSE",30)}
SYMBOL=re.compile(r"[A-Z0-9&._-]{1,100}")
SCHEMA="sterling-btst-exchange-v1"


def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,allow_nan=False,
                                    separators=(",",":")).encode()).hexdigest()


def resolve(bundle,owner,account,name,exchange,plan,now):
    from app.services.pcr_mode_rotation import enrollment
    from app.services.pcr_foreground_btst import MAX_REVIEW_AGE_MS
    if "BTST" not in enrollment(owner,account):
        raise ReplayError("No account enrollment for automatic BTST")
    try:
        venue,count=INDICES[name,exchange]
        if bundle["schema"]!=SCHEMA or not isinstance(bundle["deliveries"],list):
            raise ValueError()
        feed,=[d for d in bundle["deliveries"] if d["index"]==name and d["exchange"]==venue]
        members,calendar=feed["membership"],feed["calendar"]
        if (not isinstance(feed["source_id"],str) or not feed["source_id"].strip()
                or members["effective_date"]!=day(now) or members["complete"] is not True
                or calendar["complete"] is not True or calendar["scope"]!="index_and_all_members"
                or not isinstance(members["rows"],list) or len(members["rows"])!=count
                or not isinstance(calendar["events"],list)
                or type(calendar["count"]) is not int or calendar["count"]!=len(calendar["events"])):
            raise ValueError()
        start,end=calendar["from_ms"],calendar["through_ms"]
        asof=calendar["asof_ms"]
        if (not all(type(t) is int for t in (start,end,asof,plan.exit_cutoff_ms))
                or not 0<start<=plan.entry_start_ms<=now<plan.exit_cutoff_ms<=end<4102444800000
                or not 0<=now-asof<=MAX_REVIEW_AGE_MS):
            raise ValueError()
        symbols=set()
        sector=[]
        for row in members["rows"]:
            symbol=row["symbol"]
            if (not SYMBOL.fullmatch(symbol) or symbol in symbols
                    or not isinstance(row["sector"],str) or not row["sector"].strip()):
                raise ValueError()
            symbols.add(symbol)
            if row["sector"]==feed["sector"]:
                sector.append(venue+":"+symbol)
        if len(sector)<2 or len(sector)==count:
            raise ValueError()
        for event in calendar["events"]:
            affected=event["symbol"]
            first,last=event["start_ms"],event["end_ms"]
            if (affected not in symbols and affected not in (name,"*")
                    or type(first) is not int or type(last) is not int or not 0<first<=last<4102444800000):
                raise ValueError()
            if first<=plan.exit_cutoff_ms and last>=plan.entry_start_ms:
                raise ReplayError("Scheduled event overlaps BTST window")
        return dict(owner=owner,account=account,underlying=name,exchange=exchange,
                    exchange_symbols=sorted(symbols),sector_members=sorted(sector),
                    reviewed_ms=asof,valid_until_ms=asof+MAX_REVIEW_AGE_MS,
                    event_status="clear",event_coverage_through_ms=end,
                    event_evidence_id=digest([feed["source_id"],calendar]),
                    membership_evidence_id=digest([feed["source_id"],members,feed["sector"]]))
    except (KeyError,TypeError,ValueError,OverflowError) as exc:
        if isinstance(exc,ReplayError):
            raise
        raise ReplayError("Incomplete or stale exchange delivery") from None


def map_members(master,venue,symbols):
    """Join exact exchange cash symbols only. Reject ambiguous and reused tokens."""
    wanted=set(symbols)
    mapped={}
    if not isinstance(master,list):
        raise ReplayError("Cash master unavailable")
    for row in master:
        if (not isinstance(row,dict) or row.get("exchange")!=venue or row.get("segment")!=venue
                or row.get("instrument_type")!="EQ" or row.get("tradingsymbol") not in wanted):
            continue
        token=row.get("instrument_token")
        key=venue+":"+row["tradingsymbol"]
        if key in mapped or type(token) is not int or not 0<token<2**53:
            raise ReplayError("Ambiguous exchange member")
        mapped[key]=token
    if len(mapped)!=len(symbols) or len(set(mapped.values()))!=len(mapped):
        raise ReplayError("Incomplete exchange membership mapping")
    return mapped
