#!/usr/bin/env python3
"""Build a product-keyed shadow ledger from a stable OFFLINE SQLite backup.

The source is read-only. The output contains only ledger projections and fill
identity links, not a complete Sterling database. Never activate it at runtime.
"""
import argparse
from collections import defaultdict
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from audit_product_key_migration import bounded, inspect, number, product

VERSION = 1


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def check_snapshot(path):
    if not path.is_file() or any(Path(str(path)+s).exists()
                                 for s in ("-wal","-shm","-journal")):
        raise ValueError("offline self-contained snapshot required")


def project(conn, limit):
    # Called inside the preflight's read transaction, only after it passes.
    fills = bounded(conn, "SELECT * FROM kite_execution_increments "
                    "ORDER BY exchange_ts_ms,received_ts_ms,id", limit)
    intents = bounded(conn, "SELECT * FROM kite_order_intents", limit)
    evidence = defaultdict(set)
    links = defaultdict(list)
    for row in intents:
        links[row["account_id"],row["order_id"]].append(row)
    for row in fills:
        oid = row["account_id"],row["order_id"]
        raw = product(row["raw_json"])
        linked = links[oid]
        if len(linked)>1:
            raise ValueError("ambiguous order")
        if linked:
            link=linked[0]
            if any(link[k]!=row[k] for k in ("uid","exchange","symbol","side")):
                raise ValueError("order identity mismatch")
            journal=product(link["payload_json"])
            if raw and journal and raw!=journal:
                raise ValueError("contradictory product")
            raw=raw or journal
        if raw:
            evidence[oid].add(raw)
    holdings = {}
    mappings = []
    for row in fills:
        oid = row["account_id"],row["order_id"]
        if len(evidence[oid])!=1:
            raise ValueError("unresolved product")
        key = (row["account_id"],row["uid"],row["exchange"],row["symbol"],
               next(iter(evidence[oid])))
        if not all(isinstance(k,str) and k and k==k.strip() for k in key):
            raise ValueError("invalid product key")
        net,avg,pnl,fees,count = holdings.get(key,(0,Decimal(0),Decimal(0),Decimal(0),0))
        qty,price,fee = row["signed_quantity"],number(row["price"]),number(row["fees"])
        delta = -fee
        if not net or (net>0)==(qty>0):
            avg=(avg*abs(net)+price*abs(qty))/(abs(net)+abs(qty))
        else:
            delta+=(price-avg)*min(abs(net),abs(qty))*(1 if net>0 else -1)
            if abs(qty)>abs(net):
                avg=price
            elif abs(qty)==abs(net):
                avg=Decimal(0)
        holdings[key]=(net+qty,avg,pnl+delta,fees+fee,count+1)
        mappings.append((row["id"],*key,str(delta)))
    return holdings,mappings


def write_shadow(path, holdings, mappings, source_digest):
    # Every DDL and row is in one transaction; no executescript implicit commit.
    with sqlite3.connect(path) as conn:
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""CREATE TABLE shadow_inventory (
            account_id TEXT NOT NULL, uid TEXT NOT NULL, exchange TEXT NOT NULL,
            symbol TEXT NOT NULL, product TEXT NOT NULL CHECK(product IN ('MIS','NRML','CNC')),
            net_quantity INTEGER NOT NULL, average_cost TEXT NOT NULL,
            realized_pnl TEXT NOT NULL, fees TEXT NOT NULL, fill_count INTEGER NOT NULL,
            PRIMARY KEY(account_id,uid,exchange,symbol,product)
        ) WITHOUT ROWID""")
        conn.execute("""CREATE TABLE shadow_fill_identity (
            fill_id INTEGER PRIMARY KEY, account_id TEXT NOT NULL, uid TEXT NOT NULL,
            exchange TEXT NOT NULL, symbol TEXT NOT NULL, product TEXT NOT NULL,
            realized_delta TEXT NOT NULL,
            FOREIGN KEY(account_id,uid,exchange,symbol,product)
              REFERENCES shadow_inventory(account_id,uid,exchange,symbol,product)
        )""")
        conn.execute("""CREATE TABLE shadow_manifest (
            schema_version INTEGER NOT NULL, source_sha256 TEXT NOT NULL,
            cutover_authorized INTEGER NOT NULL CHECK(cutover_authorized=0)
        )""")
        conn.executemany("INSERT INTO shadow_inventory VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(*key,v[0],str(v[1]),str(v[2]),str(v[3]),v[4]) for key,v in holdings.items()])
        conn.executemany("INSERT INTO shadow_fill_identity VALUES (?,?,?,?,?,?,?)",mappings)
        conn.execute("INSERT INTO shadow_manifest VALUES (?,?,0)",(VERSION,source_digest))
        if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("shadow foreign key integrity failure")
        if conn.execute("PRAGMA integrity_check").fetchall()!=[("ok",)]:
            raise ValueError("shadow integrity failure")


def build(source, destination, limit=100000):
    source = Path(source).resolve(strict=True)
    destination = Path(destination)
    if not 1<=limit<=1000000:
        raise ValueError("invalid row limit")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("destination already exists")
    check_snapshot(source)
    before=digest(source)
    with sqlite3.connect(source.as_uri()+"?mode=ro&immutable=1",uri=True) as conn:
        if conn.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:
            raise ValueError("source integrity failure")
        report=inspect(conn,limit)
        if report["status"]!="PREFLIGHT_CLEAR":
            return report
        holdings,mappings=project(conn,limit)
        if (len(holdings)!=report["candidate_product_keys"]
                or len(mappings)!=report["fill_rows"]):
            raise ValueError("shadow coverage mismatch")
    check_snapshot(source)
    if digest(source)!=before:
        raise ValueError("source changed during preflight")
    fd,tmp=tempfile.mkstemp(prefix=".sterling-shadow-",dir=destination.parent)
    os.close(fd)
    try:
        write_shadow(tmp,holdings,mappings,before)
        with open(tmp,"rb") as f:
            os.fsync(f.fileno())
        check_snapshot(source)
        if digest(source)!=before:
            raise ValueError("source changed during shadow creation")
        # Atomic, no-clobber publication; never rename over an existing file.
        os.link(tmp,destination)
    finally:
        os.unlink(tmp)
    return {**report,"status":"SHADOW_BUILT","shadow_fill_rows":len(mappings),
            "shadow_inventory_rows":len(holdings),"source_sha256":before,
            "cutover_authorized":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--max-rows",type=int,default=100000)
    args=parser.parse_args()
    try:
        result=build(args.snapshot,args.output,args.max_rows)
    except (OSError,ValueError,TypeError,ArithmeticError,sqlite3.Error) as exc:
        # Do not print exception contents that might include private identities.
        print(json.dumps({"status":"BLOCKED","error_type":type(exc).__name__,
                          "cutover_authorized":False}))
        return 2
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0 if result["status"]=="SHADOW_BUILT" else 2


if __name__=="__main__":
    raise SystemExit(main())
