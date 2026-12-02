"""Discover real listed stock options; never synthesize strikes or expiries.

Selection is a bounded research watchlist, not a full-market coverage claim.
Reference spots must be supplied by an independently timestamped quote source.
"""
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from .scanner import Contract, _decimal


@dataclass(frozen=True)
class Universe:
    contracts: tuple[Contract,...]
    stock_tokens: dict[str,int]
    eligible_contracts: int
    eligible_stocks: int


def discover(nse_rows, nfo_rows, spots, *, session_date: date,
             master_date: date, min_lot=1000, max_dte=35,
             strikes_per_side=2, max_tokens=512, bounded_selection=False):
    if master_date != session_date:
        raise ValueError("stale instrument master")
    for v in (min_lot,max_dte,strikes_per_side,max_tokens):
        if type(v) is not int or v<=0:
            raise ValueError("invalid universe limits")
    if max_tokens>512:
        raise ValueError("capture capacity exceeded")
    cash = {}
    for r in nse_rows:
        if (r.get("exchange"),r.get("segment"),r.get("instrument_type")) != ("NSE","NSE","EQ"):
            continue
        name,token = r.get("tradingsymbol"),r.get("instrument_token")
        if isinstance(name,str) and name and type(token) is int and token>0:
            if name in cash and cash[name]!=token:
                raise ValueError("ambiguous equity token")
            cash[name]=token
    groups={}
    seen={}
    for r in nfo_rows:
        name,side=r.get("name"),r.get("instrument_type")
        if (r.get("exchange"),r.get("segment"))!=("NFO","NFO-OPT") or side not in {"CE","PE"}:
            continue
        if name not in cash or name not in spots:
            continue
        expiry=r.get("expiry")
        if isinstance(expiry,datetime):
            expiry=expiry.date()
        elif isinstance(expiry,str):
            expiry=date.fromisoformat(expiry)
        if not isinstance(expiry,date) or not 1<=(expiry-session_date).days<=max_dte:
            continue
        lot,token=r.get("lot_size"),r.get("instrument_token")
        if type(lot) is not int or lot<min_lot:
            continue
        symbol=r.get("tradingsymbol")
        if type(token) is not int or token<=0 or token in cash.values() or not isinstance(symbol,str) or not symbol:
            raise ValueError("invalid contract identity")
        strike,tick,spot=(_decimal(r.get("strike")),_decimal(r.get("tick_size")),_decimal(spots[name]))
        if min(strike,tick,spot)<=0:
            raise ValueError("invalid price metadata")
        c=Contract(token,symbol,name,"NFO","NFO-OPT",side,expiry,strike,tick,lot)
        if token in seen:
            if seen[token]!=c:
                raise ValueError("conflicting token metadata")
            continue
        seen[token]=c
        groups.setdefault((name,side),[]).append((abs(strike-spot),c))
    selected={}
    for key,rows in groups.items():
        expiry=min(c.expiry for _,c in rows)
        nearest=sorted(((d,c) for d,c in rows if c.expiry==expiry),
                       key=lambda v:(v[0],v[1].strike,v[1].token))[:strikes_per_side]
        for _,c in nearest:
            selected[c.token]=c
    stock_tokens={c.underlying:cash[c.underlying] for c in selected.values()}
    if not selected:
        raise ValueError("no eligible listed stock options")
    if len(selected)+len(stock_tokens)>max_tokens:
        if not bounded_selection:
            raise ValueError("watchlist exceeds capture capacity; narrow the stock universe explicitly")
        # Keep complete stock groups (underlying and selected options) together.
        # Rotate the stable order by session date; this is bounded coverage, not
        # a claim of full-market scanning or a ranking by expected return.
        names = sorted(stock_tokens)
        pivot = session_date.toordinal() % len(names)
        by_stock = {}
        for c in selected.values():
            by_stock.setdefault(c.underlying, []).append(c)
        kept = {}
        kept_stocks = {}
        for name in names[pivot:] + names[:pivot]:
            contracts = by_stock[name]
            if len(kept) + len(kept_stocks) + len(contracts) + 1 <= max_tokens:
                kept.update({c.token:c for c in contracts})
                kept_stocks[name] = stock_tokens[name]
        if not kept:
            raise ValueError("capture capacity cannot fit any stock group")
        selected, stock_tokens = kept, kept_stocks
    return Universe(tuple(sorted(selected.values(),key=lambda c:c.token)),
                    stock_tokens,len(seen),len({c.underlying for c in seen.values()}))
