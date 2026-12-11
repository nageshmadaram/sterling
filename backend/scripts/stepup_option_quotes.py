"""Frozen near-ATM option universe and observed top-of-book quote evidence.

Research only. Selection uses the current session instrument master and a
previously received underlying quote. No contract is selected retrospectively.
"""
from __future__ import annotations

from datetime import date
from math import isfinite
from typing import Any

from app.engines.stepup import STEPUP_UNIVERSE_42


def positive(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and isfinite(v) and v > 0


def choose_contracts(masters: dict[str, list], underlyings: dict, day: str, *, neighbors: int = 0, symbols=None, option_exchanges=None) -> dict[str, dict]:
    """Freeze ATM and optionally one adjacent listed pair on each side, same expiry."""
    if type(neighbors) is not int or neighbors not in (0, 1):
        raise ValueError("neighbors must be 0 or 1")
    allowed = tuple(STEPUP_UNIVERSE_42 if symbols is None else symbols)
    if not allowed or len(set(allowed)) != len(allowed):
        raise ValueError('invalid option selection universe')
    explicit = option_exchanges is not None
    exchanges = dict(option_exchanges) if explicit else {s: ('BFO' if s == 'SENSEX' else 'NFO') for s in allowed}
    if set(exchanges) != set(allowed) or any(e not in ('NFO','BFO') for e in exchanges.values()):
        raise ValueError('missing or invalid option exchange mapping')
    current = date.fromisoformat(day)
    by_symbol = {}
    for exchange, rows in masters.items():
        if exchange not in ("NFO", "BFO"):
            continue
        for r in rows:
            if not isinstance(r, dict):
                continue
            sym, kind = str(r.get("name", "")).upper(), r.get("instrument_type")
            if (sym not in exchanges or kind not in ("CE", "PE")
                    or exchange != exchanges[sym]
                    or r.get("exchange") != exchange or r.get("segment") != exchange + "-OPT"):
                continue
            try:
                expiry = date.fromisoformat(str(r.get("expiry"))[:10])
                strike = float(r["strike"])
                lot = int(r["lot_size"])
                token = int(r["instrument_token"])
            except (ValueError, TypeError, KeyError, OverflowError):
                continue
            tsym = str(r.get("tradingsymbol") or "")
            if (expiry < current if explicit else expiry <= current) or not positive(strike) or lot <= 0 or token <= 0 or not tsym:
                continue
            key = (expiry, strike)
            group = by_symbol.setdefault(sym, {}).setdefault(key, {})
            if kind in group:
                group[kind] = None  # ambiguous listing, never guess
                continue
            group[kind] = {"key": exchange + ":" + tsym, "symbol": sym, "side": kind,
                           "expiry": expiry.isoformat(), "strike": strike,
                           "lot_size": lot, "instrument_token": token}
    selected = {}
    for sym in allowed:
        spot = underlyings.get(sym, {}).get("last_price")
        if not positive(spot):
            continue
        candidates = [(key, pair) for key, pair in by_symbol.get(sym, {}).items()
                      if pair.get("CE") and pair.get("PE") and pair['CE']['lot_size'] == pair['PE']['lot_size']]
        if not candidates:
            continue
        primary, _ = min(candidates, key=lambda item: (item[0][0], abs(item[0][1] - spot), item[0][1]))
        same_expiry = sorted((k,pair) for k,pair in candidates if k[0]==primary[0])
        index = next(i for i,(k,_) in enumerate(same_expiry) if k==primary)
        for j in range(max(0,index-neighbors),min(len(same_expiry),index+neighbors+1)):
            _, pair = same_expiry[j]
            for contract in pair.values():
                extra = {"strike_offset": j-index} if neighbors else {}
                if contract["key"] in selected:
                    raise ValueError("ambiguous option key")
                selected[contract["key"]] = {**contract, "selection_spot": spot, **extra}
    if not explicit and len(selected)+len(allowed)>500:
        raise ValueError("quote batch exceeds research request bound")
    return selected


def summarize_option_quote(quote: Any) -> dict | None:
    """Preserve only observed quote and best displayed bid/ask, not inferred fills."""
    if not isinstance(quote, dict):
        return None
    depth = quote.get("depth")
    depth = depth if isinstance(depth, dict) else {}
    def best(side):
        levels = depth.get(side)
        if not isinstance(levels, list) or not levels or not isinstance(levels[0], dict):
            return {"price": None, "quantity": None}
        level = levels[0]
        return {"price": level.get("price"), "quantity": level.get("quantity")}
    return {**{k: quote.get(k) for k in ("last_price", "timestamp", "exchange_timestamp",
                                        "last_trade_time", "instrument_token", "volume", "oi")},
            "bid": best("buy"), "ask": best("sell")}
