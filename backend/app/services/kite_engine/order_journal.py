"""Durable, fail-closed Kite order intents and immutable broker fill events."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite, isclose
import time
from typing import Any, Dict, List, Optional

from app.services import db

TERMINAL = {"FILLED", "REJECTED", "CANCELLED"}
UNRESOLVED = {"RESERVED", "SUBMITTING", "UNKNOWN", "SUBMITTED", "PARTIAL"}

CAPITAL_HOLD_STATES = tuple(sorted(UNRESOLVED))
_capital_hold_marks = ",".join("?" for _ in CAPITAL_HOLD_STATES)
CAPITAL_HOLD_FILTER = (
    f"(state IN ({_capital_hold_marks}) OR reconciliation_required=1 "
    "OR (projection_pending=1 AND observed_quantity>0))"
)


CAPITAL_EVIDENCE_MAX_AGE_MS = 60_000


@dataclass(frozen=True)
class Intent:
    intent_key: str
    uid: str
    account_id: str
    strategy_id: str
    generation_id: str
    signal_id: str
    exchange: str
    symbol: str
    side: str
    quantity: int
    tag: str
    state: str
    order_id: str
    payload: Dict[str, Any]
    error: str
    created_ms: int
    updated_ms: int
    capital_required: float = 0
    filled_quantity: int = 0
    filled_value: float = 0
    reconciliation_required: bool = False
    projection_pending: bool = False
    projection_version: int = 0
    capital_evidence_ms: Optional[int] = None
    capital_evidence_available: Optional[float] = None


@dataclass(frozen=True)
class Observation:
    intent: Intent
    accepted: bool
    delta_quantity: int = 0
    delta_value: float = 0
    reason: str = ""

    @property
    def reconciliation_required(self) -> bool:
        return self.intent.reconciliation_required

    @property
    def state(self) -> str:
        return self.intent.state


@contextmanager
def _transaction():
    _ready()
    with db._conn() as conn:
        conn.execute("PRAGMA synchronous=FULL")
        if conn.execute("PRAGMA synchronous").fetchone()[0] != 2:
            raise RuntimeError("durable_order_journal_full_sync_unavailable")
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _text(value: str, label: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"invalid_{label}")
    return value


def _quantity(value: int, *, zero: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < (0 if zero else 1):
        raise ValueError("invalid_quantity")
    return value


def _amount(value: float, label: str, *, zero: bool = False) -> float:
    if isinstance(value, bool):
        raise ValueError(f"invalid_{label}")
    value = float(value)
    if not isfinite(value) or value < 0 or (value == 0 and not zero):
        raise ValueError(f"invalid_{label}")
    return value


def _ready() -> None:
    if not db.is_available():
        raise RuntimeError("durable_order_journal_unavailable")


def _row(row) -> Intent:
    return Intent(
        intent_key=row["intent_key"], uid=row["uid"], account_id=row["account_id"],
        strategy_id=row["strategy_id"], generation_id=row["generation_id"],
        signal_id=row["signal_id"], exchange=row["exchange"], symbol=row["symbol"],
        side=row["side"], quantity=int(row["quantity"]), tag=row["tag"], state=row["state"],
        order_id=row["order_id"], payload=json.loads(row["payload_json"] or "{}"),
        error=row["error"], created_ms=int(row["created_ms"]), updated_ms=int(row["updated_ms"]),
        capital_required=float(row["capital_required"]), filled_quantity=int(row["observed_quantity"]),
        filled_value=float(row["observed_value"]), reconciliation_required=bool(row["reconciliation_required"]),
        projection_pending=bool(row["projection_pending"]), projection_version=int(row["projection_version"]),
        capital_evidence_ms=row["capital_evidence_ms"],
        capital_evidence_available=row["capital_evidence_available"])


def _get(conn, key: str) -> Intent:
    row = conn.execute("SELECT * FROM kite_order_intents WHERE intent_key=?", (key,)).fetchone()
    if row is None:
        raise KeyError(key)
    return _row(row)


def get(intent_key: str) -> Optional[Intent]:
    """Read one canonical intent by key without reserving or mutating it."""
    _ready()
    _text(intent_key, "intent_key")
    with db._conn() as conn:
        row = conn.execute(
            "SELECT * FROM kite_order_intents WHERE intent_key=?",
            (intent_key,),
        ).fetchone()
    return _row(row) if row is not None else None


def make_key(*, uid: str, account_id: str, strategy_id: str, generation_id: str,
             signal_id: str, exchange: str, symbol: str, side: str) -> str:
    # Configuration generation is metadata, not permission to execute a signal twice.
    values = (uid, account_id, strategy_id, signal_id, exchange, symbol, side)
    for label, value in zip(("uid", "account_id", "strategy_id", "signal_id", "exchange", "symbol", "side"), values):
        _text(value, label)
    if side not in {"BUY", "SELL"}:
        raise ValueError("invalid_side")
    return sha256(_json(["kite-intent-v2", *values]).encode()).hexdigest()


def _mode_admission(conn, *, uid, account_id, strategy_id, payload, now):
    policy = (payload or {}).get('mode_policy')
    if not policy:
        return
    from datetime import datetime
    from app.core.mode_execution import IST
    from app.core.horizon import canonical_mode, timeline_for
    mode = canonical_mode(policy['mode']).value
    limits = timeline_for(mode)
    day_start = int(datetime.fromtimestamp(now / 1000, IST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
    history = conn.execute('SELECT * FROM kite_order_intents WHERE uid=? AND account_id=? AND strategy_id=?',
                           (uid, account_id, strategy_id)).fetchall()
    today = 0
    active = set()
    for row in history:
        recorded = json.loads(row['payload_json'] or '{}').get('mode_policy') or {}
        if recorded.get('mode') != mode:
            continue
        if row['state'] in ('REJECTED', 'CANCELLED') and not row['observed_quantity']:
            continue
        if row['created_ms'] >= day_start:
            today += 1
        if row['state'] in UNRESOLVED or row['reconciliation_required'] or row['projection_pending']:
            active.add((row['exchange'], row['symbol']))
    if today >= limits.max_new_entries_per_session:
        raise ValueError('mode_daily_entry_limit')
    if strategy_id == 'sterling-kite':
        from app.services.kite_engine.positions import open_positions
        held = open_positions(uid)
        active.update((p.exchange, p.symbol) for p in held
                      if p.account_id == account_id and p.horizon_mode == mode)
    elif strategy_id == 'snapback':
        from app.services.snapback_live_positions import default_store
        held = default_store().open_positions(uid)
        active.update((p.option_exchange, p.option_symbol) for p in held
                      if p.account_id == account_id and (p.rules.get('mode_policy') or {}).get('mode') == mode)
    if len(active) >= limits.max_concurrent_positions:
        raise ValueError('mode_concurrent_position_limit')


def reserve(*, uid: str, account_id: str, strategy_id: str, generation_id: str,
            signal_id: str, exchange: str, symbol: str, side: str, quantity: int,
            payload: Optional[Dict[str, Any]] = None, capital_required: float = 0,
            available_capital: Optional[float] = None,
            capital_evidence_ms: Optional[int] = None) -> Intent:
    """Reserve immutable intent and pending account capital atomically.

    available_capital must be fresh broker evidence. Unresolved reservations are
    deducted conservatively while holding SQLite's account-wide write lock.
    """
    _quantity(quantity)
    _text(generation_id, "generation_id")
    capital_required = _amount(capital_required, "capital_required", zero=True)
    if capital_required and available_capital is None:
        raise ValueError("available_capital_required")
    if available_capital is not None:
        available_capital = _amount(available_capital, "available_capital", zero=True)
    if capital_evidence_ms is not None:
        _quantity(capital_evidence_ms)
        if capital_evidence_ms > int(time.time() * 1000):
            raise ValueError("capital_evidence_from_future")
    if payload is not None and not isinstance(payload, dict):
        raise ValueError("invalid_payload")
    encoded = _json(payload or {})
    key = make_key(uid=uid, account_id=account_id, strategy_id=strategy_id,
                   generation_id=generation_id, signal_id=signal_id, exchange=exchange,
                   symbol=symbol, side=side)
    with _transaction() as conn:
        now = int(time.time() * 1000)
        if capital_evidence_ms is not None and not (
                0 < capital_evidence_ms <= now
                and now - capital_evidence_ms <= CAPITAL_EVIDENCE_MAX_AGE_MS):
            raise ValueError("capital_evidence_expired")
        # Match legacy draft identities too; changing key encoding must not resend.
        rows = conn.execute("""SELECT * FROM kite_order_intents WHERE uid=? AND account_id=?
            AND strategy_id=? AND signal_id=? AND exchange=? AND symbol=? AND side=?""",
            (uid, account_id, strategy_id, signal_id, exchange, symbol, side)).fetchall()
        if rows:
            if len(rows) != 1:
                raise ValueError("ambiguous_existing_intents")
            existing = _row(rows[0])
            if (existing.quantity != quantity or _json(existing.payload) != encoded
                    or existing.capital_required != capital_required):
                raise ValueError("immutable_intent_conflict")
            if existing.state != "RESERVED" or capital_evidence_ms is None:
                return existing
            if (existing.capital_evidence_ms is None
                    or not 0 < existing.capital_evidence_ms <= now
                    or now - existing.capital_evidence_ms > CAPITAL_EVIDENCE_MAX_AGE_MS):
                raise ValueError("reserved_capital_evidence_expired")
        else:
            existing = None
            _mode_admission(conn, uid=uid, account_id=account_id, strategy_id=strategy_id,
                            payload=payload, now=now)
        if capital_required:
            # A projection can finish after this worker's capital snapshot.
            # Keep such fills in the admission sum even if another process has
            # already acknowledged projection. Same-ms evidence is ambiguous.
            filter_sql = CAPITAL_HOLD_FILTER
            params = [account_id, *CAPITAL_HOLD_STATES]
            if capital_evidence_ms is not None:
                filter_sql = f"({filter_sql} OR (observed_quantity>0 AND updated_ms>=?))"
                params.append(capital_evidence_ms)
            held = conn.execute(f"""SELECT COALESCE(SUM(capital_required),0)
                FROM kite_order_intents WHERE account_id=?
                AND {filter_sql} AND intent_key<>?""",
                [*params, existing.intent_key if existing is not None else key]).fetchone()[0]
            if not isfinite(held) or capital_required + held > available_capital:
                raise ValueError("insufficient_unreserved_capital")
        if existing is not None:
            return existing
        conn.execute("""INSERT INTO kite_order_intents
            (intent_key,uid,account_id,strategy_id,generation_id,signal_id,exchange,symbol,
             side,quantity,tag,state,payload_json,capital_required,created_ms,updated_ms,
             capital_evidence_ms,capital_evidence_available)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (key, uid, account_id, strategy_id, generation_id, signal_id, exchange,
             symbol, side, quantity, "ke" + key[:18], "RESERVED", encoded,
             capital_required, now, now, capital_evidence_ms,
             available_capital if capital_evidence_ms is not None else None))
        return _get(conn, key)


