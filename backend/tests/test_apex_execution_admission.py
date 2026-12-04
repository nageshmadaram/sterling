from datetime import date, datetime
from decimal import Decimal as D
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo
import pytest
from app.engines.apex.execution_admission import EntryLimits, prepare_entry
from app.engines.apex.scanner import Contract

DAY=date(2026,12,4)
NOW=int(datetime(2026,12,4,10,tzinfo=ZoneInfo("Asia/Kolkata")).timestamp()*1000)
SID="a"*64
LIMITS=EntryLimits(D("250"),D("2500"),D(".15"),D(".20"))

def fixture():
    c=Contract(123,"TEST26DEC100CE","TEST","NFO","NFO-OPT","CE",
               date(2026,12,29),D("100"),D(".05"),100)
    row=dict(token=123,symbol=c.symbol,side="CE",lot_size=100,
             expiry=c.expiry.isoformat(),timestamp_ms=NOW-100,
             signal_policy="APEX_C5_PREVIEW_V1",execution="NOT_MODELED",
             outcome_state="OBSERVING",entry="21.55",stop="19.55",
             target="22.70",structure_level="100",cost_points=".15")
    active=dict(durable_id=SID,emission=row,state="OBSERVING",
                target_observed=False,last_quote_ms=NOW-100,stop=D("19.55"))
    return NS(epoch=2,session_date=DAY,contracts={123:c},stocks={"TEST":456},
              shadow_active={123:active},
              display_options={123:dict(quote_ms=NOW-100,exchange_ms=NOW-1000,bid="21.50",ask="21.55")},
              display_stocks={456:dict(quote_ms=NOW-200,exchange_ms=NOW-1000,ltp="101")})

def run(e,**kw):
    args=dict(signal_id=SID,now_ms=NOW,connected=True,epoch=2,
              market_phase="continuous",limits=LIMITS)
    args.update(kw)
    return prepare_entry(e,**args)

def test_bounded_one_lot_buy():
    p=run(fixture())
    assert (p.quantity,p.limit_price,p.initial_stop,p.target)==(100,D("21.55"),D("19.55"),D("22.70"))
    assert p.planned_stop_risk_rupees==D("215")
    assert p.premium_loss_budget_used==D("2170")
    assert p.valid_until_ms==NOW+800
    assert p.side=="BUY" and p.product=="MIS"

@pytest.mark.parametrize("kw",[
    {"connected":False},{"epoch":3},{"market_phase":"closed"},
    {"signal_id":"b"*64},{"now_ms":NOW+2000},
    {"limits":EntryLimits(D("200"),D("2500"),D(".15"),D(".20"))},
    {"limits":EntryLimits(D("250"),D("2000"),D(".15"),D(".20"))},
    {"limits":EntryLimits(D("250"),D("2500"),D(".10"),D(".20"))},
])
def test_refuses_unverified_or_over_budget(kw):
    with pytest.raises(ValueError):
        run(fixture(),**kw)

@pytest.mark.parametrize("field,value",[
    ("target_observed",True),("state","COVERAGE_INTERRUPTED"),
    ("last_quote_ms",NOW-200),("stop",D("20")),
])
def test_rejects_changed_admission(field,value):
    e=fixture()
    e.shadow_active[123][field]=value
    with pytest.raises(ValueError):
        run(e)

@pytest.mark.parametrize("field,value",[
    ("ask","21.60"),("bid","19.55"),("bid","21.31"),
    ("exchange_ms",NOW-6000),("quote_ms",NOW+1),
])
def test_rejects_bad_book(field,value):
    e=fixture()
    e.display_options[123][field]=value
    with pytest.raises(ValueError):
        run(e)

def test_underlying_break_and_historical_row():
    e=fixture()
    e.display_stocks[456]["ltp"]="99"
    with pytest.raises(ValueError):
        run(e)
    e=fixture()
    e.shadow_active.clear()
    with pytest.raises(ValueError):
        run(e)

@pytest.mark.parametrize("value",[True,D("NaN"),D("0"),D("-1"),D("Infinity")])
def test_explicit_finite_execution_limits(value):
    with pytest.raises(ValueError):
        EntryLimits(value,D("2500"),D(".15"),D(".20"))
