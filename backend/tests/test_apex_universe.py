from datetime import date
import pytest
from app.engines.apex.universe import discover

DAY=date(2026,11,27)

def equity(name,token):
    return dict(exchange="NSE",segment="NSE",instrument_type="EQ",tradingsymbol=name,instrument_token=token)

def option(token,strike,side="CE",name="ABC",lot=1000,expiry="2026-12-29"):
    return dict(exchange="NFO",segment="NFO-OPT",instrument_type=side,name=name,
                instrument_token=token,tradingsymbol=f"{name}{token}{side}",strike=strike,
                tick_size="0.05",lot_size=lot,expiry=expiry)

def test_real_listed_near_money_contracts_only():
    rows=[option(11,90),option(12,100),option(13,110),option(14,100,"PE"),
          option(15,100,name="NIFTY"),option(16,100,lot=500),
          option(17,100,expiry="2026-11-27")]
    u=discover([equity("ABC",1)],rows,{"ABC":101,"NIFTY":25000},
               session_date=DAY,master_date=DAY,strikes_per_side=1)
    assert [c.token for c in u.contracts]==[12,14]
    assert u.stock_tokens=={"ABC":1}
    assert u.eligible_contracts==4

def test_stale_master_rejected():
    with pytest.raises(ValueError,match="stale"):
        discover([],[],{},session_date=DAY,master_date=date(2026,11,26))

def test_capacity_is_explicit_not_silent_truncation():
    with pytest.raises(ValueError,match="capacity"):
        discover([equity("ABC",1)],[option(11,100),option(12,100,"PE")],{"ABC":100},
                 session_date=DAY,master_date=DAY,max_tokens=2)

def test_conflicting_contract_metadata_rejected():
    with pytest.raises(ValueError,match="conflicting"):
        discover([equity("ABC",1)],[option(11,100),option(11,105)],{"ABC":100},
                 session_date=DAY,master_date=DAY)


def test_opt_in_bounded_selection_keeps_complete_stock_pairs():
    rows=[option(11,100,name="ABC",lot=250),option(12,100,"PE",name="ABC",lot=250),
          option(13,100,name="DEF",lot=500),option(14,100,"PE",name="DEF",lot=500)]
    u=discover([equity("ABC",1),equity("DEF",2)],rows,{"ABC":100,"DEF":100},
               session_date=DAY,master_date=DAY,min_lot=1,strikes_per_side=1,
               max_tokens=3,bounded_selection=True)
    assert u.eligible_contracts==4 and u.eligible_stocks==2
    assert len(u.contracts)==2 and len(u.stock_tokens)==1
    assert {c.underlying for c in u.contracts}==set(u.stock_tokens)
    assert {c.option_type for c in u.contracts}=={"CE","PE"}