def claim_submission(intent_key: str) -> bool:
    """Only the winning durable RESERVED→SUBMITTING CAS may call the broker."""
    with _transaction() as conn:
        current = _get(conn, intent_key)
        if current.state != "RESERVED" or current.reconciliation_required:
            return False
        now = int(time.time() * 1000)
        # Timestamped live reservations must still be valid at the durable
        # send-ownership boundary, not just before acquiring the SQLite lock.
        # Untimestamped paper/legacy reservations retain their existing contract;
        # live execution_service independently requires timestamped evidence.
        if current.capital_evidence_ms is not None:
            evidence_ms = current.capital_evidence_ms
            available = current.capital_evidence_available
            if (not 0 < evidence_ms <= now
                    or now - evidence_ms > CAPITAL_EVIDENCE_MAX_AGE_MS
                    or available is None or not isfinite(available) or available < 0):
                return False
            if current.capital_required:
                # Include fills projected since this specific capital snapshot,
                # even if they are no longer in the active reservation set.
                held = conn.execute(f"""SELECT COALESCE(SUM(capital_required),0)
                    FROM kite_order_intents WHERE account_id=? AND intent_key<>?
                    AND ({CAPITAL_HOLD_FILTER} OR (observed_quantity>0 AND updated_ms>=?))""",
                    (current.account_id, intent_key, *CAPITAL_HOLD_STATES, evidence_ms)).fetchone()[0]
                if (not isfinite(held) or held < 0
                        or current.capital_required + held > available):
                    return False
        changed = conn.execute("""UPDATE kite_order_intents SET state='SUBMITTING',updated_ms=?
            WHERE intent_key=? AND state='RESERVED' AND reconciliation_required=0""",
            (now, intent_key)).rowcount
        return changed == 1


