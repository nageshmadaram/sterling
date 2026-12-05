from copy import deepcopy
from dataclasses import replace
from datetime import datetime
import pytest

from app.services import pcr_foreground_lifecycle as life
from app.engines.pcr.opportunity_lifecycle import ExitRules
from app.engines.pcr.recorder import Receipt

T=int(datetime.fromisoformat("2026-11-17T10:00:00+05:30").timestamp()*1000)
EXP="2026-11-26"
ALLOW=lambda *a:True
P=life.Policy(ExitRules(1000,60000,90000,120000,100,100,50,"target",True),50,10,2000,1,3,T+60000)


def frame(i=0,bid=8,ask=8.2,spot=100):
    t=T+i*1000
    row={"strike":100}
    for j,side in enumerate(("call","put")):
        row.update({side+"_symbol":side.upper(),side+"_token":j+1,side+"_units":50,
                    side+"_asof_ms":t,side+"_price":ask,side+"_tick_size":.05,
                    side+"_bid":bid,side+"_ask":ask,
                    side+"_depth":{"buy":[{"price":bid,"quantity":50,"orders":1}],
                                   "sell":[{"price":ask,"quantity":50,"orders":1}]}})
    f={"kind":"chain","provider":"kite","quote_evidence_version":1,"underlying":"NIFTY","exchange":"NFO",
       "asof_ms":t,"spot":spot,"spot_asof_ms":t,"expiries":[{"expiry":EXP,"rows":[row]}]}
    return f,Receipt(t-100,t,t+100)


def start(p=P,side="call"):
    card={"underlying":"NIFTY","exchange":"NFO","expiry":EXP,"strike":100,"side":side,
          "symbol":"CALL + PUT" if side=="dual" else side.upper(),"quantity":50,
          "spot":100,"entry_reference":16.4 if side=="dual" else 8.2,
          "max_entry":18 if side=="dual" else 9}
    result={"status":"candidate","card":card,"decision":{"entry_debit_cap":900}}
    f,r=frame()
    return life.start(result,f,r,p=p,now=T+200,allowed=ALLOW)


def next(state,i,bid=8,ask=8.2,spot=101):
    f,r=frame(i,bid,ask,spot)
    return life.advance(state,f,r,now=T+i*1000+200,allowed=ALLOW)


def test_target_and_missing_actual_pnl():
    s=start()
    assert life.public(s)["state"]=="watching"
    h=next(s,2)
    assert life.public(h)["entry_debit"]==410 and h["sampled_net_pnl"] is None
    z=next(h,3,10,10.2)
    x=life.public(z)
    assert x["state"]=="sampled_closed" and x["sampled_net_pnl"]==80
    assert x["actual_net_pnl"] is None and not x["atomic_fill_verified"]
    assert life.public(next(z,4))==x
    assert s["state"]=="watching" # transitions do not mutate prior state


def test_no_chase_and_structure_invalidation_before_entry():
    assert next(start(),2,9,9.2)["state"]=="missed"
    assert next(start(),2,8,8.2,99)["state"]=="invalidated"
    assert next(start(),61)["state"]=="missed"
    assert next(start(replace(P,hero_max_premium=8.5)),2,8.5,8.7)["state"]=="missed"


def test_trailing_and_censored_gap_never_infer_exit():
    p=replace(P,exit=replace(P.exit,exit_mode="trailing"))
    s=next(start(p),2)
    peak=next(s,3,12,12.2)
    assert peak["state"]=="sampled_holding"
    assert life.public(peak)["trail_reference"]==11
    closed=next(peak,4,10.5,10.7)
    assert closed["state"]=="sampled_closed" and closed["reason"]=="observed_trailing_exit"
    incomplete=next(s,100)
    assert incomplete["state"]=="incomplete" and incomplete["sampled_net_pnl"] is None


def test_dual_combined_cap_and_liquidation_window():
    p=replace(P,expiry_entry_cutoff_ms=T+10000,expiry_exit_start_ms=T+20000,
              expiry_exit_cutoff_ms=T+30000)
    s=start(p,side="dual")
    h=next(s,2)
    assert h["entry_debit"]==820
    z=next(h,20,8,8.2)
    assert z["state"]=="sampled_closed" and z["reason"]=="observed_expiry_liquidation"
    assert z["sampled_net_pnl"]==-30
    assert next(h,31)["state"]=="incomplete"


def test_identity_change_and_missing_receipt_censor():
    s=next(start(),2)
    f,r=frame(3)
    f["expiries"][0]["rows"][0]["call_token"]=77
    x=life.advance(s,f,r,now=T+3200,allowed=ALLOW)
    assert x["state"]=="incomplete" and x["exit_ms"] is None
    assert life.advance(s,f,None,now=T+3200,allowed=ALLOW)["state"]=="incomplete"
