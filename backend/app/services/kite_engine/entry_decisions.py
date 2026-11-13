"""Why automatic entry did (or did not) take each SuperTrend signal (audit UI-ST-03-1).

``service._make_place_cb._cb`` refuses an entry at many gates (drawdown breaker,
daily loss, health, session, risk caps, broker margin...). Each refusal was only a
free-text ``order_blocked`` line in the Engine Terminal, not linked to the signal row.

While ``_cb`` decides one row it runs inside :func:`scope`. The activity log tap
(:func:`note_log`, called from ``state.log``) collects what ``_cb`` says, and on exit
one structured decision is kept for that signal:

    outcome  entered | blocked | failed | not_taken
    code     the short classified reason (``trade_journal_narrative.classify_skip``)
    reason   one plain sentence for the board
    detail   the engine's own words

The board reads it back through :func:`annotate`, matched on underlying + direction +
signal bar time, so a decision from an older bar is never shown on a newer signal.
Durable evidence is the trade journal (``trade_journal_adapters.st_note_log`` records
every refusal as a skip, ``st_submitted`` every entry); this module only adds the
"no refusal was logged" case to it and keeps the latest decision in memory for the UI.

Observation only: nothing here can block, allow or alter an entry.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Dict, Iterator, List, Optional, Tuple

_logger = logging.getLogger(__name__)

#: Decisions kept per user (latest first out). Covers a full scan universe several times.
MAX_PER_USER = 600

ENTERED, BLOCKED, FAILED, NOT_TAKEN = "entered", "blocked", "failed", "not_taken"

#: The plain sentence for a decision with no logged refusal (``_cb`` returned silently:
#: this slot already holds an automatic position, or no tradable contract was found).
NOT_TAKEN_REASON = ("Automatic entry checked this signal and did not enter: this slot already "
                    "holds an automatic position, or no tradable contract was found.")

Key = Tuple[str, str, int]

_lock = threading.Lock()
_store: Dict[str, "OrderedDict[Key, Dict[str, Any]]"] = {}
_scope: ContextVar[Optional[Dict[str, Any]]] = ContextVar("kite_entry_decision_scope", default=None)


def _key(underlying: Any, direction: Any, ts_ms: Any) -> Optional[Key]:
    try:
        ts = int(ts_ms or 0)
    except (TypeError, ValueError):
        return None
    und = str(underlying or "").upper()
    if not und or ts <= 0:
        return None
    return und, str(direction or "").lower(), ts


def row_key(row: Any) -> Optional[Key]:
    return _key(getattr(row, "underlying", ""), getattr(row, "direction", ""),
                getattr(row, "timestamp_ms", 0))


def _classify(text: str) -> Tuple[str, str]:
    try:
        from app.services.trade_journal_narrative import classify_skip

        return classify_skip("supertrend", text)
    except Exception:  # noqa: BLE001 - classification is presentation only
        return "blocked", text


def record(uid: str, key: Key, decision: Dict[str, Any]) -> None:
    with _lock:
        book = _store.setdefault(uid, OrderedDict())
        book.pop(key, None)
        book[key] = decision
        while len(book) > MAX_PER_USER:
            book.popitem(last=False)


def get(uid: str, key: Optional[Key]) -> Optional[Dict[str, Any]]:
    if key is None:
        return None
    with _lock:
        hit = _store.get(uid, {}).get(key)
        return dict(hit) if hit else None


def clear(uid: Optional[str] = None) -> None:
    with _lock:
        if uid is None:
            _store.clear()
        else:
            _store.pop(uid, None)


def note_log(uid: str, kind: str, message: str) -> None:
    """Tap on ``state.log``: collect what ``_cb`` says about the row it is deciding."""
    sc = _scope.get()
    if not sc or sc.get("uid") != uid:
        return
    text = str(message or "")
    if kind == "order_placed":
        sc["placed"] = sc.get("placed") or text
    elif kind == "order_failed":
        sc.setdefault("failed", text)
    elif kind == "order_blocked" or (kind == "info" and "skipped" in text.lower()):
        # The first refusal is the gate that stopped the entry; ``_cb`` returns right after it.
        sc.setdefault("blocked", text)


def _decide(sc: Dict[str, Any], error: Optional[BaseException]) -> Dict[str, Any]:
    now = int(time.time() * 1000)
    base = {"decided_ms": now, "signal_ts_ms": sc["key"][2], "symbol": sc.get("symbol") or ""}
    if sc.get("placed"):
        return {**base, "outcome": ENTERED, "code": "entered",
                "reason": "Automatic entry sent an order for this signal.", "detail": sc["placed"]}
    if sc.get("blocked"):
        code, reason = _classify(sc["blocked"])
        return {**base, "outcome": BLOCKED, "code": code, "reason": reason, "detail": sc["blocked"]}
    if sc.get("failed") or error is not None:
        detail = sc.get("failed") or f"{type(error).__name__}: {error}"
        return {**base, "outcome": FAILED, "code": "order_failed",
                "reason": "Automatic entry tried this signal and failed; check the Engine Terminal.",
                "detail": detail}
    return {**base, "outcome": NOT_TAKEN, "code": "not_taken", "reason": NOT_TAKEN_REASON, "detail": ""}


def _journal_not_taken(uid: str, row: Any, decision: Dict[str, Any]) -> None:
    """A silent return logged nothing, so the journal had no skip for it. Record one."""
    try:
        from app.services import trade_journal as tj

        sig = f"{getattr(row, 'source', '')}:{getattr(row, 'timestamp_ms', '')}:{getattr(row, 'direction', '')}"
        und = str(getattr(row, "underlying", "") or "")
        tj.record_skip(uid=uid, strategy="supertrend", code="not_taken", reason=decision["reason"],
                       symbol=und, underlying=und, signal_id=sig,
                       context={"source": getattr(row, "source", None),
                                "signal_ts_ms": decision["signal_ts_ms"]})
    except Exception as exc:  # noqa: BLE001 - evidence must never reach the trading path
        _logger.debug("entry decision journal failed: %s", exc)


@contextmanager
def scope(uid: str, row: Any) -> Iterator[None]:
    """``with scope(uid, row): await _cb(row, item)``: keeps one decision for this signal."""
    key = row_key(row)
    if key is None:
        yield
        return
    legs = getattr(row, "legs", None) or []
    sc: Dict[str, Any] = {"uid": uid, "key": key,
                          "symbol": str(getattr(legs[0], "option_symbol", "") or "") if legs else ""}
    token = _scope.set(sc)
    error: Optional[BaseException] = None
    try:
        yield
    except BaseException as exc:  # noqa: BLE001 - recorded, then re-raised unchanged
        error = exc
        raise
    finally:
        try:
            _scope.reset(token)
        except Exception:  # noqa: BLE001
            pass
        try:
            decision = _decide(sc, error)
            record(uid, key, decision)
            if decision["outcome"] == NOT_TAKEN:
                _journal_not_taken(uid, row, decision)
        except Exception as exc:  # noqa: BLE001
            _logger.debug("entry decision not recorded: %s", exc)


def _candidate_keys(row: Any) -> List[Key]:
    out: List[Key] = []
    seen = set()
    stamps = [getattr(row, "timestamp_ms", 0)]
    for leg in getattr(row, "legs", None) or []:
        stamps += [getattr(leg, "signal_timestamp_ms", None), getattr(leg, "entry_timestamp_ms", None)]
    for ts in stamps:
        k = _key(getattr(row, "underlying", ""), getattr(row, "direction", ""), ts)
        if k is not None and k not in seen:
            seen.add(k)
            out.append(k)
    return out


def annotate(uid: str, rows: List[Any], *, auto_armed: bool) -> List[Any]:
    """Copies of ``rows`` with ``entry_decision`` set where one is known. Never mutates input.

    A fresh row with no decision while SuperTrend automatic entry is not armed says so,
    so "why did ALGO not take it?" always has an answer on the row itself.
    """
    out = []
    for row in rows:
        if getattr(row, "view_only", False) or getattr(row, "is_replay", False):
            out.append(row)
            continue
        found = [d for d in (get(uid, k) for k in _candidate_keys(row)) if d]
        decision = max(found, key=lambda d: d.get("decided_ms", 0)) if found else None
        if decision is None and not auto_armed and getattr(row, "is_fresh", False):
            decision = {"outcome": NOT_TAKEN, "code": "auto_off",
                        "reason": "SuperTrend automatic entry is off, so ALGO does not trade signals.",
                        "detail": "", "decided_ms": 0,
                        "signal_ts_ms": int(getattr(row, "timestamp_ms", 0) or 0), "symbol": ""}
        if decision is None:
            out.append(row)
            continue
        try:
            from app.engines.sterling_kite_engine.schemas import EntryDecision

            out.append(row.model_copy(update={"entry_decision": EntryDecision(**decision)}))
        except Exception:  # noqa: BLE001 - annotation must never blank the board
            out.append(row)
    return out
