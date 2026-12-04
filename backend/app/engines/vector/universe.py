"""Bounded quote-only universe discovery with exact contract retention.

Only authenticated master/quote reads are used. This is not a full-market
coverage claim and it never creates orders, sessions, or fake quote data.
Explicit index aliases and option subscription budgets are research policy.
"""
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo
from . import _aware,_positive
from .kite_data import Underlying,ListedOption,listed_options,_stamp

IST=ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class Universe:
    bindings:tuple[Underlying,...]
    contracts:tuple[ListedOption,...]
    missing:tuple[str,...]
    known_at:datetime


async def discover_universe(client,*,stocks:tuple[str,...],indices:dict[str,str],
                            last_holding_dates:dict[str,object],
                            strikes_per_side:int,max_tokens:int,max_age_seconds:float,
                            active_entries,clock):
    """Resolve exact NSE/NFO identities and a bounded nearest-strike universe.

    Both CE and PE must be available. An active research reference is
    retained even outside the new-entry strike window. No absent or
    mismatched existing contract is substituted with a different contract.
    """
    from datetime import date
    if (not stocks and not indices or len(stocks)+len(indices)>128
            or len(set(stocks))!=len(stocks) or set(stocks)&set(indices)
            or len(set(indices.values()))!=len(indices)
            or set(stocks)&set(indices.values())
            or not all(isinstance(x,str) and x.strip() for x in (*stocks,*indices,*indices.values()))
            or type(strikes_per_side) is not int or not 1<=strikes_per_side<=10
            or type(max_tokens) is not int or not 3<=max_tokens<=512
            or not _positive(max_age_seconds)):
        raise ValueError("invalid research universe policy")
    start=clock()
    if not _aware(start):
        raise ValueError("unverified clock")
    today=start.astimezone(IST).date()
    if (set(last_holding_dates)!=set(stocks)|set(indices)
            or any(type(d) is not date or d<today for d in last_holding_dates.values())):
        raise ValueError("holding policy missing")
    nse=await client.get_apex_instrument_master("NSE")
    nfo=await client.get_apex_instrument_master("NFO")
    if not isinstance(nse,list) or not isinstance(nfo,list):
        raise ValueError("instrument master unavailable")
    bindings={}
    options={}
    missing=[]
    # Include surviving active references, even when removed from new watchlist.
    requested={s:(s,"STOCK") for s in stocks}
    requested.update({s:(alias,"INDEX") for s,alias in indices.items()})
    for _,e in active_entries:
        if e.last_holding_date is None:
            raise ValueError("legacy active reference requires reconciliation")
        if date.fromisoformat(e.last_holding_date)<today:
            continue
        if e.underlying not in requested:
            if e.asset!="STOCK":
                raise ValueError("active index alias missing")
            requested[e.underlying]=(e.underlying,"STOCK")
    for name,(family,asset) in sorted(requested.items()):
        ref=[r for r in nse if r.get("exchange")=="NSE" and r.get("tradingsymbol")==name
             and (r.get("segment")=="INDICES" if asset=="INDEX" else
                  (r.get("segment"),r.get("instrument_type"))==("NSE","EQ"))]
        if len(ref)!=1 or type(ref[0].get("instrument_token")) is not int or ref[0]["instrument_token"]<=0:
            missing.append(name+":MASTER")
            continue
        b=Underlying(name,ref[0]["instrument_token"],family,asset)
        chain=listed_options(b,nse,nfo,today)
        if not chain:
            missing.append(name+":CHAIN")
            continue
        bindings[name]=b
        options[name]=chain
    quotes=await client.get_quote(["NSE:"+s for s in sorted(bindings)]) if bindings else {}
    now=clock()
    if not _aware(now) or now.astimezone(IST).date()!=today or not isinstance(quotes,dict):
        raise ValueError("unverified discovery response")
    kept={}
    selected={}
    def retain(q):
        previous=selected.get(q.token)
        if previous is not None and previous!=q:
            raise ValueError("ambiguous option token across instrument families")
        selected[q.token]=q
    for name,b in bindings.items():
        if name not in last_holding_dates:
            continue
        row=quotes.get("NSE:"+name)
        if not isinstance(row,dict) or row.get("instrument_token")!=b.token:
            missing.append(name+":SPOT")
            continue
        stamp=_stamp(row.get("timestamp"))
        price=row.get("last_price")
        if (stamp is None or not stamp<=now or (now-stamp).total_seconds()>max_age_seconds
                or not _positive(price)):
            missing.append(name+":SPOT")
            continue
        holding=last_holding_dates[name]
        eligible=[q for q in options[name] if q.expiry>=holding
                  and (b.asset!="STOCK" or q.expiry>holding)]
        # Nearest eligible expiry with both sides; strike selection is explicit
        # research policy, not source-defined option selection.
        chosen=None
        for expiry in sorted({q.expiry for q in eligible}):
            sides=[sorted((q for q in eligible if q.expiry==expiry and q.side==side),
                          key=lambda q:(abs(q.strike-price),q.strike,q.token))[:strikes_per_side]
                   for side in ("CE","PE")]
            if all(sides):
                chosen=tuple(q for side in sides for q in side)
                break
        if chosen is None:
            missing.append(name+":HOLDING_CONTRACT")
            continue
        kept[name]=b
        for q in chosen:
            retain(q)
    for _,e in active_entries:
        if date.fromisoformat(e.last_holding_date)<today:
            continue
        b=bindings.get(e.underlying)
        if b is None or b.token!=e.underlying_token or b.asset!=e.asset:
            raise ValueError("active underlying identity unavailable")
        matching=[q for q in options[b.symbol] if q.token==e.token and q.symbol==e.contract
                  and q.side==e.side and q.expiry.isoformat()==e.expiry
                  and q.strike==e.strike and q.lot_size==e.lot_size]
        if len(matching)!=1:
            raise ValueError("active contract identity unavailable")
        kept[b.symbol]=b
        retain(matching[0])
    tokens={b.token for b in kept.values()}
    if len(tokens)!=len(kept) or tokens&set(selected) or len(tokens)+len(selected)>max_tokens:
        raise ValueError("subscription budget or identity conflict")
    if not kept or not selected:
        raise ValueError("no verified research instruments")
    return Universe(tuple(kept[k] for k in sorted(kept)),
                    tuple(selected[k] for k in sorted(selected)),tuple(sorted(missing)),now)