def cancel_unclaimed_reservation(intent_key: str, *, reason: str) -> bool:
    """Recovery may release only a reservation that no worker has claimed."""
    _text(reason, "reason")
    with _transaction() as conn:
        return conn.execute("""UPDATE kite_order_intents SET state='CANCELLED',
            error=?,updated_ms=? WHERE intent_key=? AND state='RESERVED'
            AND order_id='' AND observed_quantity=0 AND reconciliation_required=0""",
            (reason, int(time.time() * 1000), intent_key)).rowcount == 1


def settle_virtual_absence(snapshot: Intent) -> bool:
    """CAS a virtual UNKNOWN only; callers must prove complete virtual-book absence.

    Never settle a potentially in-flight SUBMITTING intent by elapsed time,
    or overwrite an ACK/fill/quarantine committed after the book read.
    """
    if (snapshot.state != "UNKNOWN" or snapshot.order_id
            or snapshot.filled_quantity or snapshot.filled_value
            or snapshot.reconciliation_required or snapshot.projection_pending):
        return False
    with _transaction() as conn:
        return conn.execute("""UPDATE kite_order_intents SET state='REJECTED',
            error=?,updated_ms=? WHERE intent_key=? AND uid=? AND account_id=?
            AND state='UNKNOWN' AND order_id='' AND observed_quantity=0
            AND observed_value=0 AND reconciliation_required=0 AND projection_pending=0
            AND projection_version=? AND updated_ms=? AND created_ms=?""",
            ("not found in the complete virtual order book; settled as not sent",
             int(time.time() * 1000), snapshot.intent_key, snapshot.uid, snapshot.account_id,
             snapshot.projection_version, snapshot.updated_ms, snapshot.created_ms)).rowcount == 1


