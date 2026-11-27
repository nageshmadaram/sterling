"""Read-only product projection beside the legacy symbol ledger.

Not an execution authority: no writes, broker calls, backfill or cutover.
Requires a single read transaction. Refuses ambiguous or inconsistent history.
"""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import json

from .product_fence import resolve_product

EPS = Decimal('0.000001')


def _money(value):
    try:
        value = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError('invalid_product_inventory_amount') from exc
    if not value.is_finite():
        raise ValueError('invalid_product_inventory_amount')
    return value


def _near(a, b):
    return abs(a-b) <= EPS


def project(conn, account_id, uid, symbol, *, limit=20000):
    """Return independent exact-key recorded cost bases or raise; never partial.

    Includes closed product keys. Fees are recorded, not contract-note verified.
    An empty result means no retained fills, not proof of broker flatness.
    """
    if not conn.in_transaction or not conn.execute('PRAGMA query_only').fetchone()[0]:
        raise ValueError('product_inventory_read_snapshot_required')
    if (type(limit) is not int or not 1 <= limit <= 100000
            or not all(isinstance(x,str) and x and x==x.strip() for x in (account_id,uid,symbol))):
        raise ValueError('invalid_product_inventory_scope')
    scope=(account_id,uid,symbol)
    legacy=conn.execute('SELECT * FROM kite_inventory WHERE account_id=? AND uid=? AND symbol=?',scope).fetchone()
    if legacy is not None and legacy['reconciliation_required']:
        raise ValueError('legacy_inventory_flagged')
    if conn.execute('SELECT 1 FROM kite_execution_conflicts WHERE account_id=? AND uid=? AND symbol=? LIMIT 1',scope).fetchone():
        raise ValueError('product_inventory_retained_conflict')
    rows=conn.execute('''SELECT * FROM kite_execution_increments
        WHERE account_id=? AND uid=? AND symbol=?
        ORDER BY exchange_ts_ms,received_ts_ms,id LIMIT ?''',(*scope,limit+1)).fetchall()
    if len(rows)>limit:
        raise ValueError('product_inventory_row_limit')
    if not rows:
        if legacy is not None and any(_money(legacy[k])!=0 for k in ('net_quantity','average_cost','realized_pnl','fees')):
            raise ValueError('legacy_inventory_mismatch')
        return []
    if legacy is None:
        raise ValueError('legacy_inventory_missing')
    evidence=defaultdict(set)
    order_progress={}
    resolved_cache={}
    for row in rows:
        oid=row['order_id']
        if not all(isinstance(row[k],str) and row[k] and row[k]==row[k].strip() for k in ('exchange','order_id')):
            raise ValueError('invalid_product_inventory_identity')
        key=(oid,row['exchange'],row['side'],row['raw_json'])
        if key not in resolved_cache:
            resolved_cache[key]=resolve_product(conn,account_id=account_id,uid=uid,
                exchange=row['exchange'],symbol=symbol,order_id=oid,side=row['side'],
                raw=json.loads(row['raw_json']))
        if resolved_cache[key]:
            evidence[oid].add(resolved_cache[key])
        if oid not in order_progress:
            if conn.execute('''SELECT 1 FROM kite_execution_increments WHERE account_id=? AND order_id=?
                AND (uid<>? OR symbol<>? OR exchange<>? OR side<>?) LIMIT 1''',
                (account_id,oid,uid,symbol,row['exchange'],row['side'])).fetchone():
                raise ValueError('product_inventory_order_identity_conflict')
            prefix=f'broker-fees:{account_id}:{oid}:'
            if conn.execute('''SELECT 1 FROM kite_realized_pnl_events
                WHERE event_key=? OR substr(event_key,1,?)=? LIMIT 1''',
                (f'gamma-unwind:{account_id}:{oid}',len(prefix),prefix)).fetchone():
                raise ValueError('product_inventory_accounting_overlap')
        prior_qty,prior_value=order_progress.get(oid,(0,Decimal(0)))
        qty,cumulative,stamp=row['signed_quantity'],row['cumulative_quantity'],row['exchange_ts_ms']
        price,fee,value=_money(row['price']),_money(row['fees']),_money(row['cumulative_value'])
        if (type(qty) is not int or not qty or type(cumulative) is not int
                or cumulative-prior_qty!=abs(qty) or value<=prior_value
                or row['side']!=('BUY' if qty>0 else 'SELL')
                or type(stamp) is not int or stamp<=0 or price<=0 or fee<0
                or not _near(value-prior_value,price*abs(qty))
                or type(row['lot_size']) is not int or row['lot_size']<0):
            raise ValueError('invalid_product_inventory_fill_chain')
        order_progress[oid]=(cumulative,value)
    if any(len(evidence[oid])!=1 for oid in order_progress):
        raise ValueError('product_inventory_identity_unresolved')
    holdings={}
    stamps={}
    for row in rows:
        oid=row['order_id']
        key=(row['exchange'],next(iter(evidence[oid])))
        stamp=(*key,row['exchange_ts_ms'])
        if stamp in stamps and stamps[stamp]!=oid:
            raise ValueError('product_inventory_timestamp_tie')
        stamps[stamp]=oid
        h=holdings.setdefault(key,dict(account_id=account_id,uid=uid,symbol=symbol,
            exchange=key[0],product=key[1],net_quantity=0,average_cost=Decimal(0),
            realized_pnl=Decimal(0),fees=Decimal(0),fees_complete=True,lot_size=0,
            fill_count=0,frozen_fill_count=0))
        net,avg=h['net_quantity'],h['average_cost']
        qty,price,fee=row['signed_quantity'],_money(row['price']),_money(row['fees'])
        delta=-fee
        if not net or (net>0)==(qty>0):
            avg=(avg*abs(net)+price*abs(qty))/(abs(net)+abs(qty))
        else:
            delta+=(price-avg)*min(abs(net),abs(qty))*(1 if net>0 else -1)
            if abs(qty)>abs(net):
                avg=price
            elif abs(qty)==abs(net):
                avg=Decimal(0)
        if not _near(delta,_money(row['realized_delta'])):
            raise ValueError('product_inventory_realized_delta_mismatch')
        h.update(net_quantity=net+qty,average_cost=avg,
                 realized_pnl=h['realized_pnl']+delta,fees=h['fees']+fee,
                 fees_complete=h['fees_complete'] and bool(row['fees_source']),
                 lot_size=row['lot_size'] or h['lot_size'],fill_count=h['fill_count']+1,
                 frozen_fill_count=h['frozen_fill_count']+bool(row['product_identity']))
    result=[holdings[key] for key in sorted(holdings)]
    opened=[h for h in result if h['net_quantity']]
    if len(opened)>1:
        raise ValueError('multiple_active_product_keys')
    if (legacy['net_quantity']!=sum(h['net_quantity'] for h in result)
            or not _near(_money(legacy['realized_pnl']),sum(h['realized_pnl'] for h in result))
            or not _near(_money(legacy['fees']),sum(h['fees'] for h in result))
            or bool(legacy['fees_complete'])!=all(h['fees_complete'] for h in result)
            or (not opened and _money(legacy['average_cost'])!=0)
            or (opened and (legacy['exchange']!=opened[0]['exchange']
                or not _near(_money(legacy['average_cost']),opened[0]['average_cost'])
                or legacy['lot_size']!=opened[0]['lot_size']))):
        raise ValueError('legacy_inventory_mismatch')
    return result
