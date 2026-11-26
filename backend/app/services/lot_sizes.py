"""One place to answer "what was the lot size of <underlying> on <date>?".

Backtests, replays and simulations scale every quantity, invested figure and P&L linearly
with the lot size, so a stale literal (NIFTY 25 when the exchange says 65) rescales a whole
result by ~2.6x. Resolution order:

1. an explicit override from the caller (the user typed a lot size);
2. the **instrument master** (Kite NFO/BFO dump), which is the truth for contracts listed
   today — used for any trade dated on or after the latest revision we know of;
3. the **dated table** below for an index underlying on a past date, so a backtest over
   2024 sizes a 2024 trade with the 2024 lot size, not today's;
4. nothing. There is deliberately no "default 25": an unknown underlying with no master
   row is an error the caller must surface, not a number to guess.

The table only covers index underlyings, whose revisions are few and public (NSE/BSE
circulars). Single-stock lot sizes are revised every six months and must come from the
master. Each band is ``(effective_from, lot_size)``, newest first; ``effective_from`` is the
first contract/trade date the size applied to. Dates before the oldest band fall back to
the oldest band and are reported as ``"dated_table_pre_coverage"`` so a caller can flag it.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any, Dict, Iterable, Optional, Tuple

log = logging.getLogger(__name__)

SOURCE_OVERRIDE = "override"
SOURCE_MASTER = "instruments"
SOURCE_TABLE = "dated_table"
SOURCE_TABLE_PRE = "dated_table_pre_coverage"

# Display/quote names that mean the same F&O underlying.
_ALIASES = {
    "NIFTY 50": "NIFTY",
    "NIFTY50": "NIFTY",
    "NIFTY BANK": "BANKNIFTY",
    "NIFTY FIN SERVICE": "FINNIFTY",
    "NIFTY FINANCIAL SERVICES": "FINNIFTY",
    "NIFTY MID SELECT": "MIDCPNIFTY",
    "NIFTY MIDCAP SELECT": "MIDCPNIFTY",
    "NIFTY NEXT 50": "NIFTYNXT50",
    "BSE SENSEX": "SENSEX",
}

# Index lot sizes by effective date, newest first. Sources: NSE circulars for the
# 2024-04 / 2024-11 (SEBI minimum contract value) / 2025-12 revisions, and BSE's matching
# SENSEX / BANKEX revisions. Verify against the exchange circular before extending.
LOT_SIZE_HISTORY: Dict[str, Tuple[Tuple[date, int], ...]] = {
    "NIFTY": ((date(2025, 12, 30), 65), (date(2024, 11, 20), 75), (date(2024, 4, 26), 25)),
    "BANKNIFTY": ((date(2025, 12, 30), 35), (date(2024, 11, 20), 30), (date(2023, 7, 1), 15)),
    "FINNIFTY": ((date(2025, 12, 30), 60), (date(2024, 11, 20), 65), (date(2024, 4, 26), 25)),
    "MIDCPNIFTY": ((date(2025, 12, 30), 140), (date(2024, 11, 20), 120), (date(2024, 4, 26), 50)),
    "NIFTYNXT50": ((date(2024, 11, 20), 25),),
    "SENSEX": ((date(2024, 12, 23), 20), (date(2023, 5, 15), 10)),
    "BANKEX": ((date(2024, 12, 23), 30), (date(2023, 10, 16), 15)),
}


def canonical_underlying(symbol: str) -> str:
    """``"NSE:NIFTY 50"`` / ``"nifty 50"`` / ``"NIFTY"`` -> ``"NIFTY"``."""
    s = str(symbol or "").upper().strip()
    if ":" in s:
        s = s.rpartition(":")[2].strip()
    return _ALIASES.get(s, s)


def latest_revision(symbol: str) -> Optional[date]:
    bands = LOT_SIZE_HISTORY.get(canonical_underlying(symbol))
    return bands[0][0] if bands else None


def dated_lot_size(symbol: str, day: Optional[date] = None) -> Tuple[Optional[int], str]:
    """Lot size from the dated table and its source tag, or ``(None, "")`` if not covered."""
    bands = LOT_SIZE_HISTORY.get(canonical_underlying(symbol))
    if not bands:
        return None, ""
    day = day or date.today()
    for effective_from, size in bands:
        if day >= effective_from:
            return size, SOURCE_TABLE
    return bands[-1][1], SOURCE_TABLE_PRE


def resolve_lot_size(symbol: str, day: Optional[date] = None, *,
                     master: Optional[Dict[str, int]] = None,
                     override: Optional[int] = None) -> Tuple[Optional[int], str]:
    """``(lot_size, source)`` for ``symbol`` traded on ``day`` (default today).

    ``master`` maps canonical underlying -> lot size from the instrument master (current
    contracts). Returns ``(None, "")`` when nothing is known — never a guessed default.
    """
    if override and int(override) > 0:
        return int(override), SOURCE_OVERRIDE
    canon = canonical_underlying(symbol)
    day = day or date.today()
    master_size = (master or {}).get(canon)
    revision = latest_revision(canon)
    if master_size and (revision is None or day >= revision):
        return int(master_size), SOURCE_MASTER
    size, source = dated_lot_size(canon, day)
    if size:
        return size, source
    if master_size:
        # Not an index we track historically: the master is all there is.
        return int(master_size), SOURCE_MASTER
    return None, ""


def resolve_historical_lot_size(symbol: str, day: date, *,
                                override: Optional[int] = None) -> Tuple[Optional[int], str]:
    """Modelled underlying-level sizing only; never infer old contracts from today's master.

    The dated table is indicative, not a contract-level archive. During exchange
    revision transitions, expiry-specific lots can coexist. Pre-coverage and
    untracked symbols require an explicit research assumption.
    """
    from app.core.quantities import exact_quantity
    if override is not None:
        size = exact_quantity(override)
        if not size:
            raise ValueError("invalid_historical_lot_override")
        return size, SOURCE_OVERRIDE
    if type(day) is not date:
        raise ValueError("historical_lot_date_required")
    size, source = dated_lot_size(symbol, day)
    if source != SOURCE_TABLE:
        return None, source
    return size, source


async def master_lot_sizes(kite_client: Any, symbols: Iterable[str]) -> Dict[str, int]:
    """Canonical underlying -> lot size from the Kite NFO/BFO derivatives dump.

    One pass per exchange; each option row carries its underlying ``name`` and the
    contract's ``lot_size``. Best effort: any failure returns what was found (possibly
    nothing) and the caller falls back to the dated table.
    """
    wanted = {canonical_underlying(s) for s in symbols if s}
    found: Dict[str, int] = {}
    cache = getattr(kite_client, "_instruments", None) if kite_client is not None else None
    if not wanted or cache is None:
        return found
    for exchange in ("NFO", "BFO"):
        try:
            rows = await cache.load(exchange)
        except Exception as exc:  # noqa: BLE001
            log.info("Instrument master %s unavailable for lot sizes: %s", exchange, exc)
            continue
        for r in rows or ():
            if str(r.get("instrument_type", "")).upper() not in ("CE", "PE", "FUT"):
                continue
            name = canonical_underlying(str(r.get("name", "")))
            if name not in wanted or name in found:
                continue
            try:
                size = int(r.get("lot_size") or 0)
            except (TypeError, ValueError):
                continue
            if size > 0:
                found[name] = size
    return found


__all__ = [
    "LOT_SIZE_HISTORY", "SOURCE_OVERRIDE", "SOURCE_MASTER", "SOURCE_TABLE", "SOURCE_TABLE_PRE",
    "canonical_underlying", "latest_revision", "dated_lot_size", "resolve_lot_size",
    "master_lot_sizes", "resolve_historical_lot_size",
]