def _check_order_id(conn, intent: Intent, order_id: str) -> str:
    if order_id:
        _text(order_id, "order_id")
    if intent.order_id and order_id and intent.order_id != order_id:
        raise ValueError("conflicting_broker_order_id")
    oid = order_id or intent.order_id
    if oid and conn.execute("""SELECT intent_key FROM kite_order_intents
            WHERE account_id=? AND order_id=? AND intent_key<>?""",
            (intent.account_id, oid, intent.intent_key)).fetchone():
        raise ValueError("broker_order_id_already_attributed")
    return oid


def transition(intent_key: str, state: str, *, order_id: str="", error: str="") -> Intent:
    state=state.upper()
    if state == "SUBMITTING":
        raise ValueError("use_claim_submission")
    if state in {"PARTIAL", "FILLED"}:
        raise ValueError("use_observe_order_for_fills")
    if state not in TERMINAL | UNRESOLVED:
        raise ValueError("invalid_intent_state")
    allowed={
      "RESERVED":{"CANCELLED"}, "SUBMITTING":{"SUBMITTED","UNKNOWN","REJECTED"},
      "UNKNOWN":{"SUBMITTED","REJECTED","CANCELLED"},
      "SUBMITTED":{"REJECTED","CANCELLED","UNKNOWN"},
      "PARTIAL":{"CANCELLED","UNKNOWN"}}
    with _transaction() as conn:
        intent = _get(conn, intent_key)
        current=intent.state
        if state != current and state not in allowed.get(current,set()):
            raise ValueError(f"invalid_intent_transition:{current}->{state}")
        oid = _check_order_id(conn, intent, order_id)
        if state == "SUBMITTED" and not oid:
            raise ValueError("submitted_order_id_required")
        conn.execute("UPDATE kite_order_intents SET state=?,order_id=?,error=?,updated_ms=? WHERE intent_key=?",
                     (state,oid,error,int(time.time()*1000),intent_key))
        return _get(conn, intent_key)


