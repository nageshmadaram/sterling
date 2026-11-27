"""Best-effort bounded diagnostic outcomes, not broker receipts or risk authority."""
from __future__ import annotations

import logging
import time
from uuid import uuid4

from app.services import db
from app.services.simulation.identity import is_sim_uid, is_sim_account_id, sim_account_id

log = logging.getLogger(__name__)
SUPPORTED = frozenset({"sterling-kite", "supertrend", "gamma_move", "snapback", "ema_trend"})
# Allowlisted categories only. Never persist arbitrary broker errors, tokens,
# exception strings, payloads, or credentials in a user-visible research report.
REASONS = (
    ("Invalid order quantity", "INVALID_QUANTITY_OR_SIDE"),
    ("Order prices and capital", "INVALID_PRICE_OR_CAPITAL"),
    ("Broker product identity", "PRODUCT_IDENTITY_UNKNOWN"),
    ("Order submission requires", "EXPOSURE_EFFECT_INVALID"),
    ("Risk check rejected", "RISK_REFUSAL"),
    ("Risk approval", "RISK_PROOF_INVALID"),
    ("Live entry orders are not permitted", "LIVE_ENTRY_REFUSED"),
    ("Snapback family gate unavailable", "STRATEGY_GATE_UNAVAILABLE"),
    ("Snapback live gate:", "STRATEGY_GATE_REFUSAL"),
    ("Fresh account-bound broker margin", "MARGIN_EVIDENCE_UNAVAILABLE"),
    ("Missing verified capital evidence", "CAPITAL_EVIDENCE_MISSING"),
    ("Positive capital commitment", "CAPITAL_COMMITMENT_INVALID"),
    ("Live-minimum envelope", "LIVE_ENVELOPE_REFUSED"),
    ("Journal reservation failed", "JOURNAL_RESERVATION_REFUSED"),
    ("Canonical intent requires reconciliation", "RECONCILIATION_REQUIRED"),
    ("Reserved live capital evidence", "CAPITAL_EVIDENCE_EXPIRED"),
    ("Could not claim submission", "SUBMISSION_CLAIM_REFUSED"),
    ("No authenticated broker client", "BROKER_CLIENT_UNAVAILABLE"),
    ("Broker client account identity", "BROKER_IDENTITY_MISMATCH"),
    ("Broker placement rejected", "BROKER_REJECTION"),
    ("Order not sent", "NOT_SENT"),
    ("Broker submission uncertain", "BROKER_OUTCOME_UNKNOWN"),
)
KNOWN_OUTCOMES = frozenset({
    "FILLED", "ACKNOWLEDGED", "SUBMITTED", "PARTIAL", "UNKNOWN", "REJECTED",
    "HALTED", "CANCELLED", "REJECTED_FEATURE_ACCESS", "REJECTED_RELEASE_AUTHORITY",
    "REJECTED_PRICE_RULES", "REJECTED_SHARED_RISK",
})


def _reason(status: str, error: str) -> str:
    if status.startswith("REJECTED_") and status in KNOWN_OUTCOMES:
        return status
    if not error:
        return "NO_ERROR_REPORTED"
    for prefix, category in REASONS:
        if isinstance(error, str) and error.startswith(prefix):
            return category
    return "OTHER_REPORTED_ERROR"


def _identity(value) -> str:
    return value if isinstance(value, str) and value and len(value) <= 512 and value == value.strip() else ""


def record_outcome(request, result, started_ms: int, *, attempt_id: str | None = None) -> bool:
    """Append an observed return. Failure must never rewrite an order outcome.

    Simulation writes are deliberately deferred until reset-generation fencing
    is integrated. Live tenant does not mean broker-confirmed execution.
    """
    if request.strategy_id not in SUPPORTED or not db.is_available():
        return False
    uid, account = _identity(request.uid), _identity(request.account_id)
    if not uid or not account or is_sim_uid(uid) or is_sim_account_id(account):
        return False
    generation, signal = _identity(request.generation_id), _identity(request.signal_id)
    exchange, symbol = _identity(request.exchange), _identity(request.symbol)
    if not all((generation, signal, exchange, symbol)):
        return False
    finished = int(time.time()*1000)
    if type(started_ms) is not int or not 0 < started_ms <= finished:
        return False
    raw_status = result.status
    status = raw_status if raw_status in KNOWN_OUTCOMES else "OTHER_OUTCOME"
    quantity = request.quantity if type(request.quantity) is int and 0 < request.quantity < 2**63 else None
    effect = getattr(request.exposure_effect, "value", request.exposure_effect)
    if effect not in {"INCREASE_EXPOSURE","REDUCE_EXPOSURE","CLOSE_POSITION",
                     "increase_exposure","reduce_exposure","close_position"}:
        effect = "UNVERIFIED"
    try:
        with db.connection() as conn:
            conn.execute("PRAGMA busy_timeout=100")
            conn.execute("PRAGMA synchronous=FULL")
            conn.execute("""INSERT INTO strategy_execution_attempts
              (attempt_id,uid,account_id,strategy_id,generation_id,signal_id,exchange,symbol,
              side,requested_quantity,exposure_effect,started_ms,finished_ms,outcome,reason_category,
              intent_key,order_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (attempt_id or uuid4().hex,uid,account,request.strategy_id,generation,signal,exchange,
               symbol,request.side if request.side in {"BUY","SELL"} else "INVALID",quantity,effect,
               started_ms,finished,status,_reason(status,result.error),
               _identity(result.intent_key),_identity(result.order_id)))
        return True
    except Exception:
        log.warning("Execution attempt evidence unavailable", exc_info=True)
        return False
