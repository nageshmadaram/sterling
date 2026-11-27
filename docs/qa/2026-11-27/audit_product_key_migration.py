#!/usr/bin/env python3
"""Read-only feasibility report on an OFFLINE, self-contained SQLite backup.

Never invoke on the running database. No application imports, writes, or
identifier disclosure. A clean report is necessary, not sufficient for cutover.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import json
from pathlib import Path
import sqlite3

PRODUCTS = {"MIS", "NRML", "CNC"}
EPS = Decimal("0.000001")


def number(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("nonfinite")
    return result


def product(payload):
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError("payload")
    value = data.get("product")
    if value is None or value == "":
        return None
    if not isinstance(value, str) or value not in PRODUCTS:
        raise ValueError("product")
    return value


def recorded_product(row):
    """Older snapshots lack the additive identity column; do not invent it."""
    if "product_identity" not in row.keys():
        return None
    return product(json.dumps({"product":row["product_identity"]}))


def merge_products(*values):
    evidence={value for value in values if value is not None}
    if len(evidence)>1:
        raise ValueError("contradictory product")
    return next(iter(evidence),None)


def bounded(conn, sql, limit):
    rows = conn.execute(sql + " LIMIT ?", (limit + 1,)).fetchall()
    if len(rows) > limit:
        raise ValueError("snapshot exceeds explicit row limit")
    return rows


def inspect(conn, limit=100000):
    """Independent exact-key replay; no mutation, repair or product imputation."""
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    conn.execute("BEGIN")
    reasons = Counter()
    fills = bounded(conn, "SELECT * FROM kite_execution_increments ORDER BY exchange_ts_ms,received_ts_ms,id", limit)
    intents = bounded(conn, "SELECT * FROM kite_order_intents", limit)
    inventory = bounded(conn, "SELECT * FROM kite_inventory", limit)
    orders = defaultdict(list)
    for row in intents:
        orders[row["account_id"], row["order_id"]].append(row)
        if (row["state"] not in {"FILLED", "CANCELLED", "REJECTED"}
                or row["reconciliation_required"] or row["projection_pending"]):
            reasons["UNSETTLED_INTENT"] += 1
    resolved = defaultdict(set)
    grouped = defaultdict(list)
    for row in fills:
        oid = (row["account_id"], row["order_id"])
        grouped[oid].append(row)
        try:
            raw = product(row["raw_json"])
            links = orders.get(oid, [])
            if len(links) > 1:
                raise ValueError("ambiguous link")
            journal = None
            if links:
                link = links[0]
                if any(link[k] != row[k] for k in ("uid", "exchange", "symbol", "side")):
                    raise ValueError("identity")
                journal = product(link["payload_json"])
            exact=merge_products(raw,journal,recorded_product(row))
            if exact:
                resolved[oid].add(exact)
        except (ValueError, TypeError, KeyError):
            reasons["ORDER_PRODUCT_OR_IDENTITY_CONFLICT"] += 1
    for oid, rows in grouped.items():
        if len(resolved[oid]) != 1:
            reasons["UNKNOWN_OR_AMBIGUOUS_PRODUCT_ORDER"] += 1
        try:
            identities = {(r["uid"],r["exchange"],r["symbol"],r["side"]) for r in rows}
            if len(identities) != 1:
                raise ValueError("identity")
            qty = 0
            val = Decimal(0)
            stamp = 0
            for row in sorted(rows, key=lambda r: r["cumulative_quantity"]):
                q = row["cumulative_quantity"]
                v = number(row["cumulative_value"])
                delta = row["signed_quantity"]
                ts = row["exchange_ts_ms"]
                if (type(q) is not int or type(delta) is not int or not delta
                        or q-qty != abs(delta) or v <= val or type(ts) is not int
                        or ts <= 0 or ts < stamp
                        or row["side"] != ("BUY" if delta > 0 else "SELL")
                        or abs(v-val-abs(delta)*number(row["price"])) > EPS):
                    raise ValueError("chain")
                qty,val,stamp = q,v,ts
            links = orders.get(oid, [])
            if links and (qty != links[0]["observed_quantity"]
                          or qty > links[0]["quantity"]
                          or (links[0]["state"] == "FILLED" and qty != links[0]["quantity"])
                          or abs(val-number(links[0]["observed_value"])) > EPS):
                raise ValueError("journal watermark")
        except (ValueError, TypeError, KeyError, ArithmeticError):
            reasons["INVALID_FILL_CHAIN"] += 1
    for oid, links in orders.items():
        if oid not in grouped and any(r["observed_quantity"] > 0 for r in links
                                      if r["strategy_id"] != "gamma_move"):
            reasons["OBSERVED_ORDER_WITHOUT_SIGNED_FILLS"] += 1

    # Cost basis is replayed independently by full product key, never by symbol.
    holdings = {}
    totals = defaultdict(lambda: [Decimal(0),Decimal(0)])
    timestamps = {}
    for row in fills:
        oid = (row["account_id"],row["order_id"])
        if len(resolved[oid]) != 1:
            continue
        scope = (row["account_id"],row["uid"],row["symbol"])
        key = (*scope,row["exchange"],next(iter(resolved[oid])))
        try:
            qty,price,fee = row["signed_quantity"],number(row["price"]),number(row["fees"])
            ts = row["exchange_ts_ms"]
            if type(qty) is not int or not qty or price <= 0 or fee < 0 or type(ts) is not int or ts <= 0:
                raise ValueError("fill")
            timekey = (*key,ts)
            if timekey in timestamps and timestamps[timekey] != oid:
                reasons["AMBIGUOUS_EXCHANGE_ORDERING"] += 1
            timestamps[timekey] = oid
            net,avg = holdings.get(key,(0,Decimal(0)))
            realized = -fee
            if not net or (net > 0) == (qty > 0):
                avg = (avg*abs(net)+price*abs(qty))/(abs(net)+abs(qty))
            else:
                realized += (price-avg)*min(abs(net),abs(qty))*(1 if net>0 else -1)
                if abs(qty)>abs(net):
                    avg = price
                elif abs(qty)==abs(net):
                    avg = Decimal(0)
            holdings[key] = (net+qty,avg)
            totals[scope][0] += realized
            totals[scope][1] += fee
            if abs(realized-number(row["realized_delta"])) > EPS:
                reasons["REALIZED_DELTA_WOULD_CHANGE"] += 1
        except (ValueError, TypeError, KeyError, ArithmeticError):
            reasons["INVALID_REPLAY_VALUE"] += 1
    active = defaultdict(list)
    for key,(net,avg) in holdings.items():
        if net:
            active[key[:3]].append((key[3],net,avg))
    existing = {(r["account_id"],r["uid"],r["symbol"]):r for r in inventory}
    for scope in set(existing) | set(totals):
        row = existing.get(scope)
        opened = active[scope]
        if row is None:
            reasons["MISSING_INVENTORY_PROJECTION"] += 1
            continue
        if row["reconciliation_required"]:
            reasons["FLAGGED_INVENTORY"] += 1
        if len(opened)>1:
            reasons["MULTIPLE_ACTIVE_PRODUCT_KEYS"] += 1
        try:
            if (row["net_quantity"] != sum(v[1] for v in opened)
                    or abs(number(row["realized_pnl"])-totals[scope][0])>EPS
                    or abs(number(row["fees"])-totals[scope][1])>EPS
                    or (not opened and number(row["average_cost"])!=0)
                    or (len(opened)==1 and (row["exchange"]!=opened[0][0]
                        or abs(number(row["average_cost"])-opened[0][2])>EPS))):
                reasons["LEGACY_PROJECTION_MISMATCH"] += 1
        except (ValueError, TypeError, ArithmeticError):
            reasons["INVALID_PROJECTION_VALUE"] += 1
    conflicts = conn.execute("SELECT COUNT(*) FROM kite_execution_conflicts").fetchone()[0]
    if conflicts:
        reasons["RETAINED_CONFLICT_ROWS"] += conflicts
    # Gross/additive overlap is unsafe even if both legacy paths agree numerically.
    events = bounded(conn, "SELECT event_key FROM kite_realized_pnl_events WHERE event_key LIKE 'gamma-unwind:%' OR event_key LIKE 'broker-fees:%'",limit)
    gross = {r["event_key"] for r in events}
    for key,count in Counter(r["event_key"] for r in events).items():
        if count > 1:
            reasons["AMBIGUOUS_ADDITIVE_EVENT_OWNER"] += 1
        if key.startswith("gamma-unwind:") and (len(key.split(":"))!=3 or not all(key.split(":")[1:])):
            reasons["INVALID_ADDITIVE_EVENT_KEY"] += 1
    for account,oid in grouped:
        if f"gamma-unwind:{account}:{oid}" in gross:
            reasons["SIGNED_ADDITIVE_OVERLAP"] += 1
    # Exact prefix lookup avoids wildcard interpretation and quadratic scans.
    fee_orders = set()
    for key in gross:
        if key.startswith("broker-fees:"):
            parts = key.split(":")
            if len(parts)!=4 or not all(parts[1:]):
                reasons["INVALID_ADDITIVE_EVENT_KEY"] += 1
            else:
                fee_orders.add((parts[1],parts[2]))
    reasons["SIGNED_ADDITIVE_OVERLAP"] += len(fee_orders.intersection(grouped))
    return {"status":"BLOCKED" if any(reasons.values()) else "PREFLIGHT_CLEAR",
            "fill_rows":len(fills),"order_rows":len(intents),
            "legacy_inventory_rows":len(inventory),"candidate_product_keys":len(holdings),
            "active_product_keys":sum(bool(v[0]) for v in holdings.values()),
            "blocking_counts":dict(sorted((k,v) for k,v in reasons.items() if v)),
            "cutover_authorized":False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot",required=True,type=Path,
                        help="offline self-contained SQLite backup, NOT running database")
    parser.add_argument("--max-rows",type=int,default=100000)
    args=parser.parse_args()
    path=args.snapshot.resolve(strict=True)
    if not path.is_file() or not 1<=args.max_rows<=1000000:
        parser.error("invalid snapshot or row limit")
    if any(Path(str(path)+suffix).exists() for suffix in ("-wal","-shm","-journal")):
        parser.error("snapshot has SQLite sidecars; create a self-contained backup first")
    with sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True) as conn:
        result=inspect(conn,args.max_rows)
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0 if result["status"]=="PREFLIGHT_CLEAR" else 2


if __name__=="__main__":
    raise SystemExit(main())
