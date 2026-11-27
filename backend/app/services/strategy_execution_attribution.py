"""Read-only execution attribution; the canonical journal and ledger remain authoritative.

This is a diagnostic projection, not an accounting rewrite, a broker read, or
a promotion gate. An order's origin and the owner of its cost basis are
different facts. In particular, shared average-cost P&L is not strategy P&L.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from app.services import db
from app.services.simulation.identity import is_sim_uid, is_sim_account_id, sim_account_id

IST = ZoneInfo("Asia/Kolkata")
STRATEGIES = {
    "sterling-kite": "supertrend",
    "supertrend": "supertrend",  # explicit canonical lane identity
    "gamma_move": "gamma_unwind",
    "snapback": "snapback",
    "ema_trend": "ema_trend",
}
GROUPS = ("supertrend", "gamma_unwind", "snapback", "ema_trend", "other", "unattributed")
MAX_ROWS = 20_000


def _scope(uid: str, account_id: str, start: date, end: date) -> tuple[int, int]:
    if not isinstance(uid, str) or not uid or uid.strip() != uid:
        raise ValueError("ATTRIBUTION_OWNER_REQUIRED")
    if not isinstance(account_id, str) or not account_id or account_id.strip() != account_id:
        raise ValueError("ATTRIBUTION_ACCOUNT_REQUIRED")
    if is_sim_uid(uid):
        if account_id != sim_account_id(uid):
            raise ValueError("ATTRIBUTION_ACCOUNT_SCOPE_MISMATCH")
    elif is_sim_account_id(account_id):
        raise ValueError("ATTRIBUTION_ACCOUNT_SCOPE_MISMATCH")
    if type(start) is not date or type(end) is not date or end < start or (end-start).days > 30:
        raise ValueError("ATTRIBUTION_RANGE_INVALID")
    return (int(datetime.combine(start, time.min, IST).timestamp()*1000),
            int(datetime.combine(end+timedelta(days=1), time.min, IST).timestamp()*1000))


def _rows(conn, sql: str, args: tuple) -> list[dict]:
    rows = conn.execute(sql + " LIMIT ?", (*args, MAX_ROWS+1)).fetchall()
    if len(rows) > MAX_ROWS:
        raise ValueError("ATTRIBUTION_RANGE_TOO_LARGE_NARROW_DATES")
    return [dict(row) for row in rows]


def _group(strategy_id: str) -> str:
    return STRATEGIES.get(strategy_id, "other") if strategy_id else "unattributed"


def _money(value) -> Decimal:
    if type(value) not in (int, float, str, Decimal):
        raise ValueError("ATTRIBUTION_INVALID_LEDGER_VALUE")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("ATTRIBUTION_INVALID_LEDGER_VALUE") from exc
    if not result.is_finite():
        raise ValueError("ATTRIBUTION_NONFINITE_LEDGER_VALUE")
    return result


def _fill_amounts(fill: dict) -> tuple[Decimal, Decimal, Decimal]:
    """Validate canonical fill invariants before accumulating diagnostics."""
    qty = fill["signed_quantity"]
    side = fill["side"]
    if type(qty) is not int or not qty or side != ("BUY" if qty > 0 else "SELL"):
        raise ValueError("ATTRIBUTION_INVALID_FILL_QUANTITY_OR_SIDE")
    price, fees = _money(fill["price"]), _money(fill["fees"])
    if price <= 0 or fees < 0:
        raise ValueError("ATTRIBUTION_INVALID_FILL_PRICE_OR_FEES")
    return price, fees, _money(fill["realized_delta"])


def _classify(fill: dict, matches: list[dict]) -> tuple[str, str, dict | None]:
    if not fill["order_id"] or not matches:
        return "unattributed", "NO_JOURNAL_ORDER_LINK", None
    if len(matches) != 1:
        return "unattributed", "AMBIGUOUS_JOURNAL_ORDER_LINK", None
    intent = matches[0]
    if any(fill[key] != intent[key] for key in ("uid", "account_id", "exchange", "symbol", "side")):
        return "unattributed", "JOURNAL_FILL_IDENTITY_MISMATCH", None
    if not intent["strategy_id"] or not intent["signal_id"] or not intent["generation_id"]:
        return "unattributed", "MISSING_SIGNAL_OR_GENERATION_IDENTITY", None
    return _group(intent["strategy_id"]), "EXACT_ORDER_AND_SIGNAL_LINK", intent


def fee_evidence_class(source: str) -> str:
    """Never equate a calculated charge or a source label with a contract note."""
    if not source:
        return "MISSING"
    if source in {"broker", "broker_calculated"}:
        return "BROKER_CALCULATION"
    if source == "VIRTUAL_EXCHANGE_MODEL_NOT_BROKER_FEES":
        return "VIRTUAL_MODEL"
    return "OTHER_UNVERIFIED_SOURCE"


def evidence_accounts(uid: str) -> dict:
    """List retained evidence accounts and registered real accounts for this owner."""
    if not uid or not db.is_available():
        raise RuntimeError("ATTRIBUTION_STORE_UNAVAILABLE")
    if is_sim_uid(uid):
        return {"accounts":[sim_account_id(uid)],"tenant_kind":"SIMULATION"}
    with db.connection() as conn:
        conn.execute("PRAGMA query_only=ON")
        rows = _rows(conn, """SELECT account_id FROM kite_order_intents WHERE uid=?
            UNION SELECT account_id FROM kite_execution_increments WHERE uid=?
            UNION SELECT account_id FROM kite_inventory WHERE uid=?
            UNION SELECT account_id FROM strategy_execution_attempts WHERE uid=?
            UNION SELECT account_id FROM kite_realized_pnl_events WHERE uid=?
            ORDER BY account_id""", (uid,uid,uid,uid,uid))
    from app.services.exchanges.kite import accounts
    retained = {row["account_id"] for row in rows
                if row["account_id"] and not is_sim_account_id(row["account_id"])}
    registered = {acct.id for acct in accounts.list_accounts(uid)
                  if not acct.is_paper and not accounts.is_sim_account(acct)}
    return {"accounts":sorted(retained|registered),"tenant_kind":"LIVE_TENANT"}


def build_report(uid: str, account_id: str, start: date, end: date) -> dict:
    """One consistent SQLite snapshot, bounded by requested IST dates.

    Intent counts are a creation-time cohort with current states. Fill counts
    are a ledger-day cohort, including orders originating before the range.
    Neither cohort is a count of opportunities, trades, or economic winners.
    """
    start_ms, stop_ms = _scope(uid, account_id, start, end)
    if not db.is_available():
        raise RuntimeError("ATTRIBUTION_STORE_UNAVAILABLE")
    with db.connection() as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        intents = _rows(conn, """SELECT intent_key,strategy_id,signal_id,generation_id,state,
            reconciliation_required,projection_pending,observed_quantity,order_id
            FROM kite_order_intents WHERE uid=? AND account_id=?
            AND created_ms>=? AND created_ms<? ORDER BY created_ms,intent_key""",
            (uid, account_id, start_ms, stop_ms))
        fills = _rows(conn, """SELECT id,uid,account_id,exchange,symbol,side,order_id,
            source,signed_quantity,price,fees,fees_source,realized_delta,day_iso,
            exchange_ts_ms,received_ts_ms,cumulative_quantity
            FROM kite_execution_increments WHERE uid=? AND account_id=?
            AND day_iso BETWEEN ? AND ? ORDER BY id""",
            (uid, account_id, start.isoformat(), end.isoformat()))
        # Join the full history by exact account/order identity, not by
        # symbol, tag prefix, signal substring or the date of intent creation.
        # Other-owner matches are never returned to the caller.
        linked = _rows(conn, """SELECT j.intent_key,j.uid,j.account_id,j.exchange,j.symbol,
            j.side,j.order_id,j.strategy_id,j.signal_id,j.generation_id,j.reconciliation_required,
            j.projection_pending,j.observed_quantity
            FROM kite_order_intents j WHERE j.account_id=? AND j.order_id<>''
            AND EXISTS (SELECT 1 FROM kite_execution_increments f
                WHERE f.uid=? AND f.account_id=j.account_id AND f.order_id=j.order_id
                AND f.day_iso BETWEEN ? AND ?) ORDER BY j.intent_key""",
            (account_id, uid, start.isoformat(), end.isoformat()))
        separate = _rows(conn, """SELECT source,pnl FROM kite_realized_pnl_events
            WHERE uid=? AND account_id=? AND day_iso BETWEEN ? AND ? ORDER BY event_key""",
            (uid, account_id, start.isoformat(), end.isoformat()))
        attempts = _rows(conn, """SELECT attempt_id,strategy_id,generation_id,signal_id,exchange,
            symbol,side,requested_quantity,exposure_effect,started_ms,finished_ms,outcome,
            reason_category,intent_key,order_id FROM strategy_execution_attempts
            WHERE uid=? AND account_id=? AND started_ms>=? AND started_ms<?
            ORDER BY started_ms,attempt_id""", (uid,account_id,start_ms,stop_ms))
        # Do not import unscoped legacy P&L events into the selected account.
        legacy_count = conn.execute("""SELECT COUNT(*) FROM kite_realized_pnl_events
            WHERE uid=? AND account_id='' AND day_iso BETWEEN ? AND ?""",
            (uid, start.isoformat(), end.isoformat())).fetchone()[0]

    by_order: dict[str, list[dict]] = {}
    for item in linked:
        by_order.setdefault(item["order_id"], []).append(item)
    summary = {key: {"intent_count":0,"intent_states":Counter(),
                     "reconciliation_required_intents":0,"projection_pending_intents":0,
                     "fill_increment_count":0,"exactly_linked_fill_increments":0,"fill_increments_without_fee_source":0,
                     "recorded_order_fees_inr":Decimal(0),"observed_turnover_inr":Decimal(0)}
               for key in GROUPS}
    for item in intents:
        group = _group(item["strategy_id"]) if item["signal_id"] and item["generation_id"] else "unattributed"
        row = summary[group]
        row["intent_count"] += 1
        row["intent_states"][item["state"]] += 1
        row["reconciliation_required_intents"] += bool(item["reconciliation_required"])
        row["projection_pending_intents"] += bool(item["projection_pending"])
    reasons = Counter()
    trace = []
    ledger_realized = Decimal(0)
    fee_classes = Counter()
    fee_amounts = defaultdict(Decimal)
    for fill in fills:
        price, fees, realized = _fill_amounts(fill)
        group, reason, intent = _classify(fill, by_order.get(fill["order_id"], []))
        reasons[reason] += 1
        row = summary[group]
        row["fill_increment_count"] += 1
        row["exactly_linked_fill_increments"] += intent is not None
        row["fill_increments_without_fee_source"] += not bool(fill["fees_source"])
        row["recorded_order_fees_inr"] += fees
        row["observed_turnover_inr"] += abs(fill["signed_quantity"])*price
        ledger_realized += realized
        fee_class = fee_evidence_class(fill["fees_source"])
        fee_classes[fee_class] += 1
        fee_amounts[fee_class] += fees
        trace.append({
            "increment_id":fill["id"],"order_id":fill["order_id"],"exchange":fill["exchange"],
            "symbol":fill["symbol"],"side":fill["side"],"day_iso":fill["day_iso"],
            "signed_quantity":fill["signed_quantity"],"source":fill["source"],
            "cumulative_quantity":fill["cumulative_quantity"],
            "price":str(price),"recorded_fees_inr":str(fees),
            "fee_source":fill["fees_source"] or None,"fee_evidence_class":fee_class,"exchange_ts_ms":fill["exchange_ts_ms"] or None,
            "received_ts_ms":fill["received_ts_ms"],"strategy_group":group,"link_status":reason,
            "intent_key":intent["intent_key"] if intent else None,
            "signal_id":intent["signal_id"] if intent else None,
            "generation_id":intent["generation_id"] if intent else None,
            "reconciliation_required":bool(intent["reconciliation_required"]) if intent else None,
            "projection_pending":bool(intent["projection_pending"]) if intent else None,
        })
    for row in summary.values():
        row["intent_states"] = dict(row["intent_states"])
        for key in ("recorded_order_fees_inr","observed_turnover_inr"):
            row[key] = str(row[key])
        row["strategy_realized_pnl_inr"] = None
    separate_sources = Counter(item["source"] or "UNSPECIFIED" for item in separate)
    return {
        "schema_version":1,"read_only":True,"promotion_eligible":False,
        "tenant_kind":"SIMULATION" if is_sim_uid(uid) else "LIVE_TENANT",
        "account_id":account_id,"start_day":start.isoformat(),"end_day":end.isoformat(),
        "strategies":summary,"fill_link_status_counts":dict(reasons),"fill_trace":trace,
        "intent_count":len(intents),"fill_increment_count":len(fills),
        "observed_data":bool(intents or fills or separate or attempts),
        "submission_attempts":{
            "coverage":"NOT_CAPTURED_SIMULATION_RESET_FENCE_REQUIRED" if is_sim_uid(uid)
                        else "BEST_EFFORT_RETURNED_CANONICAL_CALLS_ONLY",
            "count":len(attempts),
            "without_returned_intent_key":sum(not row["intent_key"] for row in attempts),
            "outcome_counts":dict(Counter(row["outcome"] for row in attempts)),
            "reason_counts":dict(Counter(row["reason_category"] for row in attempts)),
            "trace":attempts,
        },
        "fee_evidence":{
            "increment_counts_by_class":dict(fee_classes),
            "recorded_fees_inr_by_class":{k:str(v) for k,v in fee_amounts.items()},
            "contract_note_reconciliation":"NOT_ESTABLISHED",
            "scope":"SIGNED_LEDGER_INCREMENTS_ONLY",
        },
        "ledger_recorded_realized_delta_inr":str(ledger_realized),
        "separate_recorded_pnl_events":{"count":len(separate),"source_counts":dict(separate_sources),
            "recorded_pnl_inr":str(sum((_money(row["pnl"]) for row in separate),Decimal(0)))},
        "unscoped_legacy_pnl_event_count":legacy_count,
        "strategy_pnl_status":"UNATTRIBUTED_SHARED_COST_BASIS",
        "economic_status":"INCONCLUSIVE",
        "limitations":["Intent cohort uses creation date; fill cohort uses ledger day.",
            "Order linkage does not certify broker receipt, execution quality, campaign ownership or fee completeness.",
            "Shared inventory cost basis and separate P&L events are not allocated to strategies or summed together.",
            "Attempt evidence is best effort and starts at rollout. Exceptions, cancelled calls, pre-service rejections and unsubmitted opportunities are not represented.",
            "An invocation returning no intent key does not prove that no durable intent exists.",
            "No historical replay, model output or other tenant is pooled into this report."],
    }
