"""Integration tests over shipped SQLite schema and signed ledger. No broker calls."""
from datetime import datetime
from zoneinfo import ZoneInfo
from decimal import Decimal

import pytest

from app.services import db
from app.services.kite_engine import fill_ledger as ledger
from app.services.strategy_inventory_reconciliation import build_inventory_report
from app.services.simulation.identity import sim_uid, sim_account_id

STAMP = int(datetime(2026,11,26,10,0,tzinfo=ZoneInfo("Asia/Kolkata")).timestamp()*1000)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(db,"_DB_PATH",str(tmp_path/"inventory-reconciliation.sqlite"))
    monkeypatch.setattr(db,"_available",False)
    assert db.init()


def order(oid, *, uid="alice", account="acct", strategy="snapback", symbol="OPT",
          side="BUY", qty=10, price=100, product="NRML", state="FILLED",
          observed=None, capital=0, pending=0, reconciliation=0):
    import json
    observed=qty if observed is None else observed
    key=f"{uid}:{account}:{oid}:{strategy}"
    with db.connection() as conn:
        conn.execute("""INSERT INTO kite_order_intents
          (intent_key,uid,account_id,strategy_id,generation_id,signal_id,exchange,symbol,
           side,quantity,tag,state,order_id,payload_json,observed_quantity,observed_value,
           capital_required,projection_pending,reconciliation_required,created_ms,updated_ms)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (key,uid,account,strategy,"g",f"signal:{oid}","NFO",symbol,side,qty,key,state,
           oid,json.dumps({"product":product}),observed,observed*price,capital,pending,
           reconciliation,STAMP,STAMP))


def fill(oid, *, uid="alice", account="acct", symbol="OPT", side="BUY", qty=10,
         price=100, fee=1, stamp=STAMP, fee_source="broker_calculated"):
    result=ledger.record(account_id=account,uid=uid,symbol=symbol,exchange="NFO",side=side,
        order_id=oid,cumulative_quantity=qty,cumulative_value=qty*price,
        source="entry" if side=="BUY" else "exit",lot_size=1,exchange_ts_ms=stamp,
        fees=fee,fees_source=fee_source)
    assert result.accepted


def closed_holding(exit_strategy="snapback", exit_product="NRML", fee_source="broker_calculated"):
    order("buy")
    fill("buy",fee=1 if fee_source else 0,fee_source=fee_source)
    order("sell",side="SELL",price=110,strategy=exit_strategy,product=exit_product)
    fill("sell",side="SELL",price=110,stamp=STAMP+1000)


def test_reconciles_exclusive_closed_holding_without_claiming_economic_acceptance():
    closed_holding()
    report=build_inventory_report("alice","acct")
    row=report["holdings"][0]
    assert row["strategy_group"]=="snapback"
    assert row["status"]=="EXCLUSIVE_RECORDED_LEDGER"
    assert Decimal(row["exclusive_recorded_gross_realized_inr"])==100
    assert Decimal(row["exclusive_recorded_net_realized_inr"])==98
    assert row["recomputed_net_quantity"]==0
    assert row["contract_note_reconciled"] is False
    assert row["strategy_pnl_authoritative"] is False
    assert report["broker_reconciled_free_capital_inr"] is None
    assert report["economic_status"]=="INCONCLUSIVE"


@pytest.mark.parametrize("strategy,product,reason",[
    ("gamma_move","NRML","STRATEGY_OWNERSHIP_NOT_EXCLUSIVE"),
    ("snapback","MIS","PRODUCT_IDENTITY_NOT_EXCLUSIVE"),
])
def test_shared_cost_basis_is_unallocated(strategy,product,reason):
    # Emulate history retained from before the writer-side product fence.
    closed_holding(strategy,"NRML")
    if product != "NRML":
        with db.connection() as conn:
            conn.execute("UPDATE kite_order_intents SET payload_json=? WHERE order_id='sell'",
                         ('{"product":"MIS"}',))
    row=build_inventory_report("alice","acct")["holdings"][0]
    assert row["status"]=="UNALLOCATED"
    assert reason in row["reasons"]
    assert row["exclusive_recorded_net_realized_inr"] is None


def test_missing_fees_preserve_gross_but_not_net():
    closed_holding(fee_source="")
    row=build_inventory_report("alice","acct")["holdings"][0]
    assert row["status"]=="EXCLUSIVE_RECORDED_LEDGER"
    assert Decimal(row["exclusive_recorded_gross_realized_inr"])==100
    assert row["exclusive_recorded_net_realized_inr"] is None


def test_partial_exit_recomputes_open_cost():
    order("buy",qty=10)
    fill("buy",qty=10)
    order("sell",side="SELL",qty=4,price=110)
    fill("sell",side="SELL",qty=4,price=110,stamp=STAMP+1000)
    row=build_inventory_report("alice","acct")["holdings"][0]
    assert row["recomputed_net_quantity"]==6
    assert Decimal(row["exclusive_open_cost_basis_inr"])==600
    assert Decimal(row["exclusive_recorded_net_realized_inr"])==38


def test_observed_order_without_increment_and_offsetting_deltas_refuse():
    closed_holding()
    order("orphan",side="BUY",price=100)
    with db.connection() as conn:
        conn.execute("UPDATE kite_execution_increments SET realized_delta=realized_delta+1 WHERE order_id='buy'")
        conn.execute("UPDATE kite_execution_increments SET realized_delta=realized_delta-1 WHERE order_id='sell'")
    row=build_inventory_report("alice","acct")["holdings"][0]
    assert "OBSERVED_ORDER_MISSING_LEDGER_FILLS" in row["reasons"]
    assert "INCREMENT_REALIZED_DELTA_MISMATCH" in row["reasons"]
    assert row["exclusive_recorded_net_realized_inr"] is None


def test_reservations_match_existing_hold_filter_without_claiming_cash():
    order("reserved",state="RESERVED",observed=0,capital=200)
    order("partial",state="PARTIAL",observed=2,capital=300,strategy="gamma_move")
    order("pending",state="FILLED",observed=10,capital=400,pending=1)
    order("flagged",state="CANCELLED",observed=0,capital=500,reconciliation=1)
    order("settled",state="FILLED",capital=600)
    order("other-account",account="other",state="RESERVED",observed=0,capital=700)
    order("other-owner",uid="bob",state="RESERVED",observed=0,capital=800)
    report=build_inventory_report("alice","acct")
    held=report["owner_scoped_reservations"]
    assert held["intent_count"]==4
    assert Decimal(held["recorded_held_capital_inr"])==1400
    assert Decimal(held["by_order_origin"]["gamma_unwind"])==300
    assert held["reservation_evidence_status_counts"]=={"RESERVATION_CAPITAL_EVIDENCE_MISSING":4}
    assert report["broker_available_capital_inr"] is None
    assert report["broker_reconciled_free_capital_inr"] is None


def test_sim_scope_and_cross_owner_order_collision():
    closed_holding()
    order("buy",uid="bob",strategy="gamma_move")
    row=build_inventory_report("alice","acct")["holdings"][0]
    assert row["status"]=="UNALLOCATED"
    uid,account=sim_uid("alice"),sim_account_id("alice")
    order("sim",uid=uid,account=account,strategy="ema_trend")
    fill("sim",uid=uid,account=account)
    sim=build_inventory_report(uid,account)
    assert sim["tenant_kind"]=="SIMULATION"
    assert sim["holdings"][0]["strategy_group"]=="ema_trend"
    with pytest.raises(ValueError,match="SCOPE_MISMATCH"):
        build_inventory_report("alice",account)
    with pytest.raises(ValueError,match="SCOPE_MISMATCH"):
        build_inventory_report(uid,"acct")


@pytest.mark.parametrize("stamp,available,reason",[
    (None,1000,"RESERVATION_CAPITAL_EVIDENCE_MISSING"),
    (100001,1000,"RESERVATION_CAPITAL_EVIDENCE_INVALID"),
    (99999,99,"RESERVATION_CAPITAL_EVIDENCE_INVALID"),
    (99999,float("nan"),"RESERVATION_CAPITAL_EVIDENCE_INVALID"),
    (39999,1000,"RESERVATION_CAPITAL_EVIDENCE_AGED"),
    (40000,100,"RECENT_RECORDED_SNAPSHOT_NOT_CURRENT_MARGIN"),
])
def test_reservation_evidence_age_never_implies_current_broker_cash(stamp,available,reason):
    from app.services.strategy_inventory_reconciliation import _capital_evidence_status
    assert _capital_evidence_status({"capital_required":100,"capital_evidence_ms":stamp,
        "capital_evidence_available":available},100000)==reason


def test_product_mismatch_is_quarantined_at_signed_writer():
    order("buy",product="NRML")
    fill("buy")
    order("sell",side="SELL",product="MIS")
    result=ledger.record(account_id="acct",uid="alice",symbol="OPT",exchange="NFO",
        side="SELL",order_id="sell",cumulative_quantity=10,cumulative_value=1100,
        source="exit",reduce_only=True)
    assert not result.accepted and result.reason=="inventory_product_conflict"
    assert result.inventory.net_quantity==10 and result.reconciliation_required
    assert "HISTORICAL_LEDGER_CONFLICT" in build_inventory_report("alice","acct")["holdings"][0]["reasons"]


def test_explicit_broker_product_contradiction_is_not_an_idempotent_duplicate():
    order("buy",product="NRML")
    fill("buy")
    result=ledger.record(account_id="acct",uid="alice",symbol="OPT",exchange="NFO",
        side="BUY",order_id="buy",cumulative_quantity=10,cumulative_value=1000,
        source="entry",raw={"product":"MIS"})
    assert not result.accepted and result.reconciliation_required
    assert result.inventory.net_quantity==10


def test_durable_product_conflict_blocks_new_exposure_without_registry():
    from app.services.protection_health import admission_blocker
    from app.services.safety_supervisor import SafetySupervisor
    from app.services.execution_service import ExposureEffect
    order("buy",product="NRML")
    fill("buy")
    order("sell",side="SELL",product="MIS")
    refused=ledger.record(account_id="acct",uid="alice",symbol="OPT",exchange="NFO",
        side="SELL",order_id="sell",cumulative_quantity=10,cumulative_value=1100,
        source="exit",reduce_only=True)
    assert refused.reconciliation_required
    assert admission_blocker("alice","acct")[0]=="accounting_integrity"
    for effect in (ExposureEffect.REDUCE_EXPOSURE,ExposureEffect.PROTECT_POSITION):
        assert SafetySupervisor().authorize(effect.value,uid="alice",account_id="acct").allowed


def test_late_fill_cannot_pool_products_at_historical_execution_time():
    order("buy")
    fill("buy")
    order("sell",side="SELL",price=110)
    fill("sell",side="SELL",price=110,stamp=STAMP+1000)
    order("late",product="MIS")
    result=ledger.record(account_id="acct",uid="alice",symbol="OPT",exchange="NFO",
        side="BUY",order_id="late",cumulative_quantity=10,cumulative_value=1000,
        source="entry",exchange_ts_ms=STAMP+500)
    assert not result.accepted
    assert result.reason=="inventory_product_conflict"
    assert result.inventory.net_quantity==0
    assert result.reconciliation_required


def test_duplicate_closed_product_does_not_quarantine_new_product():
    order("buy")
    fill("buy")
    order("sell",side="SELL",price=110)
    fill("sell",side="SELL",price=110,stamp=STAMP+1000)
    order("new",product="MIS")
    fill("new",stamp=STAMP+2000)
    repeated=ledger.record(account_id="acct",uid="alice",symbol="OPT",exchange="NFO",
        side="BUY",order_id="buy",cumulative_quantity=10,cumulative_value=1000,
        source="entry",exchange_ts_ms=STAMP)
    assert repeated.reason=="duplicate"
    assert not repeated.reconciliation_required
    assert repeated.inventory.net_quantity==10


def test_known_product_cannot_close_unknown_legacy_product_by_assumption():
    fill("legacy")
    order("sell",side="SELL",price=110)
    result=ledger.record(account_id="acct",uid="alice",symbol="OPT",exchange="NFO",
        side="SELL",order_id="sell",cumulative_quantity=10,cumulative_value=1100,
        source="exit",exchange_ts_ms=STAMP+1000,reduce_only=True)
    assert not result.accepted and result.reconciliation_required
    assert result.reason=="inventory_product_evidence_unresolved"
    assert result.inventory.net_quantity==10


def test_reduce_only_fill_cannot_precede_the_opening_fill():
    order("buy")
    fill("buy",stamp=STAMP+1000)
    order("sell",side="SELL",price=110)
    result=ledger.record(account_id="acct",uid="alice",symbol="OPT",exchange="NFO",
        side="SELL",order_id="sell",cumulative_quantity=10,cumulative_value=1100,
        source="exit",exchange_ts_ms=STAMP,reduce_only=True)
    assert not result.accepted and result.reconciliation_required
    assert result.reason=="historical_reduce_only_conflict"
    assert result.inventory.net_quantity==10