def unresolved(uid: str, account_id: Optional[str] = None) -> List[Intent]:
    _ready()
    marks = ",".join("?" for _ in UNRESOLVED)
    query = f"SELECT * FROM kite_order_intents WHERE uid=? AND (state IN ({marks}) OR reconciliation_required=1)"
    args = [uid, *sorted(UNRESOLVED)]
    if account_id is not None:
        query += " AND account_id=?"
        args.append(_text(account_id, "account_id"))
    with db._conn() as conn:
        rows = conn.execute(query + " ORDER BY created_ms", args).fetchall()
    return [_row(r) for r in rows]


def known_uids() -> List[str]:
    """Every user with durable canonical intent history.

    Exposure certification cannot discover users only from the position
    projection: an unresolved submission may exist before any position row was
    projected.  Read the journal itself and fail closed if it is unavailable.
    """
    _ready()
    with db._conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT uid FROM kite_order_intents "
            "WHERE uid IS NOT NULL AND TRIM(uid) <> '' ORDER BY uid"
        ).fetchall()
    return [str(row["uid"]) for row in rows]


def acknowledge(intent_key: str, order_id: str) -> Intent:
    """Bind the HTTP ACK without regressing a postback that arrived first."""
    _text(order_id, "order_id")
    with _transaction() as conn:
        current = _get(conn, intent_key)
        _check_order_id(conn, current, order_id)
        if current.state == "RESERVED":
            raise ValueError("unclaimed_acknowledgement")
        state = "SUBMITTED" if current.state in {"SUBMITTING", "UNKNOWN"} else current.state
        conn.execute("UPDATE kite_order_intents SET state=?,order_id=?,updated_ms=? WHERE intent_key=?",
                     (state, order_id, int(time.time() * 1000), intent_key))
        return _get(conn, intent_key)


def submission_uncertain(intent_key: str, error: str) -> Intent:
    """Timeout cannot erase stronger broker evidence delivered concurrently."""
    with _transaction() as conn:
        current = _get(conn, intent_key)
        if current.state == "SUBMITTING":
            conn.execute("UPDATE kite_order_intents SET state='UNKNOWN',error=?,updated_ms=? WHERE intent_key=?",
                         (error, int(time.time() * 1000), intent_key))
        return _get(conn, intent_key)


def find(*, uid: str, account_id: str, order_id: str = "", tag: str = "",
         exchange: str = "", symbol: str = "", side: str = "") -> Optional[Intent]:
    """Resolve within account+user; tag fallback recovers a lost acknowledgement.

    Supplied identity fields must all agree. Ambiguity is an explicit error.
    """
    _ready()
    _text(uid, "uid")
    _text(account_id, "account_id")
    if not order_id and not tag:
        return None
    with db._conn() as conn:
        rows = conn.execute("""SELECT * FROM kite_order_intents WHERE uid=? AND account_id=?
            AND ((?<>'' AND order_id=?) OR (?<>'' AND tag=?))""",
            (uid, account_id, order_id, order_id, tag, tag)).fetchall()
    if not rows:
        return None
    if len(rows) != 1:
        raise ValueError("ambiguous_order_identity")
    intent = _row(rows[0])
    for supplied, actual in ((order_id, intent.order_id), (tag, intent.tag),
                             (exchange, intent.exchange), (symbol, intent.symbol), (side, intent.side)):
        if supplied and actual and supplied != actual:
            raise ValueError("order_identity_conflict")
    return intent


