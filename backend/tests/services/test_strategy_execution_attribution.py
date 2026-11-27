"""Read-only attribution is tested against the actual SQLite schema."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.services import db
from app.services.kite_engine import order_journal as journal, fill_ledger as ledger
from app.services.strategy_execution_attribution import build_report
from app.services.simulation.identity import sim_uid, sim_account_id

DAY = date(2026, 11, 26)
STAMP = int(datetime(2026,11,26,10,0,tzinfo=ZoneInfo("Asia/Kolkata")).timestamp()*1000)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", str(tmp_path/"attribution.sqlite"))
    monkeypatch.setattr(db, "_available", False)
    assert db.init()


def intent(strategy, order, *, uid="alice", account="acct", symbol="OPT",
           exchange="NFO", side="BUY", signal="signal", created=STAMP, suffix=""):
    # Direct fixture insertion avoids invoking any admission or broker path.
    key = f"{uid}:{order}:{suffix}"
    with db.connection() as conn:
        conn.execute("""INSERT INTO kite_order_intents
          (intent_key,uid,account_id,strategy_id,generation_id,signal_id,exchange,symbol,
           side,quantity,tag,state,order_id,created_ms,updated_ms)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (key,uid,account,strategy,"generation",signal,exchange,symbol,side,10,
           key,"FILLED",order,created,STAMP))
    return key


