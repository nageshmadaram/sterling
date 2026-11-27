"""Missing broker charges cannot certify permission for another live entry.

Books known calculated broker charges with provenance. An absent/malformed quote
is pending, never zero. Refresh is read-only at the broker; reductions do not wait
for it. Gamma fees use separate additive events to avoid shared cost-basis mixing.
"""
from __future__ import annotations

import json
import logging
from math import isclose
from datetime import datetime
from uuid import uuid4
from app.core.async_work import run_blocking
from app.services import db
from app.core.quantities import exact_quantity
from app.services.broker_charge_evidence import binding, charge_quote_total, positive_price, charge_order_parameters
from app.services.kite_engine import fill_ledger

log = logging.getLogger(__name__)


def _jobs(uid: str, account: str) -> list[dict]:
    day = fill_ledger.ist_today()
    start = int(datetime.fromisoformat(day + "T00:00:00+05:30").timestamp() * 1000)
    jobs = {}
    with db._conn() as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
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
            days = conn.execute("""SELECT DISTINCT day_iso FROM kite_execution_increments
                WHERE uid=? AND account_id=? AND order_id=?""",
                (uid,account,row["order_id"])).fetchall()
            if len(days)!=1 or days[0]["day_iso"]!=day:
                raise ValueError("cross_day_fee_requires_dated_evidence")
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
                            "AND strategy_id='gamma_move' AND observed_quantity>0 AND (created_ms>=? OR updated_ms>=?)",
                            (uid, account, start, start)).fetchall()
        for row in rows:
            oid = str(row["order_id"] or "")
            if not oid:
                raise ValueError("gamma_fee_order_identity_missing")
            if conn.execute("""SELECT 1 FROM kite_execution_increments
                    WHERE account_id=? AND order_id=? LIMIT 1""",
                    (account,oid)).fetchone():
                # Check even previously costed orders, not only pending ones.
                raise ValueError("fee_accounting_path_overlap")
            from app.services.gamma_fee_settlement import fee_watermarks, _terminal_receipt
            qty = exact_quantity(row["observed_quantity"])
            if not qty or not oid or ":" in oid or ":" in account or row["reconciliation_required"]:
                raise ValueError("gamma_fee_order_evidence_invalid")
            created_day = fill_ledger.ist_day(row["created_ms"])
            chain = fee_watermarks(conn,uid,account,oid,created_day)
            terminal = _terminal_receipt(conn,uid,account,oid,created_day,chain)
            if terminal is not None:
                terminal_qty,_,terminal_status = terminal
                expected_state = "FILLED" if terminal_status=="COMPLETE" else "CANCELLED"
                if row["side"]!="SELL" or qty!=terminal_qty or row["state"]!=expected_state:
                    raise ValueError("gamma_fee_terminal_receipt_conflict")
            if chain and max(chain)>qty:
                raise ValueError("gamma_fee_stale_watermark")
            if qty in chain:
                continue
            if row["created_ms"] < start:
                # An updated journal row is not proof of a new same-day fill.
                # No application of today's calculator to a prior-day order.
                raise ValueError("cross_day_gamma_fee_requires_dated_evidence")
            payload = json.loads(row["payload_json"] or "{}")
            jobs[oid] = dict(order_id=oid, exchange=row["exchange"], tradingsymbol=row["symbol"],
                transaction_type=row["side"], quantity=row["observed_quantity"],
                average_price=float(row["observed_value"]) / row["observed_quantity"],
                product=str(payload.get("product") or ""), day=day, ledger=False)
        from app.services.gamma_fee_settlement import terminal_exit_costed, _exit_receipt
        prefix = f"gamma-unwind:{account}:"
        rows = conn.execute("SELECT event_key,day_iso FROM kite_realized_pnl_events WHERE uid=? AND day_iso=?",
                            (uid, day)).fetchall()
        for row in rows:
            key = str(row["event_key"])
            if not key.startswith(prefix):
                continue
            oid = key[len(prefix):]
            _exit_receipt(conn,uid,account,oid,row["day_iso"])
            if conn.execute("""SELECT 1 FROM kite_execution_increments
                    WHERE account_id=? AND order_id=? LIMIT 1""",(account,oid)).fetchone():
                raise ValueError("fee_accounting_path_overlap")
            # Journal-linked exits use their durable current quantity; fallback
            # exits need independently proven terminal quantity evidence.
            linked = conn.execute("""SELECT uid,strategy_id,side,observed_quantity,created_ms,reconciliation_required FROM kite_order_intents
                WHERE account_id=? AND order_id=? LIMIT 2""",(account,oid)).fetchall()
            if linked:
                if (len(linked)!=1 or linked[0]["uid"]!=uid or linked[0]["strategy_id"]!="gamma_move"
                        or linked[0]["side"]!="SELL"):
                    raise ValueError("ambiguous_gamma_fee_order")
                if (not exact_quantity(linked[0]["observed_quantity"])
                        or linked[0]["reconciliation_required"]
                        or fill_ledger.ist_day(linked[0]["created_ms"])!=day):
                    raise ValueError("gamma_exit_journal_watermark_unverified")
                continue
            if not terminal_exit_costed(conn,uid,account,oid,row["day_iso"]):
                jobs.setdefault(oid,dict(order_id=oid,day=row["day_iso"],ledger=False,terminal_exit=True))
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


def _write_fault(key: str, value: str) -> None:
    with db.connection() as conn:
        conn.execute("PRAGMA synchronous=FULL")
        if conn.execute("PRAGMA synchronous").fetchone()[0]!=2:
            raise RuntimeError("fee_fault_full_sync_unavailable")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("INSERT OR REPLACE INTO system_config(key,value) VALUES (?,?)",(key,value))