def pending_projection(uid: str, account_id: Optional[str] = None) -> List[Intent]:
    """Include terminal orders whose latest evidence has not reached the registry."""
    _ready()
    query = "SELECT * FROM kite_order_intents WHERE uid=? AND projection_pending=1"
    args = [uid]
    if account_id is not None:
        query += " AND account_id=?"
        args.append(_text(account_id, "account_id"))
    with db._conn() as conn:
        return [_row(r) for r in conn.execute(query + " ORDER BY created_ms", args).fetchall()]


def quarantine_evidence(intent_key: str, *, order_id: str, reason: str) -> Intent:
    """Durably fence malformed evidence without manufacturing an observation."""
    _text(order_id, "order_id")
    _text(reason, "reason")
    with _transaction() as conn:
        current = _get(conn, intent_key)
        if current.order_id != order_id:
            raise ValueError("conflicting_broker_order_id")
        if not current.reconciliation_required:
            conn.execute("""UPDATE kite_order_intents
                SET reconciliation_required=1,error=?,projection_pending=1,
                    projection_version=projection_version+1,updated_ms=?
                WHERE intent_key=?""", (reason, int(time.time()*1000), intent_key))
        return _get(conn, intent_key)


def pending_charge_quotes(uid: str, account_id: str, limit: int = 50) -> list[Intent]:
    """Bounded terminal journal orders with ledger increments lacking a cost quote."""
    _ready()
    with db._conn() as conn:
        rows = conn.execute("""SELECT i.* FROM kite_order_intents i
            WHERE i.uid=? AND i.account_id=? AND i.strategy_id='sterling-kite'
              AND i.state IN ('FILLED','CANCELLED') AND i.reconciliation_required=0
              AND i.observed_quantity>0 AND EXISTS (
                  SELECT 1 FROM kite_execution_increments f
                  WHERE f.account_id=i.account_id AND f.uid=i.uid
                    AND f.symbol=i.symbol AND f.exchange=i.exchange AND f.order_id=i.order_id
                    AND (f.fees_source IS NULL OR f.fees_source=''))
            ORDER BY i.updated_ms DESC, i.intent_key LIMIT ?""",
            (uid, account_id, limit)).fetchall()
    return [_row(row) for row in rows]


def durable_projection_evidence(intent_key: str, *, require_pending: bool = True) -> Optional[Dict[str, Any]]:
    """Return original accepted broker evidence for the current pending version.

    Do not synthesize a broker event from journal totals: original identity and
    status must be present. Quarantined or nonterminal evidence is excluded
    because the broker may have moved beyond it.
    """
    _ready()
    with db._conn() as conn:
        current = _get(conn, intent_key)
        if (require_pending and not current.projection_pending) or current.reconciliation_required or current.state not in TERMINAL:
            return None
        expected = {"FILLED": "COMPLETE", "CANCELLED": "CANCELLED", "REJECTED": "REJECTED"}.get(current.state)
        if not expected or not current.order_id:
            return None
        row = conn.execute("""SELECT raw_json FROM kite_order_observations
            WHERE intent_key=? AND order_id=? AND broker_status=?
              AND filled_quantity=? AND filled_value=? AND disposition='accepted'
            ORDER BY received_ts_ms DESC LIMIT 1""",
            (intent_key, current.order_id, expected, current.filled_quantity, current.filled_value)).fetchone()
        if row is None:
            return None
        try:
            raw = json.loads(row["raw_json"])
            if (not isinstance(raw, dict) or raw.get("order_id") != current.order_id
                    or str(raw.get("status", "")).upper() != expected
                    or raw.get("tradingsymbol") != current.symbol
                    or raw.get("exchange") != current.exchange
                    or str(raw.get("transaction_type", "")).upper() != current.side
                    or _quantity(raw.get("quantity")) != current.quantity
                    or _quantity(raw.get("filled_quantity"), zero=True) != current.filled_quantity
                    or not isclose(_amount(raw.get("average_price"), "average_price", zero=not current.filled_quantity)
                                   * current.filled_quantity, current.filled_value,
                                   rel_tol=1e-10, abs_tol=1e-8)):
                return None
        except (TypeError, ValueError, KeyError, OverflowError):
            return None
        return raw


