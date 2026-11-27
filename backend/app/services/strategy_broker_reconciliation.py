"""Owner-bound, read-only derivative inventory and margin observations.

Broker quantity agreement is not ownership, cost-basis or cash reconciliation.
Do not mutate the canonical pooled ledger, order permissions or broker state.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
import time

from app.core.async_work import run_blocking
from app.services.strategy_inventory_reconciliation import build_inventory_report
from app.services.simulation.identity import is_sim_uid, is_sim_account_id

DERIVATIVE_VENUES = {"NFO", "BFO"}
PRODUCTS = {"MIS", "NRML"}
MAX_POSITIONS = 20_000
MAX_SNAPSHOT_MS = 15_000


def _decimal(value):
    if type(value) not in (str, int, float, Decimal):
        raise ValueError("BROKER_NUMERIC_EVIDENCE_INVALID")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("BROKER_NUMERIC_EVIDENCE_INVALID") from exc
    if not result.is_finite():
        raise ValueError("BROKER_NUMERIC_EVIDENCE_INVALID")
    return result


def derivative_positions(payload):
    """Retain exact venue/symbol/product keys. Never collapse duplicates."""
    if not isinstance(payload, Mapping) or not isinstance(payload.get("net"), list):
        raise ValueError("BROKER_POSITION_RESPONSE_INVALID")
    if len(payload["net"]) > MAX_POSITIONS:
        raise ValueError("BROKER_POSITION_RESPONSE_TOO_LARGE")
    positions = {}
    excluded = 0
    for row in payload["net"]:
        if not isinstance(row, Mapping):
            raise ValueError("BROKER_POSITION_ROW_INVALID")
        exchange, symbol, product = (row.get(k) for k in ("exchange","tradingsymbol","product"))
        if not all(isinstance(v,str) and v and v==v.strip() for v in (exchange,symbol,product)):
            raise ValueError("BROKER_POSITION_IDENTITY_INVALID")
        qty = _decimal(row.get("quantity"))
        if qty != qty.to_integral_value() or abs(qty)>=2**63:
            raise ValueError("BROKER_POSITION_QUANTITY_INVALID")
        if exchange not in DERIVATIVE_VENUES:
            excluded += 1
            continue
        if product not in PRODUCTS:
            raise ValueError("BROKER_DERIVATIVE_PRODUCT_UNKNOWN")
        key = (exchange,symbol,product)
        if key in positions:
            raise ValueError("BROKER_DUPLICATE_POSITION_KEY")
        positions[key] = int(qty)
    return positions,excluded


def margin_observation(payload):
    """Expose only broker-reported finite values; do not subtract reservations."""
    equity = payload.get("equity") if isinstance(payload,Mapping) else None
    if not isinstance(equity,Mapping):
        raise ValueError("BROKER_MARGIN_RESPONSE_INVALID")
    available = equity.get("available")
    utilised = equity.get("utilised")
    def optional(row,key):
        if not isinstance(row,Mapping) or row.get(key) is None:
            return None
        return str(_decimal(row[key]))
    values = {
        "equity_net_inr":optional(equity,"net"),
        "equity_live_balance_inr":optional(available,"live_balance"),
        "equity_debits_inr":optional(utilised,"debits"),
    }
    if values["equity_net_inr"] is None and values["equity_live_balance_inr"] is None:
        raise ValueError("BROKER_MARGIN_EVIDENCE_MISSING")
    return values


def compare_derivatives(report, positions):
    """Only exclusive recorded positions are eligible for quantity comparison.
    Nonexclusive or unknown holdings make the entire symbol unallocated.
    """
    holdings = report["holdings"]
    eligible = {}
    unknown = set()
    for row in holdings:
        symbol = row["symbol"]
        venue,product = row.get("exclusive_exchange"),row.get("exclusive_product")
        qty = row.get("recomputed_net_quantity")
        if (row["status"]!="EXCLUSIVE_RECORDED_LEDGER" or venue not in DERIVATIVE_VENUES
                or product not in PRODUCTS or type(qty) is not int):
            unknown.add(symbol)
            continue
        eligible[(venue,symbol,product)] = row
    results = []
    keys = set(eligible) | {k for k,q in positions.items() if q}
    for key in sorted(keys):
        venue,symbol,product = key
        row = eligible.get(key)
        broker_qty = positions.get(key,0)
        recorded_qty = row["recomputed_net_quantity"] if row else None
        if symbol in unknown:
            status = "UNALLOCATED_LOCAL_HISTORY"
        elif row is None:
            status = "BROKER_POSITION_WITHOUT_EXCLUSIVE_LEDGER"
        elif recorded_qty != broker_qty:
            status = "QUANTITY_MISMATCH"
        else:
            status = "RECORDED_QUANTITY_MATCH_ONLY"
        results.append({"exchange":venue,"symbol":symbol,"product":product,
            "broker_quantity":broker_qty,"exclusive_recorded_quantity":recorded_qty,
            "recorded_strategy":row.get("strategy_group") if row else None,
            "status":status,"strategy_ownership_verified":False})
    return results,sorted(unknown)


async def inspect(uid: str, account_id: str) -> dict:
    """Bounded read of the current selected real account, no token refresh.
    Compare two position observations and two local reports. Matching snapshots
    cannot establish a transactionally atomic cross-system view.
    """
    from app.services.exchanges.kite import accounts
    if is_sim_uid(uid) or is_sim_account_id(account_id):
        raise ValueError("LIVE_BROKER_EVIDENCE_REQUIRES_REAL_TENANT")
    acct = accounts.get(uid,account_id)
    if (acct is None or acct.is_paper or accounts.is_sim_account(acct)
            or not acct.token_is_live or not acct.kite_user_id):
        raise ValueError("CURRENT_VERIFIED_KITE_ACCOUNT_REQUIRED")
    client = await accounts.acquire_client(acct)
    def check_binding():
        if (getattr(client,"_is_paper",None) is not False
                or getattr(client,"_account_id",None)!=account_id
                or getattr(client,"_owner_user_id",None)!=uid
                or not accounts.client_is_current(client,user_id=uid)):
            raise PermissionError("BROKER_ACCOUNT_BINDING_CHANGED")
    check_binding()
    started_ms = int(time.time()*1000)
    profile = await client.get_profile()
    check_binding()
    if not isinstance(profile,Mapping) or profile.get("user_id")!=acct.kite_user_id:
        raise PermissionError("BROKER_PROFILE_IDENTITY_MISMATCH")
    before = await run_blocking(build_inventory_report,uid,account_id)
    first = derivative_positions(await client.get_positions_raw(strict=True))
    check_binding()
    margin = margin_observation(await client.get_margins())
    margin_ms = int(time.time()*1000)
    check_binding()
    second = derivative_positions(await client.get_positions_raw(strict=True))
    check_binding()
    after = await run_blocking(build_inventory_report,uid,account_id)
    check_binding()
    ended_ms = int(time.time()*1000)
    def stable_report(report):
        return {key:report[key] for key in ("holdings","owner_scoped_reservations",
                                            "separate_or_unscoped_pnl_event_count")}
    if first!=second or stable_report(before)!=stable_report(after):
        raise RuntimeError("BROKER_OR_LOCAL_EVIDENCE_CHANGED_DURING_READ")
    if not started_ms <= margin_ms <= ended_ms <= started_ms+MAX_SNAPSHOT_MS:
        raise RuntimeError("BROKER_EVIDENCE_WINDOW_EXCEEDED")
    rows,unknown = compare_derivatives(after,second[0])
    return {"tenant_kind":"LIVE_TENANT","account_id":account_id,
            "read_started_ms":started_ms,"read_finished_ms":ended_ms,
            "margin_observed_ms":margin_ms,"margin":margin,
            "comparison_status":"STABLE_OBSERVATIONS_NOT_ATOMIC",
            "positions":rows,"unallocated_local_symbols":unknown,
            "excluded_non_derivative_position_rows":second[1],
            "owner_scoped_recorded_reservations_inr":after["owner_scoped_reservations"]["recorded_held_capital_inr"],
            "broker_reconciled_free_capital_inr":None,
            "strategy_ownership_verified":False,"contract_note_reconciled":False,
            "promotion_eligible":False,
            "limitations":["Derivative net positions only; cash holdings, orders and GTTs not reconciled.",
                           "Equal observed quantities do not prove strategy ownership.",
                           "Margin is broker-reported, not reconciled free capital; reservation overlap unknown.",
                           "Sequential stable observations are not an atomic broker/local snapshot."]}
