"""Unknown charges fence increases; calculated costs are exact and restart safe."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import pytest
from app.services import db, fee_safety
from app.services.execution_service import CanonicalExecutionService, ExposureEffect
from app.services.kite_engine import fill_ledger as ledger, state

@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(db, '_DB_PATH', str(tmp_path / 'fees.db'))
    db.init()

def fill():
    ledger.record(account_id='a', uid='u', symbol='OPT', exchange='NFO', side='BUY',
        order_id='o1', cumulative_quantity=10, cumulative_value=1000, source='entry')

def client(total=5):
    return NS(_is_paper=False, _account_id='a',
        get_orders=AsyncMock(return_value=[dict(order_id='o1', tradingsymbol='OPT',
            exchange='NFO', transaction_type='BUY', filled_quantity=10,
            average_price=100, product='NRML')]),
        order_charges=AsyncMock(return_value=[dict(order_id='o1', charges=dict(total=total))]))

@pytest.mark.parametrize('origin', ['sterling-kite', 'gamma_move', 'snapback', 'price_rules'])
def test_unknown_cost_blocks_all_origins_but_management_remains_available(origin):
    fill()
    assert fee_safety.admission_blocker('u','a')[0] == 'broker_fees_pending'
    allowed, reason = CanonicalExecutionService().is_trading_allowed(uid='u',account_id='a',strategy_id=origin)
    assert not allowed and 'charges' in reason.lower()
    for effect in (ExposureEffect.REDUCE_EXPOSURE, ExposureEffect.PROTECT_POSITION):
        assert CanonicalExecutionService().is_trading_allowed(uid='u',account_id='a',exposure_effect=effect)[0]
    assert fee_safety.admission_blocker('u','other') == ('','')
    assert fee_safety.admission_blocker('u','paper') == ('','')

@pytest.mark.asyncio
@pytest.mark.parametrize('total', [0, 5])
async def test_explicit_zero_is_known_and_positive_fees_reduce_pnl(total):
    fill(); c=client(total)
    await fee_safety.refresh(c,'u','a')
    assert fee_safety.admission_blocker('u','a') == ('','')
    inv=ledger.inventory('a','u','OPT')
    assert inv.fees == total and inv.realized_pnl == -total and inv.fees_complete
    await fee_safety.refresh(c,'u','a')
    assert c.order_charges.await_count == 1
    db.init()
    assert fee_safety.admission_blocker('u','a') == ('','')

@pytest.mark.asyncio
@pytest.mark.parametrize('quote', [[], [{}], [{'charges':{}}], [{'charges':{'total':-1}}],
    [{'charges':{'total':float('nan')}}], [{'order_id':'foreign','charges':{'total':0}}]])
async def test_missing_invalid_or_foreign_quote_never_becomes_zero(quote):
    fill(); c=client();c.order_charges.return_value=quote
    await fee_safety.refresh(c,'u','a')
    assert fee_safety.admission_blocker('u','a')[0]
    assert not ledger.inventory('a','u','OPT').fees_complete

@pytest.mark.asyncio
async def test_read_failure_is_durable_and_repair_clears_fault():
    fill(); c=client(); c.order_charges.side_effect=RuntimeError('offline')
    await fee_safety.refresh(c,'u','a'); db.init()
    assert fee_safety.admission_blocker('u','a')[0]=='fee_reconciliation_required'
    c.order_charges.side_effect=None
    await fee_safety.refresh(c,'u','a')
    assert fee_safety.admission_blocker('u','a')==('','')

@pytest.mark.asyncio
async def test_gamma_exit_cost_is_additive_and_deduplicated():
    day=ledger.ist_today()
    state.record_realized_pnl_once('u','gamma-unwind:a:o1',100,day_iso=day,
                                  source="gamma_unwind:fixture",account_id="a")
    c=client(7)
    c.get_orders.return_value[0].update(transaction_type="SELL",status="COMPLETE")
    await fee_safety.refresh(c,'u','a'); await fee_safety.refresh(c,'u','a')
    with db._conn() as conn:
        events=conn.execute('SELECT event_key,pnl FROM kite_realized_pnl_events WHERE uid=?',('u',)).fetchall()
    assert sum(r['pnl'] for r in events)==93
    assert any(r['event_key']=='broker-fees:a:o1:10' for r in events)
    assert fee_safety.admission_blocker('u','a')==('','')
    assert c.order_charges.await_count==1

@pytest.mark.asyncio
async def test_gamma_partial_charge_watermarks_book_only_additional_cost():
    import time
    now=int(time.time()*1000)
    with db.connection() as conn:
        conn.execute('''INSERT INTO kite_order_intents
            (intent_key,uid,account_id,strategy_id,generation_id,signal_id,exchange,symbol,
             side,quantity,tag,state,order_id,payload_json,observed_quantity,observed_value,created_ms,updated_ms)
            VALUES ('i','u','a','gamma_move','g','s','NFO','OPT','BUY',20,'t','FILLED_PARTIAL','o1',
                    '{"product":"NRML"}',10,1000,?,?)''',(now,now))
    c=client(5)
    await fee_safety.refresh(c,'u','a')
    with db.connection() as conn:
        conn.execute("UPDATE kite_order_intents SET observed_quantity=20,observed_value=2000 WHERE intent_key='i'")
    assert fee_safety.admission_blocker('u','a')[0]=='broker_fees_pending'
    c.get_orders.return_value[0]["filled_quantity"]=20
    c.order_charges.return_value=[dict(order_id='o1',charges=dict(total=8))]
    await fee_safety.refresh(c,'u','a'); await fee_safety.refresh(c,'u','a')
    with db._conn() as conn:
        rows=conn.execute("SELECT pnl FROM kite_realized_pnl_events WHERE uid='u'").fetchall()
    assert sorted(r['pnl'] for r in rows)==[-5,-3]
    assert fee_safety.admission_blocker('u','a')==('','')

@pytest.mark.asyncio
async def test_fill_arriving_during_quote_cannot_be_marked_costed():
    fill(); c=client()
    async def quote(_):
        ledger.record(account_id='a',uid='u',symbol='OPT',exchange='NFO',side='BUY',
            order_id='o1',cumulative_quantity=20,cumulative_value=2000,source='entry')
        return [dict(order_id='o1',charges=dict(total=5))]
    c.order_charges.side_effect=quote
    await fee_safety.refresh(c,'u','a')
    assert fee_safety.admission_blocker('u','a')[0]=='fee_reconciliation_required'
    assert not ledger.inventory('a','u','OPT').fees_complete

@pytest.mark.asyncio
async def test_foreign_history_cannot_cost_our_execution():
    fill(); c=client(); c.get_orders.return_value=[]
    c.get_order_history=AsyncMock(return_value=[dict(order_id='foreign')])
    await fee_safety.refresh(c,'u','a')
    assert fee_safety.admission_blocker('u','a')[0]=='fee_reconciliation_required'
    c.order_charges.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("key,value",[
    ("exchange","BFO"),("tradingsymbol","FOREIGN"),("transaction_type","SELL"),
    ("product","MIS"),("quantity",True),("quantity",9),("average_price",101),
    ("average_price",float("nan")),
])
async def test_conflicting_broker_charge_echo_never_costs_ledger(key,value):
    fill(); c=client()
    c.order_charges.return_value=[{"order_id":"o1",key:value,"charges":{"total":5}}]
    await fee_safety.refresh(c,'u','a')
    assert not ledger.inventory('a','u','OPT').fees_complete
    assert fee_safety.admission_blocker('u','a')[0]


@pytest.mark.asyncio
async def test_binding_generation_change_during_quote_cannot_cost_ledger():
    fill(); c=client()
    c._account_generation="before"
    async def quote(_):
        c._account_generation="after"
        return [{"order_id":"o1","charges":{"total":5}}]
    c.order_charges.side_effect=quote
    await fee_safety.refresh(c,'u','a')
    assert not ledger.inventory('a','u','OPT').fees_complete
    assert fee_safety.admission_blocker('u','a')[0]=='fee_reconciliation_required'


@pytest.mark.asyncio
async def test_recovery_quotes_latest_order_even_when_only_earlier_increment_missing():
    fill()
    ledger.record(account_id='a',uid='u',symbol='OPT',exchange='NFO',side='BUY',
        order_id='o1',cumulative_quantity=20,cumulative_value=2100,source='entry',
        fees=1,fees_source='broker_calculated')
    c=client()
    c.get_orders.return_value[0].update(filled_quantity=20,average_price=105)
    await fee_safety.refresh(c,'u','a')
    body=c.order_charges.await_args.args[0][0]
    assert body['quantity']==20 and body['average_price']==105
    assert ledger.inventory('a','u','OPT').fees_complete


@pytest.mark.asyncio
async def test_duplicate_order_lookup_and_stale_value_refuse():
    fill(); c=client()
    c.get_orders.return_value *= 2
    await fee_safety.refresh(c,'u','a')
    c.order_charges.assert_not_awaited()
    c.get_orders.return_value=c.get_orders.return_value[:1]
    c.get_orders.return_value[0]["average_price"]=99
    await fee_safety.refresh(c,'u','a')
    c.order_charges.assert_not_awaited()
    assert not ledger.inventory('a','u','OPT').fees_complete


def test_fee_value_fence_is_independent_of_quantity():
    fill()
    with pytest.raises(ValueError,match="fee_value_changed_during_quote"):
        ledger.apply_fees(account_id='a',uid='u',symbol='OPT',order_id='o1',
            fees=5,expected_quantity=10,expected_value=999)
    assert not ledger.inventory('a','u','OPT').fees_complete


def _gamma_intent():
    import time
    now=int(time.time()*1000)
    with db.connection() as conn:
        conn.execute("""INSERT INTO kite_order_intents
            (intent_key,uid,account_id,strategy_id,generation_id,signal_id,exchange,symbol,
             side,quantity,tag,state,order_id,payload_json,observed_quantity,observed_value,created_ms,updated_ms)
            VALUES ('gi','u','a','gamma_move','g','s','NFO','OPT','BUY',20,'gt','PARTIAL','go',
                    '{"product":"NRML"}',10,1000,?,?)""",(now,now))
    return dict(order_id="go",exchange="NFO",tradingsymbol="OPT",
                transaction_type="BUY",quantity=10,average_price=100,product="NRML")


def test_gamma_fee_concurrent_duplicate_is_one_durable_debit():
    from concurrent.futures import ThreadPoolExecutor
    from app.services.gamma_fee_settlement import settle
    order=_gamma_intent()
    day=ledger.ist_today()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(lambda _:settle("u","a",order,day,5),range(24)))
    assert results.count(True)==1 and results.count(False)==23
    with db.connection() as conn:
        rows=conn.execute("SELECT pnl FROM kite_realized_pnl_events WHERE uid='u'").fetchall()
    assert [r["pnl"] for r in rows]==[-5]


def test_gamma_fee_watermark_conflict_and_late_fill_refuse_without_double_debit():
    from app.services.gamma_fee_settlement import settle
    order=_gamma_intent()
    day=ledger.ist_today()
    assert settle("u","a",order,day,5)
    with pytest.raises(ValueError,match="same_watermark_conflict"):
        settle("u","a",order,day,6)
    with db.connection() as conn:
        conn.execute("UPDATE kite_order_intents SET observed_quantity=20,observed_value=2000 WHERE intent_key='gi'")
    with pytest.raises(ValueError,match="watermark_changed"):
        settle("u","a",order,day,5)
    assert settle("u","a",{**order,"quantity":20},day,8)
    assert not settle("u","a",{**order,"quantity":20},day,8)
    with db.connection() as conn:
        rows=conn.execute("SELECT pnl FROM kite_realized_pnl_events WHERE uid='u'").fetchall()
    assert sorted(r["pnl"] for r in rows)==[-5,-3]


def test_gamma_fee_refuses_signed_ledger_overlap():
    from app.services.gamma_fee_settlement import settle
    order=_gamma_intent()
    ledger.record(account_id='a',uid='u',symbol='OPT',exchange='NFO',side='BUY',
        order_id='go',cumulative_quantity=10,cumulative_value=1000,source='entry')
    with pytest.raises(ValueError,match="path_overlap"):
        settle("u","a",order,ledger.ist_today(),5)
    with db.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM kite_realized_pnl_events WHERE uid='u'").fetchone()[0]==0


def test_signed_fee_writer_refuses_existing_additive_gamma_debit():
    from app.services.gamma_fee_settlement import settle
    order=_gamma_intent()
    assert settle("u","a",order,ledger.ist_today(),5)
    result=ledger.record(account_id='a',uid='u',symbol='OPT',exchange='NFO',side='BUY',
        order_id='go',cumulative_quantity=10,cumulative_value=1000,source='entry',
        fees=5,fees_source="broker_calculated")
    assert not result.accepted and result.reason=="fee_accounting_path_overlap"
    assert result.reconciliation_required and result.inventory.net_quantity==0
    with db.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM kite_execution_increments WHERE uid='u'").fetchone()[0]==0


def test_signed_fee_writer_refuses_legacy_overlap():
    fill()
    state.record_realized_pnl_once('u','broker-fees:a:o1:10',-5,
        day_iso=ledger.ist_today(),source="broker_calculated_fees",account_id="a")
    with pytest.raises(ValueError,match="path_overlap"):
        ledger.apply_fees(account_id='a',uid='u',symbol='OPT',order_id='o1',fees=5,
                          expected_quantity=10,expected_value=1000)
    assert not ledger.inventory('a','u','OPT').fees_complete


def test_malformed_existing_gamma_fee_receipt_does_not_clear_admission():
    _gamma_intent()
    state.record_realized_pnl_once('u','broker-fees:a:go:10',-5,
                                  day_iso=ledger.ist_today(),source="unverified",account_id="a")
    assert fee_safety.admission_blocker('u','a')[0]=='broker_fees_unreadable'


def test_older_success_cannot_clear_newer_fee_fault():
    key="fee_reconciliation_fault:u:a"
    fee_safety._write_fault(key,"error:old")
    observed=db.get_config_strict(key)
    fee_safety._write_fault(key,"error:new")
    assert not fee_safety._clear_fault_if_unchanged(key,observed)
    assert db.get_config_strict(key)=="error:new"
    assert fee_safety._clear_fault_if_unchanged(key,"error:new")
    assert db.get_config_strict(key)==""


@pytest.mark.asyncio
async def test_cross_day_signed_order_does_not_use_current_calculator(monkeypatch):
    from datetime import datetime,timedelta,timezone
    ist=timezone(timedelta(hours=5,minutes=30))
    today=datetime.now(ist).replace(hour=10,minute=0,second=0,microsecond=0)
    first=int((today-timedelta(days=1)).timestamp()*1000)
    second=int(today.timestamp()*1000)
    ledger.record(account_id='a',uid='u',symbol='OPT',exchange='NFO',side='BUY',
        order_id='o1',cumulative_quantity=10,cumulative_value=1000,source='entry',exchange_ts_ms=first)
    ledger.record(account_id='a',uid='u',symbol='OPT',exchange='NFO',side='BUY',
        order_id='o1',cumulative_quantity=20,cumulative_value=2000,source='entry',exchange_ts_ms=second)
    c=client()
    await fee_safety.refresh(c,'u','a')
    c.order_charges.assert_not_awaited()
    assert fee_safety.admission_blocker('u','a')[0]
    assert not ledger.inventory('a','u','OPT').fees_complete


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value",[("filled_quantity",20),("average_price",101),("product","MIS")])
async def test_gamma_known_product_still_requires_exact_current_broker_watermark(field,value):
    _gamma_intent()
    c=client()
    c.get_orders.return_value[0].update(order_id="go",**{field:value})
    await fee_safety.refresh(c,"u","a")
    c.order_charges.assert_not_awaited()
    assert fee_safety.admission_blocker("u","a")[0]
    with db.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM kite_realized_pnl_events WHERE uid='u'").fetchone()[0]==0


def test_dated_fee_writer_refuses_cross_day_even_when_quantity_matches():
    from datetime import date,timedelta
    fill()
    yesterday=(date.fromisoformat(ledger.ist_today())-timedelta(days=1)).isoformat()
    with pytest.raises(ValueError,match="fee_session_changed_or_cross_day_order"):
        ledger.apply_fees(account_id="a",uid="u",symbol="OPT",order_id="o1",fees=5,
                          expected_quantity=10,expected_value=1000,expected_day=yesterday)
    assert not ledger.inventory("a","u","OPT").fees_complete


def test_dated_order_evidence_requires_explicit_timestamp_for_history():
    from app.services.broker_charge_evidence import order_day_matches
    day="2026-11-27"
    assert order_day_matches({},day)
    assert not order_day_matches({},day,require_timestamp=True)
    assert order_day_matches({"order_timestamp":"2026-11-27 09:20:00"},day,require_timestamp=True)
    assert not order_day_matches({"order_timestamp":"2026-11-26 15:20:00"},day)
    assert order_day_matches({"order_timestamp":"2026-11-26T20:00:00+00:00"},day)
    assert not order_day_matches({"order_timestamp":True},day)


@pytest.mark.asyncio
async def test_gamma_legacy_partial_fee_prefix_is_not_terminal_evidence():
    day=ledger.ist_today()
    state.record_realized_pnl_once("u","gamma-unwind:a:o1",100,day_iso=day,
                                  source="gamma_unwind:fixture",account_id="a")
    state.record_realized_pnl_once("u","broker-fees:a:o1:5",-3,day_iso=day,
                                  source="broker_calculated_fees",account_id="a")
    c=client(7)
    c.get_orders.return_value[0].update(transaction_type="SELL",status="OPEN")
    assert fee_safety.admission_blocker("u","a")[0]=="broker_fees_pending"
    await fee_safety.refresh(c,"u","a")
    c.order_charges.assert_not_awaited()
    assert fee_safety.admission_blocker("u","a")[0]
    c.get_orders.return_value[0]["status"]="COMPLETE"
    await fee_safety.refresh(c,"u","a")
    assert fee_safety.admission_blocker("u","a")==("","")
    with db.connection() as conn:
        assert conn.execute("SELECT SUM(pnl) FROM kite_realized_pnl_events WHERE uid='u'").fetchone()[0]==93


def test_gamma_unscoped_exit_receipt_cannot_certify_charges():
    day=ledger.ist_today()
    state.record_realized_pnl_once("u","gamma-unwind:a:o1",100,day_iso=day)
    assert fee_safety.admission_blocker("u","a")[0]=="broker_fees_unreadable"


@pytest.mark.asyncio
async def test_recovery_quotes_observed_order_type_and_variety():
    fill()
    c=client()
    c.get_orders.return_value[0].update(order_type="LIMIT",variety="amo")
    await fee_safety.refresh(c,"u","a")
    body=c.order_charges.await_args.args[0][0]
    assert body["order_type"]=="LIMIT" and body["variety"]=="amo"
    assert ledger.inventory("a","u","OPT").fees_complete


@pytest.mark.parametrize("field,value",[("product","MIS"),("transaction_type","SELL"),
    ("exchange","BFO"),("tradingsymbol","OTHER"),("order_id","foreign")])
def test_signed_fee_writer_rechecks_durable_identity(field,value):
    ledger.record(account_id="a",uid="u",symbol="OPT",exchange="NFO",side="BUY",
        order_id="o1",cumulative_quantity=10,cumulative_value=1000,source="entry",
        raw={"product":"NRML"})
    order=dict(order_id="o1",tradingsymbol="OPT",exchange="NFO",
        product="NRML",transaction_type="BUY",quantity=10,average_price=100)
    order[field]=value
    with pytest.raises(ValueError,match="fee_order_"):
        ledger.apply_fees(account_id="a",uid="u",symbol="OPT",order_id="o1",
            fees=5,source="broker_calculated",expected_order=order)
    assert not ledger.inventory("a","u","OPT").fees_complete


@pytest.mark.asyncio
async def test_explicit_invalid_order_parameters_never_become_estimator_defaults():
    fill()
    c=client()
    c.get_orders.return_value[0]["order_type"]=None
    await fee_safety.refresh(c,"u","a")
    c.order_charges.assert_not_awaited()
    assert not ledger.inventory("a","u","OPT").fees_complete


@pytest.mark.parametrize("signed_uid",["u","other"])
def test_gamma_gross_writer_rejects_signed_order_before_fees(signed_uid):
    ledger.record(account_id="a",uid=signed_uid,symbol="OPT",exchange="NFO",
        side="SELL",order_id="gross",cumulative_quantity=10,
        cumulative_value=1000,source="exit")
    with pytest.raises(ValueError,match="fee_accounting_path_overlap"):
        state.record_realized_pnl_once("u","gamma-unwind:a:gross",100,
            source="gamma_unwind:exit",account_id="a")
    with db.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM kite_realized_pnl_events").fetchone()[0]==0


@pytest.mark.parametrize("gross_uid",["u","other"])
def test_signed_writer_rejects_existing_gamma_gross_order_before_fees(gross_uid):
    assert state.record_realized_pnl_once(gross_uid,"gamma-unwind:a:gross",100,
        source="gamma_unwind:exit",account_id="a")
    result=ledger.record(account_id="a",uid="u",symbol="OPT",exchange="NFO",
        side="SELL",order_id="gross",cumulative_quantity=10,
        cumulative_value=1000,source="exit")
    assert not result.accepted and result.reconciliation_required
    assert result.reason=="fee_accounting_path_overlap"
    with db.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM kite_execution_increments").fetchone()[0]==0


def test_gamma_gross_overlap_checks_exact_account_and_order():
    fill()
    assert state.record_realized_pnl_once("u","gamma-unwind:b:o1",10,
        source="gamma_unwind:exit",account_id="b")
    assert state.record_realized_pnl_once("u","gamma-unwind:a:o10",10,
        source="gamma_unwind:exit",account_id="a")


def test_gamma_gross_receipt_is_account_order_unique_across_owners():
    key="gamma-unwind:a:owned"
    assert state.record_realized_pnl_once("u",key,100,
        source="gamma_unwind:exit",account_id="a")
    assert not state.record_realized_pnl_once("u",key,100,
        source="gamma_unwind:exit",account_id="a")
    with pytest.raises(ValueError,match="gamma_exit_event_owner_conflict"):
        state.record_realized_pnl_once("other",key,100,
            source="gamma_unwind:exit",account_id="a")
    with db.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM kite_realized_pnl_events WHERE event_key=?",(key,)).fetchone()[0]==1


@pytest.mark.parametrize("owner,strategy,side",[
    ("other","gamma_move","SELL"),("u","snapback","SELL"),("u","gamma_move","BUY")])
def test_gamma_gross_refuses_nonmatching_canonical_exit(owner,strategy,side):
    _gamma_intent()
    with db.connection() as conn:
        conn.execute("UPDATE kite_order_intents SET uid=?,strategy_id=?,side=? WHERE intent_key='gi'",
            (owner,strategy,side))
    with pytest.raises(ValueError,match="gamma_exit_event_order_conflict"):
        state.record_realized_pnl_once("u","gamma-unwind:a:go",100,
            source="gamma_unwind:exit",account_id="a")


@pytest.mark.parametrize("key,pnl,source",[
    ("gamma-unwind:a:go",100,"gamma_unwind:exit"),
    ("broker-fees:a:go:5",-2,"broker_calculated_fees")])
def test_gamma_fee_settlement_refuses_foreign_historical_event(key,pnl,source):
    from app.services.gamma_fee_settlement import settle
    order=_gamma_intent()
    # Deliberately inject pre-fence retained history, not a new valid booking.
    with db.connection() as conn:
        conn.execute("""INSERT INTO kite_realized_pnl_events
            (uid,event_key,day_iso,pnl,source,created_ms,account_id)
            VALUES (?,?,?,?,?,?,?)""",("other",key,ledger.ist_today(),pnl,source,1,"a"))
    with pytest.raises(ValueError,match="gamma_fee_owner_conflict"):
        settle("u","a",order,ledger.ist_today(),5)
    with db.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM kite_realized_pnl_events WHERE uid='u'").fetchone()[0]==0


def test_gamma_fallback_receipt_requires_unique_account_order_owner():
    from app.services.gamma_fee_settlement import terminal_exit_costed
    day=ledger.ist_today()
    with db.connection() as conn:
        for uid in ("u","other"):
            conn.execute("""INSERT INTO kite_realized_pnl_events
                (uid,event_key,day_iso,pnl,source,created_ms,account_id)
                VALUES (?,?,?,?,?,?,?)""",(uid,"gamma-unwind:a:go",day,100,"gamma_unwind:exit",1,"a"))
        with pytest.raises(ValueError,match="gamma_fee_exit_receipt_unverified"):
            terminal_exit_costed(conn,"u","a","go",day)


@pytest.mark.parametrize("changes,new_total",[
    ({"quantity":20},7),({"quantity":5},3),
    ({"broker_status":"CANCELLED"},5),({},6)])
def test_gamma_terminal_fee_receipt_cannot_be_restated(changes,new_total):
    from app.services.gamma_fee_settlement import settle,terminal_exit_costed,_terminal_key
    day=ledger.ist_today()
    state.record_realized_pnl_once("u","gamma-unwind:a:terminal",100,
        source="gamma_unwind:exit",account_id="a",day_iso=day)
    order=dict(order_id="terminal",exchange="NFO",tradingsymbol="OPT",
        transaction_type="SELL",quantity=10,average_price=100,product="NRML",
        broker_status="COMPLETE")
    assert settle("u","a",order,day,5)
    assert not settle("u","a",order,day,5)
    key=_terminal_key("u","a","terminal")
    with db.connection() as conn:
        before=conn.execute("SELECT value FROM system_config WHERE key=?",(key,)).fetchone()[0]
    with pytest.raises(ValueError,match="gamma_fee_terminal_receipt_conflict"):
        settle("u","a",{**order,**changes},day,new_total)
    with db.connection() as conn:
        assert terminal_exit_costed(conn,"u","a","terminal",day)
        assert conn.execute("SELECT value FROM system_config WHERE key=?",(key,)).fetchone()[0]==before
        assert conn.execute("SELECT SUM(pnl) FROM kite_realized_pnl_events WHERE uid='u'").fetchone()[0]==95


def test_gamma_terminal_fee_corrupt_receipt_not_repaired_by_replay():
    from app.services.gamma_fee_settlement import settle,_terminal_key
    day=ledger.ist_today()
    state.record_realized_pnl_once("u","gamma-unwind:a:terminal",100,
        source="gamma_unwind:exit",account_id="a",day_iso=day)
    order=dict(order_id="terminal",exchange="NFO",tradingsymbol="OPT",
        transaction_type="SELL",quantity=10,average_price=100,product="NRML",
        broker_status="COMPLETE")
    assert settle("u","a",order,day,5)
    key=_terminal_key("u","a","terminal")
    with db.connection() as conn:
        conn.execute("UPDATE system_config SET value='{}' WHERE key=?",(key,))
    with pytest.raises(ValueError,match="gamma_fee_terminal_receipt_invalid"):
        settle("u","a",order,day,5)
    with db.connection() as conn:
        assert conn.execute("SELECT value FROM system_config WHERE key=?",(key,)).fetchone()[0]=="{}"
        assert conn.execute("SELECT SUM(pnl) FROM kite_realized_pnl_events WHERE uid='u'").fetchone()[0]==95


def test_late_gamma_journal_cannot_hide_terminal_receipt_conflict():
    from app.services.gamma_fee_settlement import settle
    day=ledger.ist_today()
    state.record_realized_pnl_once("u","gamma-unwind:a:go",100,
        source="gamma_unwind:exit",account_id="a",day_iso=day)
    order=dict(order_id="go",exchange="NFO",tradingsymbol="OPT",
        transaction_type="SELL",quantity=10,average_price=100,product="NRML",
        broker_status="COMPLETE")
    assert settle("u","a",order,day,5)
    _gamma_intent()
    assert fee_safety.admission_blocker("u","a")[0]=="broker_fees_unreadable"
    with db.connection() as conn:
        conn.execute("UPDATE kite_order_intents SET side='SELL',state='FILLED',quantity=10 WHERE intent_key='gi'")
    assert fee_safety.admission_blocker("u","a")==("","")
    with db.connection() as conn:
        conn.execute("UPDATE kite_order_intents SET state='CANCELLED' WHERE intent_key='gi'")
    assert fee_safety.admission_blocker("u","a")[0]=="broker_fees_unreadable"


def test_new_signed_fill_freezes_product_across_restart_and_repeat():
    import json
    common=dict(account_id="a",uid="u",symbol="OPT",exchange="NFO",side="BUY",
                order_id="o1",source="entry")
    assert ledger.record(**common,cumulative_quantity=10,cumulative_value=1000,
                         raw={"product":"NRML"}).accepted
    db.init()
    assert ledger.record(**common,cumulative_quantity=20,cumulative_value=2000).accepted
    with db.connection() as conn:
        rows=conn.execute("""SELECT product_identity,raw_json FROM kite_execution_increments
            WHERE account_id='a' AND order_id='o1' ORDER BY cumulative_quantity""").fetchall()
        assert [row["product_identity"] for row in rows]==["NRML","NRML"]
        assert json.loads(rows[1]["raw_json"])=={}
    conflict=ledger.record(**common,cumulative_quantity=20,cumulative_value=2000,
                           raw={"product":"MIS"})
    assert not conflict.accepted and conflict.reconciliation_required
    with db.connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM kite_execution_increments").fetchone()[0]==2


def test_unknown_signed_fill_product_is_not_imputed_on_restart():
    fill()
    db.init()
    with db.connection() as conn:
        assert conn.execute("SELECT product_identity FROM kite_execution_increments").fetchone()[0]==""


@pytest.mark.parametrize("mutation",["journal","raw"])
def test_inventory_and_broker_attribution_reject_contradictory_product(mutation):
    import json
    from app.services.strategy_inventory_reconciliation import build_inventory_report
    from app.services.strategy_broker_reconciliation import compare_derivatives

    # A canonical signed strategy, not Gamma's separate additive path.
    _gamma_intent()
    with db.connection() as conn:
        conn.execute("""UPDATE kite_order_intents
            SET strategy_id='sterling-kite',state='FILLED',quantity=10
            WHERE intent_key='gi'""")
    assert ledger.record(account_id="a",uid="u",symbol="OPT",exchange="NFO",
        side="BUY",order_id="go",cumulative_quantity=10,cumulative_value=1000,
        source="entry",exchange_ts_ms=1700000000000,raw={"product":"NRML"},
        fees=5,fees_source="broker_calculated").accepted
    before=build_inventory_report("u","a")
    assert before["holdings"][0]["status"]=="EXCLUSIVE_RECORDED_LEDGER",before
    assert before["holdings"][0]["exclusive_product"]=="NRML"

    with db.connection() as conn:
        if mutation=="journal":
            conn.execute("UPDATE kite_order_intents SET payload_json=? WHERE intent_key='gi'",
                (json.dumps({"product":"MIS"}),))
        else:
            conn.execute("UPDATE kite_execution_increments SET raw_json=? WHERE order_id='go'",
                (json.dumps({"product":"MIS"}),))
    report=build_inventory_report("u","a")
    holding=report["holdings"][0]
    assert holding["status"]=="UNALLOCATED"
    assert "PRODUCT_EVIDENCE_CONFLICT_OR_MISSING" in holding["reasons"]
    assert holding["exclusive_product"] is None
    assert holding["exclusive_open_cost_basis_inr"] is None
    assert holding["exclusive_recorded_net_realized_inr"] is None
    rows,unknown=compare_derivatives(report,{("NFO","OPT","MIS"):10})
    assert unknown==["OPT"]
    assert rows[0]["status"]=="UNALLOCATED_LOCAL_HISTORY"
    assert rows[0]["exclusive_recorded_quantity"] is None
