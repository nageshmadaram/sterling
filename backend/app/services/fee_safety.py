"""Missing broker charges cannot certify permission for another live entry.

Books known calculated broker charges with provenance. An absent/malformed quote
is pending, never zero. Refresh is read-only at the broker; reductions do not wait
for it. Gamma fees use separate additive events to avoid shared cost-basis mixing.
"""
from __future__ import annotations

import json
import logging
from math import isfinite, isclose
from datetime import datetime
from app.services import db
from app.core.quantities import exact_quantity
from app.services.broker_charge_evidence import binding, charge_quote_total, positive_price
from app.services.kite_engine import fill_ledger, state

log = logging.getLogger(__name__)


def _jobs(uid: str, account: str) -> list[dict]:
    day = fill_ledger.ist_today()
    start = int(datetime.fromisoformat(day + "T00:00:00+05:30").timestamp() * 1000)
    jobs = {}
    with db._conn() as conn:
        # Quote the latest cumulative evidence for the entire order, not
        # the last missing-fee increment (which may precede later fills).
        rows = conn.execute("""SELECT f.* FROM kite_execution_increments f
            WHERE f.uid=? AND f.account_id=?
            AND EXISTS(SELECT 1 FROM kite_execution_increments p
                WHERE p.uid=f.uid AND p.account_id=f.account_id AND p.order_id=f.order_id
                AND p.day_iso=? AND COALESCE(p.fees_source,'')='')
            AND f.cumulative_quantity=(SELECT MAX(q.cumulative_quantity)
                FROM kite_execution_increments q WHERE q.account_id=f.account_id
                AND q.uid=f.uid AND q.order_id=f.order_id)
            ORDER BY f.id""", (uid, account, day)).fetchall()
        for row in rows:
            quantity=exact_quantity(row["cumulative_quantity"])
            if not quantity:
                raise ValueError("invalid_fee_quantity")
            jobs[row["order_id"]] = dict(order_id=row["order_id"], exchange=row["exchange"],
                tradingsymbol=row["symbol"], transaction_type=row["side"], quantity=quantity,
                average_price=positive_price(row["cumulative_value"])/quantity,
                cumulative_value=row["cumulative_value"], product="", day=day, ledger=True)
        # Include Gamma entry charges as well as exit charges. These executions
        # deliberately do not enter the shared cost-basis ledger.
        rows = conn.execute("SELECT * FROM kite_order_intents WHERE uid=? AND account_id=? "
                            "AND strategy_id='gamma_move' AND observed_quantity>0 AND created_ms>=?",
                            (uid, account, start)).fetchall()
        for row in rows:
            oid = str(row["order_id"] or "")
            if not oid or conn.execute("SELECT 1 FROM kite_realized_pnl_events WHERE uid=? AND event_key=?",
                                      (uid, f"broker-fees:{account}:{oid}:{row['observed_quantity']}")).fetchone():
                continue
            if conn.execute("""SELECT 1 FROM kite_execution_increments
                    WHERE uid=? AND account_id=? AND order_id=? LIMIT 1""",
                    (uid,account,oid)).fetchone():
                # Gamma's separate P&L accounting and the signed ledger must
                # not both receive charges for one order.
                raise ValueError("fee_accounting_path_overlap")
            payload = json.loads(row["payload_json"] or "{}")
            jobs[oid] = dict(order_id=oid, exchange=row["exchange"], tradingsymbol=row["symbol"],
                transaction_type=row["side"], quantity=row["observed_quantity"],
                average_price=float(row["observed_value"]) / row["observed_quantity"],
                product=str(payload.get("product") or ""), day=day, ledger=False)
        prefix = f"gamma-unwind:{account}:"
        rows = conn.execute("SELECT event_key,day_iso FROM kite_realized_pnl_events WHERE uid=? AND day_iso=?",
                            (uid, day)).fetchall()
        for row in rows:
            key = str(row["event_key"])
            if not key.startswith(prefix):
                continue
            oid = key[len(prefix):]
            fee_prefix = f"broker-fees:{account}:{oid}:"
            if not conn.execute("SELECT 1 FROM kite_realized_pnl_events WHERE uid=? AND substr(event_key,1,?)=?",
                                (uid, len(fee_prefix), fee_prefix)).fetchone():
                if conn.execute("""SELECT 1 FROM kite_execution_increments
                        WHERE uid=? AND account_id=? AND order_id=? LIMIT 1""",
                        (uid,account,oid)).fetchone():
                    raise ValueError("fee_accounting_path_overlap")
                jobs.setdefault(oid, dict(order_id=oid, day=row["day_iso"], ledger=False))
    return list(jobs.values())


def admission_blocker(uid: str, account_id: str) -> tuple[str, str]:
    from app.services.simulation.identity import is_sim_uid
    if is_sim_uid(uid) or str(account_id).lower() == "paper":
        return "", ""
    try:
        if db.get_config_strict(f"fee_reconciliation_fault:{uid}:{account_id}"):
            return "fee_reconciliation_required", "Broker fee reconciliation failed"
        if _jobs(uid, account_id):
            return "broker_fees_pending", "Broker charges are incomplete; daily loss is still gross"
        return "", ""
    except Exception as exc:
        return "broker_fees_unreadable", f"Broker fee accounting cannot be established: {type(exc).__name__}"