def fill(order, *, uid="alice", account="acct", symbol="OPT", exchange="NFO",
         side="BUY", qty=10, price=100, fee=2, fee_source="contract_note", delta=-2):
    with db.connection() as conn:
        conn.execute("""INSERT INTO kite_execution_increments
          (account_id,uid,symbol,exchange,order_id,side,source,cumulative_quantity,
           cumulative_value,signed_quantity,price,fees,fees_source,realized_delta,
           day_iso,exchange_ts_ms,received_ts_ms)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (account,uid,symbol,exchange,order,side,"entry" if side=="BUY" else "exit",
           qty,qty*price,qty if side=="BUY" else -qty,price,fee,fee_source,delta,
           DAY.isoformat(),STAMP,STAMP))


def test_exact_lineage_preserves_all_four_strategies_and_old_intents():
    for i, strategy in enumerate(("sterling-kite","gamma_move","snapback","ema_trend")):
        order = str(i)
        intent(strategy,order,created=STAMP-86400000 if i==0 else STAMP)
        fill(order)
    report=build_report("alice","acct",DAY,DAY)
    assert report["intent_count"] == 3
    assert report["fill_increment_count"] == 4
    assert report["fill_link_status_counts"] == {"EXACT_ORDER_AND_SIGNAL_LINK":4}
    for group in ("supertrend","gamma_unwind","snapback","ema_trend"):
        row=report["strategies"][group]
        assert row["exactly_linked_fill_increments"]==1
        assert row["strategy_realized_pnl_inr"] is None
    assert report["promotion_eligible"] is False


def test_missing_ambiguous_and_mismatched_links_never_invent_strategy():
    fill("missing")
    intent("snapback","mismatch",symbol="OTHER")
    fill("mismatch")
    intent("snapback","ambiguous",suffix="a")
    intent("gamma_move","ambiguous",suffix="b")
    fill("ambiguous")
    intent("ema_trend","empty",signal="")
    fill("empty")
    report=build_report("alice","acct",DAY,DAY)
    assert report["strategies"]["unattributed"]["fill_increment_count"]==4
    assert report["strategies"]["unattributed"]["exactly_linked_fill_increments"]==0
    assert set(report["fill_link_status_counts"])=={
       "NO_JOURNAL_ORDER_LINK","JOURNAL_FILL_IDENTITY_MISMATCH",
       "AMBIGUOUS_JOURNAL_ORDER_LINK","MISSING_SIGNAL_OR_GENERATION_IDENTITY"}
    assert all(row["signal_id"] is None for row in report["fill_trace"])


def test_other_owner_and_account_are_not_returned():
    intent("snapback","alice-order")
    fill("alice-order")
    intent("gamma_move","bob-order",uid="bob",account="acct")
    fill("bob-order",uid="bob",account="acct")
    intent("gamma_move","other-account",account="different")
    fill("other-account",account="different")
    report=build_report("alice","acct",DAY,DAY)
    assert report["intent_count"]==1 and report["fill_increment_count"]==1
    assert report["fill_trace"][0]["order_id"]=="alice-order"


def test_cross_owner_order_collision_is_unattributed_without_identity_leak():
    intent("snapback","collision")
    intent("gamma_move","collision",uid="bob",signal="BOB-SECRET")
    fill("collision")
    report=build_report("alice","acct",DAY,DAY)
    assert report["fill_link_status_counts"]=={"AMBIGUOUS_JOURNAL_ORDER_LINK":1}
    assert "BOB-SECRET" not in str(report)


def test_shared_cost_basis_and_separate_pnl_are_not_allocated_or_combined():
    intent("snapback","buy")
    fill("buy",fee_source="",fee=0,delta=0)
    intent("gamma_move","sell",side="SELL")
    fill("sell",side="SELL",price=110,delta=98)
    with db.connection() as conn:
        conn.execute("INSERT INTO kite_realized_pnl_events VALUES (?,?,?,?,?,?,?)",
                     ("alice","gamma-exit",DAY.isoformat(),50,"gamma",STAMP,"acct"))
        conn.execute("INSERT INTO kite_realized_pnl_events VALUES (?,?,?,?,?,?,?)",
                     ("alice","legacy",DAY.isoformat(),99,"legacy",STAMP,""))
    report=build_report("alice","acct",DAY,DAY)
    assert float(report["ledger_recorded_realized_delta_inr"])==98
    assert float(report["separate_recorded_pnl_events"]["recorded_pnl_inr"])==50
    assert report["unscoped_legacy_pnl_event_count"]==1
    assert report["strategies"]["snapback"]["fill_increments_without_fee_source"]==1
    assert report["strategies"]["gamma_unwind"]["strategy_realized_pnl_inr"] is None
    assert report["economic_status"]=="INCONCLUSIVE"


def test_simulation_scope_is_strict_and_empty_is_not_profitability():
    uid,account=sim_uid("alice"),sim_account_id("alice")
    intent("ema_trend","paper-order",uid=uid,account=account)
    fill("paper-order",uid=uid,account=account)
    with pytest.raises(ValueError,match="SCOPE_MISMATCH"):
        build_report("alice",account,DAY,DAY)
    with pytest.raises(ValueError,match="SCOPE_MISMATCH"):
        build_report(uid,"acct",DAY,DAY)
    with pytest.raises(ValueError,match="SCOPE_MISMATCH"):
        build_report(uid,sim_account_id("bob"),DAY,DAY)
    assert build_report(uid,account,DAY,DAY)["tenant_kind"]=="SIMULATION"
    empty=build_report("alice","acct",DAY,DAY)
    assert empty["observed_data"] is False and empty["economic_status"]=="INCONCLUSIVE"


def test_row_limit_fails_instead_of_silently_truncating(monkeypatch):
    from app.services import strategy_execution_attribution as attribution
    intent("snapback","one")
    intent("snapback","two")
    monkeypatch.setattr(attribution,"MAX_ROWS",1)
    with pytest.raises(ValueError,match="RANGE_TOO_LARGE"):
        build_report("alice","acct",DAY,DAY)


def _request(uid="alice", account="acct"):
    from app.services.execution_service import ExecutionRequest
    return ExecutionRequest(uid=uid,account_id=account,strategy_id="snapback",
        generation_id="generation",signal_id="signal",exchange="NFO",symbol="OPT",
        side="BUY",quantity=10)


def test_prejournal_refusal_is_recorded_without_raw_broker_error():
    from app.services.execution_service import ExecutionResult
    from app.services.strategy_execution_attempts import record_outcome
    import time
    now = int(time.time()*1000)
    today = datetime.fromtimestamp(now/1000,ZoneInfo("Asia/Kolkata")).date()
    result = ExecutionResult(False,"REJECTED",error="Risk check rejected: SECRET")
    assert record_outcome(_request(),result,now)
    report = build_report("alice","acct",today,today)
    assert report["intent_count"]==0
    attempts=report["submission_attempts"]
    assert attempts["count"]==1 and attempts["without_returned_intent_key"]==1
    assert attempts["reason_counts"]=={"RISK_REFUSAL":1}
    assert "SECRET" not in str(report)
    assert report["economic_status"]=="INCONCLUSIVE"


def test_attempt_does_not_pool_simulation_until_reset_fence():
    from app.services.execution_service import ExecutionResult
    from app.services.strategy_execution_attempts import record_outcome
    import time
    now=int(time.time()*1000)
    today=datetime.fromtimestamp(now/1000,ZoneInfo("Asia/Kolkata")).date()
    uid,account=sim_uid("alice"),sim_account_id("alice")
    assert not record_outcome(_request(uid,account),ExecutionResult(False,"REJECTED"),now)
    report=build_report(uid,account,today,today)
    assert report["submission_attempts"]["count"]==0
    assert report["submission_attempts"]["coverage"]=="NOT_CAPTURED_SIMULATION_RESET_FENCE_REQUIRED"


@pytest.mark.asyncio
async def test_audit_failure_cannot_recast_a_known_submission(monkeypatch):
    from app.services.execution_service import CanonicalExecutionService, ExecutionResult
    from app.services import strategy_execution_attempts
    from app.services.notifications import system_alerts
    service=CanonicalExecutionService()
    known=ExecutionResult(True,"ACKNOWLEDGED",intent_key="intent",order_id="broker-order")
    async def submit(*args,**kwargs):
        return known
    def failed(*args,**kwargs):
        raise RuntimeError("audit unavailable")
    monkeypatch.setattr(service,"_submit_order",submit)
    monkeypatch.setattr(strategy_execution_attempts,"record_outcome",failed)
    monkeypatch.setattr(system_alerts,"order_submission",lambda *args: None)
    assert await service.submit_order(_request()) is known

@pytest.mark.parametrize("field,bad", [
    ("signed_quantity", 0), ("signed_quantity", 10.5), ("signed_quantity", True),
    ("side", "SELL"), ("side", "OTHER"), ("price", 0), ("price", -1),
    ("fees", -1), ("fees", float("nan")), ("price", "bad"), ("fees", None),
])
def test_attribution_fill_amounts_refuse_malformed_economics(field, bad):
    from app.services.strategy_execution_attribution import _fill_amounts
    row = dict(signed_quantity=10, side="BUY", price=100, fees=2, realized_delta=-2)
    row[field] = bad
    with pytest.raises(ValueError, match="ATTRIBUTION_"):
        _fill_amounts(row)


def test_attribution_report_refuses_corrupt_recorded_quantity():
    intent("snapback", "corrupt")
    fill("corrupt")
    with db.connection() as conn:
        conn.execute("UPDATE kite_execution_increments SET signed_quantity=0 WHERE uid=? AND order_id=?",
                     ("alice", "corrupt"))
    with pytest.raises(ValueError, match="ATTRIBUTION_INVALID_FILL_QUANTITY_OR_SIDE"):
        build_report("alice", "acct", DAY, DAY)


def test_fee_provenance_never_claims_contract_note_reconciliation():
    for index,source in enumerate(("broker","broker_calculated","VIRTUAL_EXCHANGE_MODEL_NOT_BROKER_FEES","contract_note","")):
        oid=f"fee-{index}"
        intent("snapback",oid)
        fill(oid,fee=0 if not source else 2,fee_source=source)
    report=build_report("alice","acct",DAY,DAY)
    evidence=report["fee_evidence"]
    assert evidence["increment_counts_by_class"]=={
        "BROKER_CALCULATION":2,"VIRTUAL_MODEL":1,"OTHER_UNVERIFIED_SOURCE":1,"MISSING":1}
    assert float(evidence["recorded_fees_inr_by_class"]["BROKER_CALCULATION"])==4
    assert evidence["contract_note_reconciliation"]=="NOT_ESTABLISHED"


def test_evidence_account_discovery_is_owner_and_view_scoped():
    from app.services.strategy_execution_attribution import evidence_accounts
    intent("snapback","owned",account="alice-account")
    intent("gamma_move","foreign",uid="bob",account="bob-account")
    uid,account=sim_uid("alice"),sim_account_id("alice")
    intent("ema_trend","virtual",uid=uid,account=account)
    assert evidence_accounts("alice")=={"accounts":["alice-account"],"tenant_kind":"LIVE_TENANT"}
    assert evidence_accounts("bob")=={"accounts":["bob-account"],"tenant_kind":"LIVE_TENANT"}
    assert evidence_accounts(uid)=={"accounts":[account],"tenant_kind":"SIMULATION"}
