"""The last broker funds reading for each live Kite account.

Every live ``get_margins`` call passes through here, so the doctor can report
an account in debit without calling the broker itself (a doctor that probes a
third party makes its own verdict depend on that party being up). Readings are
keyed by a hash of the API key, never the key itself, and written at most once
a minute unless the figures change.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import time
from typing import Any, Optional

log = logging.getLogger(__name__)

#: A reading older than this is not a current fact about the account.
MAX_AGE_S = 24 * 3600
_WRITE_EVERY_S = 60.0
_last_written: dict[str, tuple[float, tuple]] = {}


def _key(api_key: str) -> str:
    return "broker_funds_" + hashlib.sha256(api_key.encode()).hexdigest()[:16]


def _num(value: Any) -> Optional[float]:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _equity_segment(margins: Any) -> Optional[dict]:
    """``/user/margins`` nests segments; ``/user/margins/equity`` is the segment."""
    if not isinstance(margins, dict):
        return None
    seg = margins.get("equity") if isinstance(margins.get("equity"), dict) else margins
    return seg if "net" in seg or "available" in seg else None


def record(api_key: str, margins: Any, *, now: Optional[float] = None) -> None:
    """Remember the equity segment of a live margins response. Never raises."""
    try:
        seg = _equity_segment(margins)
        if not api_key or seg is None:
            return
        avail = seg.get("available") or {}
        reading = {
            "net": _num(seg.get("net")),
            "live_balance": _num(avail.get("live_balance", avail.get("cash"))),
            "opening_balance": _num(avail.get("opening_balance")),
        }
        t = time.time() if now is None else now
        key = _key(api_key)
        figures = tuple(reading.values())
        last = _last_written.get(key)
        if last and last[1] == figures and t - last[0] < _WRITE_EVERY_S:
            return
        from app.services import db

        db.set_config(key, json.dumps({**reading, "observed_ms": int(t * 1000)}))
        _last_written[key] = (t, figures)
    except Exception as exc:  # noqa: BLE001 - bookkeeping must never fail a margins read
        log.debug("broker funds reading not recorded: %s", exc)


def observed(api_key: str) -> Optional[dict]:
    """The last recorded reading for ``api_key``, or None if there is none."""
    from app.services import db

    raw = db.get_config_strict(_key(api_key), "")
    if not raw:
        return None
    data = json.loads(raw)
    return data if isinstance(data, dict) else None


def verdict(reading: Optional[dict], *, now: Optional[float] = None) -> tuple[Optional[bool], str]:
    """Doctor verdict for one reading: ``None`` means it cannot be judged."""
    if not reading:
        return None, "no live funds reading yet; open Kite → Funds or run a readiness check"
    age_s = (time.time() if now is None else now) - int(reading.get("observed_ms") or 0) / 1000
    if age_s > MAX_AGE_S or age_s < 0:
        return None, f"the last funds reading is {int(age_s // 3600)}h old"
    net, free = reading.get("net"), reading.get("live_balance")
    if net is None and free is None:
        return None, "the last funds reading had no balance figures"
    if net is not None and net < 0:
        return False, f"account in debit: net ₹{net:,.2f}; fund it before trading"
    if free is not None and free <= 0:
        return False, f"no free funds: available ₹{free:,.2f}; new entries cannot be margined"
    shown = free if free is not None else net
    return True, f"available ₹{shown:,.2f}, read {int(age_s // 60)}m ago"