async def refresh(client, uid: str, account_id: str) -> None:
    identity = binding(client)
    if identity[:2] != (False, account_id):
        return
    charges = getattr(client, "order_charges", None)
    if not callable(charges):
        return
    try:
        jobs = _jobs(uid, account_id)
        if not jobs:
            db.set_config_strict(f"fee_reconciliation_fault:{uid}:{account_id}", "")
            return
        orders = None
        for job in jobs:
            oid = job["order_id"]
            # Ledger raw evidence and the durable journal identify the order;
            # missing product/history is obtained by exact id, never field matches.
            if not job.get("product"):
                if orders is None:
                    orders = await client.get_orders()
                    if binding(client) != identity:
                        raise ValueError("fee_account_binding_changed")
                    if not isinstance(orders, list):
                        return
                matches = [o for o in orders if isinstance(o, dict) and str(o.get("order_id")) == oid]
                if len(matches)>1:
                    raise ValueError("ambiguous_fee_order_identity")
                order = matches[0] if matches else None
                if order is None and callable(getattr(client, "get_order_history", None)):
                    history = await client.get_order_history(oid)
                    if binding(client) != identity:
                        raise ValueError("fee_account_binding_changed")
                    order = history[-1] if isinstance(history, list) and history else None
                if not isinstance(order, dict):
                    continue
                if str(order.get("order_id")) != oid:
                    raise ValueError("fee_order_identity_conflict")
                if "tradingsymbol" in job and (
                    str(order.get("tradingsymbol")) != job["tradingsymbol"]
                    or str(order.get("exchange")) != job["exchange"]
                    or str(order.get("transaction_type")).upper() != job["transaction_type"].upper()
                ):
                    raise ValueError("fee_order_identity_conflict")
                if "tradingsymbol" in job:
                    observed_qty = exact_quantity(order.get("filled_quantity"))
                    if (observed_qty != job["quantity"] or
                            not isclose(positive_price(order.get("average_price")), job["average_price"],
                                        rel_tol=1e-12, abs_tol=1e-8)):
                        raise ValueError("fee_order_cumulative_evidence_mismatch")
                if "tradingsymbol" not in job:
                    for key in ("exchange", "tradingsymbol", "transaction_type", "average_price"):
                        job[key] = order.get(key)
                    job["quantity"] = order.get("filled_quantity")
                job["product"] = order.get("product")
            quantity = exact_quantity(job.get("quantity"))
            if not quantity:
                raise ValueError("invalid_fee_quantity")
            price = positive_price(job.get("average_price"))
            if job.get("product") not in {"NRML","MIS","CNC"} or job.get("transaction_type") not in {"BUY","SELL"}:
                raise ValueError("invalid_fee_order_identity")
            body = {key:job[key] for key in ("order_id", "exchange", "tradingsymbol", "transaction_type",
                                           "quantity", "average_price", "product")}
            body.update(variety="regular", order_type="MARKET", quantity=quantity, average_price=price)
            if binding(client) != identity:
                raise ValueError("fee_account_binding_changed")
            quote = await charges([body])
            if binding(client) != identity:
                raise ValueError("fee_account_binding_changed")
            total = charge_quote_total(quote, body)
            if total is None:
                continue
            if job["ledger"]:
                if fill_ledger.apply_fees(account_id=account_id, uid=uid, symbol=job["tradingsymbol"],
                    order_id=oid, fees=total, source="broker_calculated", expected_quantity=quantity,
                    expected_value=job["cumulative_value"]) is None:
                    raise ValueError("fee_ledger_order_disappeared")
            else:
                prefix = f"broker-fees:{account_id}:{oid}:"
                with db._conn() as conn:
                    previous = -float(conn.execute(
                        "SELECT COALESCE(SUM(pnl),0) FROM kite_realized_pnl_events "
                        "WHERE uid=? AND substr(event_key,1,?)=?",
                        (uid, len(prefix), prefix)).fetchone()[0])
                if total < previous:
                    raise ValueError("broker_fee_cumulative_regression")
                state.record_realized_pnl_once(uid, f"{prefix}{quantity}", -(total - previous),
                    day_iso=job["day"], source="broker_calculated_fees", account_id=account_id)
        db.set_config_strict(f"fee_reconciliation_fault:{uid}:{account_id}", "")
    except Exception as exc:
        log.error("Broker fee reconciliation remains pending for %s/%s: %s", uid, account_id, exc)
        try:
            db.set_config_strict(f"fee_reconciliation_fault:{uid}:{account_id}", type(exc).__name__)
        except Exception as persistence_exc:
            log.critical("Fee reconciliation fault persistence failed: %s", persistence_exc)