def _clear_fault_if_unchanged(key: str, observed: str) -> bool:
    """An older successful refresh cannot clear a newer failure receipt."""
    if not observed:
        return False
    with db.connection() as conn:
        conn.execute("PRAGMA synchronous=FULL")
        if conn.execute("PRAGMA synchronous").fetchone()[0]!=2:
            raise RuntimeError("fee_fault_full_sync_unavailable")
        conn.execute("BEGIN IMMEDIATE")
        return conn.execute("UPDATE system_config SET value='' WHERE key=? AND value=?",
                            (key,observed)).rowcount==1


async def refresh(client, uid: str, account_id: str) -> None:
    identity = binding(client)
    if identity[0] is not False or identity[1]!=account_id:
        return
    charges = getattr(client, "order_charges", None)
    if not callable(charges):
        return
    fault_key = f"fee_reconciliation_fault:{uid}:{account_id}"
    try:
        observed_fault = await run_blocking(db.get_config_strict,fault_key)
        refresh_day = fill_ledger.ist_today()
        jobs = await run_blocking(_jobs,uid,account_id)
        if not jobs:
            if binding(client)==identity and fill_ledger.ist_today()==refresh_day:
                await run_blocking(_clear_fault_if_unchanged,fault_key,observed_fault)
            return
        orders = None
        for job in jobs:
            oid = job["order_id"]
            # Even a journal with known product can be behind the broker's
            # cumulative watermark. Confirm every exact order, not just jobs
            # missing product. Refuse historical fallback without a dated receipt.
            if orders is None:
                orders = await client.get_orders()
                if binding(client) != identity:
                    raise ValueError("fee_account_binding_changed")
                if not isinstance(orders,list) or any(not isinstance(o,dict) for o in orders):
                    raise ValueError("fee_order_book_unreadable")
            matches = [o for o in orders if str(o.get("order_id")) == oid]
            if len(matches)>1:
                raise ValueError("ambiguous_fee_order_identity")
            order = matches[0] if matches else None
            historical = order is None
            if historical and callable(getattr(client,"get_order_history",None)):
                history = await client.get_order_history(oid)
                if binding(client)!=identity:
                    raise ValueError("fee_account_binding_changed")
                order = history[-1] if isinstance(history,list) and history else None
            if not isinstance(order,dict):
                continue
            if str(order.get("order_id")) != oid:
                raise ValueError("fee_order_identity_conflict")
            from app.services.broker_charge_evidence import order_day_matches
            if not order_day_matches(order,refresh_day,require_timestamp=historical):
                raise ValueError("fee_order_day_unverified")
            if "tradingsymbol" in job:
                if any(str(order.get(k))!=str(job[k]) for k in ("tradingsymbol","exchange","transaction_type")):
                    raise ValueError("fee_order_identity_conflict")
                if (exact_quantity(order.get("filled_quantity"))!=job["quantity"]
                        or not isclose(positive_price(order.get("average_price")),job["average_price"],
                                       rel_tol=1e-12,abs_tol=1e-8)):
                    raise ValueError("fee_order_cumulative_evidence_mismatch")
            else:
                for key in ("exchange","tradingsymbol","transaction_type","average_price"):
                    job[key]=order.get(key)
                job["quantity"]=order.get("filled_quantity")
            if job.get("product") and job["product"]!=order.get("product"):
                raise ValueError("fee_order_product_conflict")
            job["product"]=order.get("product")
            if job.get("terminal_exit") and (order.get("transaction_type")!="SELL"
                    or order.get("status") not in {"COMPLETE","CANCELLED"}):
                raise ValueError("gamma_fee_terminal_exit_unverified")
            quantity = exact_quantity(job.get("quantity"))
            if not quantity:
                raise ValueError("invalid_fee_quantity")
            price = positive_price(job.get("average_price"))
            if job.get("product") not in {"NRML","MIS","CNC"} or job.get("transaction_type") not in {"BUY","SELL"}:
                raise ValueError("invalid_fee_order_identity")
            body = {key:job[key] for key in ("order_id", "exchange", "tradingsymbol", "transaction_type",
                                           "quantity", "average_price", "product")}
            body.update(charge_order_parameters(order), quantity=quantity, average_price=price)
            if binding(client) != identity:
                raise ValueError("fee_account_binding_changed")
            if job["day"] != refresh_day or fill_ledger.ist_today() != refresh_day:
                raise ValueError("fee_session_changed")
            quote = await charges([body])
            if binding(client) != identity:
                raise ValueError("fee_account_binding_changed")
            if fill_ledger.ist_today() != refresh_day:
                raise ValueError("fee_session_changed")
            total = charge_quote_total(quote, body)
            if total is None:
                continue
            if job["ledger"]:
                if await run_blocking(fill_ledger.apply_fees,account_id=account_id, uid=uid, symbol=job["tradingsymbol"],
                    order_id=oid, fees=total, source="broker_calculated", expected_quantity=quantity,
                    expected_value=job["cumulative_value"], expected_day=refresh_day, expected_order=body) is None:
                    raise ValueError("fee_ledger_order_disappeared")
            else:
                from app.services.gamma_fee_settlement import settle
                await run_blocking(settle,uid,account_id,{**body,"broker_status":order.get("status")},job["day"],total)
        if (binding(client)==identity and fill_ledger.ist_today()==refresh_day
                and not await run_blocking(_jobs,uid,account_id)):
            await run_blocking(_clear_fault_if_unchanged,fault_key,observed_fault)
    except Exception as exc:
        log.error("Broker fee reconciliation remains pending for %s/%s: %s", uid, account_id, exc)
        try:
            await run_blocking(_write_fault,fault_key,f"{type(exc).__name__}:{uuid4().hex}")
        except Exception as persistence_exc:
            log.critical("Fee reconciliation fault persistence failed: %s", persistence_exc)