def mark_projected(intent_key: str, projection_version: int) -> bool:
    """Acknowledge exactly the saved registry snapshot, never a newer fill."""
    _quantity(projection_version, zero=True)
    with _transaction() as conn:
        _get(conn, intent_key)
        changed = conn.execute("""UPDATE kite_order_intents SET projection_pending=0,
            updated_ms=MAX(updated_ms,?)
            WHERE intent_key=? AND projection_version=? AND projection_pending=1
            AND reconciliation_required=0""",
            (int(time.time() * 1000), intent_key, projection_version)).rowcount
        return changed == 1


def observe_order(intent_key: str, *, status: str, order_id: str,
                  filled_quantity: int, average_price: float,
                  raw: Optional[Dict[str, Any]] = None) -> Observation:
    """Apply cumulative evidence once, then tell the operator what it meant."""
    observation = _observe_order(
        intent_key, status=status, order_id=order_id,
        filled_quantity=filled_quantity, average_price=average_price, raw=raw)
    try:  # alerting is never allowed to alter or fail journal evidence
        from app.services.notifications import system_alerts
        system_alerts.order_observed(observation)
    except Exception:  # noqa: BLE001
        pass
    return observation


def _observe_order(intent_key: str, *, status: str, order_id: str,
                   filled_quantity: int, average_price: float,
                   raw: Optional[Dict[str, Any]] = None) -> Observation:
    """Apply cumulative evidence once; never manufacture per-trade fills.

    Lower cumulative quantity is older evidence. Price corrections, impossible
    quantities/values or conflicting terminal evidence quarantine the intent.
    """
    _text(order_id, "order_id")
    filled_quantity = _quantity(filled_quantity, zero=True)
    average_price = _amount(average_price, "average_price", zero=(filled_quantity == 0))
    status = status.upper()
    allowed_statuses = {"OPEN", "COMPLETE", "CANCELLED", "REJECTED", "UPDATE", "TRIGGER PENDING",
        "PUT ORDER REQ RECEIVED", "VALIDATION PENDING", "OPEN PENDING", "MODIFY VALIDATION PENDING",
        "MODIFY PENDING", "CANCEL PENDING", "AMO REQ RECEIVED"}
    if status not in allowed_statuses:
        raise ValueError("unknown_broker_order_status")
    value = filled_quantity * average_price
    if not isfinite(value):
        raise ValueError("invalid_filled_value")
    fingerprint = sha256(_json([order_id, status, filled_quantity, average_price]).encode()).hexdigest()
    encoded_raw = _json(raw or {})
    with _transaction() as conn:
        current = _get(conn, intent_key)
        _check_order_id(conn, current, order_id)
        if conn.execute("SELECT 1 FROM kite_order_observations WHERE intent_key=? AND fingerprint=?",
                        (intent_key, fingerprint)).fetchone():
            return Observation(current, False, reason="duplicate")
        reason = "accepted"
        target = current.state
        delta_qty = filled_quantity - current.filled_quantity
        delta_value = value - current.filled_value
        if current.reconciliation_required:
            reason = "reconciliation_pending"
        elif current.state == "RESERVED":
            reason = "unclaimed_order_evidence"
        elif filled_quantity > current.quantity:
            reason = "overfilled_order"
        elif status == "COMPLETE" and filled_quantity != current.quantity:
            reason = "incomplete_complete_status"
        elif status == "REJECTED" and filled_quantity:
            reason = "rejected_order_has_execution"
        elif not filled_quantity and average_price:
            reason = "zero_fill_has_execution_price"
        elif status in {"CANCELLED", "REJECTED"} and delta_qty < 0:
            reason = "terminal_cumulative_quantity_regression"
        elif delta_qty < 0:
            reason = "older_cumulative_observation"
        elif delta_qty == 0 and not isclose(value, current.filled_value, rel_tol=1e-10, abs_tol=1e-8):
            reason = "cumulative_price_correction"
        elif delta_qty > 0 and delta_value <= 0:
            reason = "nonpositive_incremental_fill_value"
        elif current.state in TERMINAL:
            expected = {"COMPLETE": "FILLED", "CANCELLED": "CANCELLED", "REJECTED": "REJECTED"}.get(status)
            if delta_qty > 0 or (expected and expected != current.state):
                reason = "terminal_order_conflict"
            else:
                reason = "terminal_duplicate_or_older_status"
        else:
            target = ("FILLED" if status == "COMPLETE" else status if status in {"CANCELLED", "REJECTED"}
                      else "PARTIAL" if filled_quantity else "SUBMITTED")
        benign = {"accepted", "older_cumulative_observation", "terminal_duplicate_or_older_status"}
        conflict = reason not in benign
        now = int(time.time() * 1000)
        conn.execute("""INSERT INTO kite_order_observations
            (intent_key,fingerprint,order_id,broker_status,filled_quantity,filled_value,
             disposition,received_ts_ms,raw_json) VALUES (?,?,?,?,?,?,?,?,?)""",
            (intent_key, fingerprint, order_id, status, filled_quantity, value, reason, now, encoded_raw))
        if reason == "accepted":
            conn.execute("""UPDATE kite_order_intents SET state=?,order_id=?,observed_quantity=?,
                observed_value=?,updated_ms=?,projection_pending=1,
                projection_version=projection_version+1 WHERE intent_key=?""",
                (target, order_id, filled_quantity, value, now, intent_key))
        elif conflict:
            conn.execute("""UPDATE kite_order_intents SET reconciliation_required=1,error=?,
                order_id=?,updated_ms=?,projection_pending=1,
                projection_version=projection_version+1 WHERE intent_key=?""", (reason, order_id, now, intent_key))
        return Observation(_get(conn, intent_key), reason == "accepted",
            delta_qty if reason == "accepted" else 0, delta_value if reason == "accepted" else 0, reason)


