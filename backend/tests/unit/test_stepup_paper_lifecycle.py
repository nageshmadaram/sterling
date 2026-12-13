"""Synthetic paper-lifecycle regressions, not measured market outcomes."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from app.services.stepup_unified_paper import PaperLane, fees
from app.services.stepup_unified_portfolio import Limits
from app.services.stepup_dynamic_book import ms

START=datetime(2026,12,11,10,tzinfo=ZoneInfo("Asia/Kolkata"))
KEY="NSE:TEST"
ENTRY={"max_intent_age_ms":30000,"max_signal_age_ms":120000,
       "min_bid_return":.01,"max_ask_return":.05,"min_remaining_rr":1.5}
TRAIL={"activation_r":1.,"min_distance_r":.25,"max_distance_r":.5,
       "volatility_multiplier":1.,"window":2}
EXT={"min_locked_r":.25,"max_extension_ms":60000}


def lane_fixture(side, *, extension=False, adaptive=False, entry=True):
    limits=Limits(capital=100000,max_positions=1,per_position_cash_fraction=.2,
        aggregate_cash_fraction=.2,sector_cash_fraction=.2,
        direction_cash_fraction=.2,max_session_loss_fraction=.1)
    lane=PaperLane("unified",limits,slippage_bps=5,premium_risk_fraction=.2,
        max_spread_fraction=.1,entry_controls=ENTRY if entry else None,
        trailing_controls=TRAIL if adaptive else None,
        target_extension_controls=EXT if extension else None)
    contract={"key":"NFO:TEST"+side,"exchange":"NFO","side":side,"expiry":"2026-12-31",
              "strike":100,"lot_size":50,"instrument_token":1}
    direction="BUY" if side=="CE" else "SELL"
    stop,target=(95,120) if side=="CE" else (105,80)
    row={"symbol":KEY,"economic_id":"TEST","transitions":1,"direction":direction,
         "ltp":100,"stop":stop,"target":target,"data_eligible":True,"sector":"TEST",
         "original_qualified_at":START.isoformat(),"decisions":{"unified":{"qualified":True}}}
    return lane,contract,row


def frame(lane,c,row,offset,bid,ask=None,*,outcome="PENDING",target_at=None,
          qualified=True,token=1,quote_age_ms=500,quantity=50):
    observed=START+timedelta(seconds=offset)
    started=observed+timedelta(seconds=1)
    receipt=observed+timedelta(seconds=2)
    record={"outcome":outcome}
    if target_at is not None:
        record["outcome_at"]=(START+timedelta(seconds=target_at)).isoformat()
    outcomes={(KEY,1):record}
    rows={KEY:dict(row)}
    current=[dict(row)] if qualified else []
    evaluation={"raw_watches":current,"lanes":{"unified":current}}
    quotes={}
    if bid is not None:
        quotes[c["key"]]={"instrument_token":token,
            "exchange_timestamp":(receipt-timedelta(milliseconds=quote_age_ms)).isoformat(),
            "depth":{"buy":[{"price":bid,"quantity":quantity}],
                     "sell":[{"price":ask if ask is not None else bid+1,"quantity":quantity}]}}
    lane.prepare_exits(rows,observed,original_outcomes=outcomes)
    lane.step(rows,evaluation,{KEY:c} if qualified else {},quotes,
              observed,started,receipt,original_outcomes=outcomes)
    return receipt


def open_position(lane,c,row):
    frame(lane,c,row,0,100,101)
    assert len(lane.pending)==1 and not lane.positions
    assert lane.required_contracts()=={c["key"]:c}
    receipt=frame(lane,c,row,15,102,103)
    assert not lane.pending and len(lane.positions)==1
    p=lane.positions["TEST"]
    assert p.entry_at==ms(receipt)>p.intent.decided
    assert p.entry_fee==fees(c,"BUY",p.premium)>0
    return p


@pytest.mark.parametrize("side",["CE","PE"])
@pytest.mark.parametrize("adverse",[False,True])
def test_baseline_and_extension_full_lifecycle(side,adverse):
    base,c,row=lane_fixture(side,adaptive=True)
    trial,_,_=lane_fixture(side,extension=True,adaptive=True)
    for lane in (base,trial):
        p=open_position(lane,c,row)
        for t,bid in ((30,125),(45,130),(60,135)):
            frame(lane,c,row,t,bid)
        assert p.premium_guard.stage=="TRAILING"
        assert p.premium_guard.stop_net_inr>=.25*p.premium_guard.risk_inr
    at_target={**row,"ltp":row["target"]}
    for lane in (base,trial):
        frame(lane,c,at_target,75,140,outcome="TARGET_OBSERVED",target_at=74.9,qualified=False)
    assert len(base.trades)==1 and not base.positions
    assert base.trades[0]["exit_reason"]=="ORIGINAL_TARGET_OBSERVED"
    assert not trial.trades and trial.positions["TEST"].extension_deadline is not None
    assert trial.required_contracts()=={c["key"]:c}
    if adverse:
        # Premium stop is detected now; it cannot fill from the same response.
        frame(trial,c,at_target,90,105,outcome="TARGET_OBSERVED",target_at=74.9,qualified=False)
        assert trial.positions["TEST"].exit_reason=="option_net_trailing_stop"
        assert not trial.trades
        frame(trial,c,at_target,105,100,outcome="TARGET_OBSERVED",target_at=74.9,qualified=False)
    else:
        for t,bid in ((90,145),(105,150),(120,155),(135,160)):
            frame(trial,c,at_target,t,bid,outcome="TARGET_OBSERVED",target_at=74.9,qualified=False)
    assert len(trial.trades)==1 and not trial.positions
    for lane in (base,trial):
        report=lane.finish()
        trade=report["trades"][0]
        assert trade["exit_intent_at"]<trade["exit_quote_at"]<=trade["exit_at"]
        assert trade["entry_intent_at"]<trade["entry_at"]<trade["exit_at"]
        assert report["closed_trades"]==1 and report["unresolved_positions"]==0
        assert report["complete_net_pnl"]==pytest.approx(trade["net"])
        assert report["modeled_charges"]==pytest.approx(fees(c,"BUY",trade["buy_price_proxy"])+fees(c,"SELL",trade["sell_price_proxy"]))
        assert report["live_execution"] is False
    assert (trial.net<base.net) if adverse else (trial.net>base.net)


@pytest.mark.parametrize("reason,bid,ask,age,token,quantity,expected",[
    ("momentum",100,101,500,1,50,"PREMIUM_MOMENTUM_UNCONFIRMED"),
    ("chase",110,112,500,1,50,"PREMIUM_ENTRY_EXHAUSTED"),
    ("old quote",102,103,16000,1,50,"NO_LATER_EXECUTABLE_DEPTH"),
    ("wrong token",102,103,500,2,50,"NO_LATER_EXECUTABLE_DEPTH"),
    ("small depth",102,103,500,1,49,"NO_LATER_EXECUTABLE_DEPTH"),
])
def test_entry_confirmation_and_depth(reason,bid,ask,age,token,quantity,expected):
    lane,c,row=lane_fixture("CE")
    frame(lane,c,row,0,100,101)
    frame(lane,c,row,15,bid,ask,quote_age_ms=age,token=token,quantity=quantity)
    assert not lane.positions and not lane.trades
    assert any(e["kind"]=="ENTRY_CANCELLED" and e["reason"]==expected for e in lane.events)


@pytest.mark.parametrize("side",["CE","PE"])
def test_initial_stop_requires_later_bid(side):
    lane,c,row=lane_fixture(side)
    p=open_position(lane,c,row)
    frame(lane,c,row,30,70)
    assert p.exit_reason=="option_net_initial_stop" and not lane.trades
    frame(lane,c,row,45,65)
    assert len(lane.trades)==1
    assert lane.trades[0]["exit_quote_at"]>p.exit_at
    assert lane.trades[0]["net"]<0


def test_missing_depth_during_extension_never_creates_fill():
    lane,c,row=lane_fixture("CE",extension=True)
    p=open_position(lane,c,row)
    frame(lane,c,row,30,135)
    assert p.premium_guard.stage=="TRAILING"
    row={**row,"ltp":row["target"]}
    frame(lane,c,row,45,None,outcome="TARGET_OBSERVED",target_at=44.9,qualified=False)
    assert p.exit_reason=="TARGET_EXTENSION_DEPTH_UNAVAILABLE"
    assert lane.required_contracts()=={c["key"]:c} and not lane.trades
    report=lane.finish()
    assert report["unresolved_positions"]==1 and report["complete_net_pnl"] is None
    assert report["missing_mark_frames"]>0