def clear_for_tests(uid: str) -> None:
    with _transaction() as conn:
        conn.execute("DELETE FROM kite_order_observations WHERE intent_key IN (SELECT intent_key FROM kite_order_intents WHERE uid=?)", (uid,))
        conn.execute("DELETE FROM kite_fill_ledger WHERE uid=?",(uid,))
        conn.execute("DELETE FROM kite_order_intents WHERE uid=?",(uid,))


def record_fill(*, account_id: str, order_id: str, trade_id: str, uid: str,
                symbol: str, side: str, quantity: int, price: float, fees: float=0,
                exchange_ts_ms: int=0, raw: Optional[Dict[str, Any]]=None) -> bool:
    """Insert one immutable fill. False means exact broker execution already consumed."""
    _ready(); now=int(time.time()*1000)
    with db._conn() as conn:
        before=conn.total_changes
        conn.execute("""INSERT OR IGNORE INTO kite_fill_ledger
          (account_id,order_id,trade_id,uid,symbol,side,quantity,price,fees,
           exchange_ts_ms,received_ts_ms,raw_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
          (account_id,order_id,trade_id,uid,symbol,side,int(quantity),float(price),float(fees),
           int(exchange_ts_ms),now,json.dumps(raw or {},sort_keys=True)))
        return conn.total_changes > before
