"""Bounded, transient stock-option streaming research on existing subscriptions.

Permission is explicit server-operator evidence, not a browser checkbox or
proof of provider entitlement. No persisted quote data, no subscriptions,
no orders. One fixed window is evaluated; no hindsight window search.
"""
import asyncio
from dataclasses import asdict
from datetime import date
import json
import logging
import math
import os
import time

from app.engines.pcr import passive_stream as tap
from app.engines.pcr import scalp_research as engine
from app.engines.pcr.stream_adapter import scalp_ticks
from app.engines.pcr.execution_economics import EconomicsError, quantity, scalar
from app.engines.pcr.sampled_replay import day
from app.services.exchanges.kite import ticker_manager as ticker
from app.services import research_workspace as store

GRANT_ENV="STERLING_PCR_TRANSIENT_STREAM_GRANTS"


def now_ms():
    return time.time_ns()//1000000


def permission(owner,account,through_ms):
    """Read exact scoped operator grants. Empty/malformed configuration denies."""
    raw=os.environ.get(GRANT_ENV,"")
    if not raw or len(raw)>16384:
        raise store.ResearchError("Server-authorized Extended transient stream grant required")
    try:
        grants=json.loads(raw)
        if not isinstance(grants,list) or not 1<=len(grants)<=16:
            raise ValueError()
        matching=[]
        for g in grants:
            if (not isinstance(g,dict) or set(g)!={"owner","account","evidence_id","valid_until_ms","extended_allowed","transient_allowed"}
                    or not all(isinstance(g[k],str) and 0<len(g[k])<=128 for k in ("owner","account","evidence_id"))
                    or type(g["valid_until_ms"]) is not int or not 0<g["valid_until_ms"]<4102444800000
                    or g["extended_allowed"] is not True or g["transient_allowed"] is not True):
                raise ValueError()
            if (g["owner"],g["account"])==(owner,account):
                matching.append(g)
        if len(matching)==1 and through_ms<=matching[0]["valid_until_ms"]:
            return matching[0]
    except (TypeError,ValueError):
        pass
    raise store.ResearchError("Server-authorized Extended transient stream grant missing, invalid or expired")


async def enroll(client,account,underlying,expiry,symbol):
    """Resolve exact option and NSE cash stock from fresh authenticated masters."""
    cash=await client.get_apex_instrument_master("NSE")
    deriv=await client.get_apex_instrument_master("NFO")
    return resolve_contract(cash,deriv,account,underlying,expiry,symbol)


def resolve_contract(cash,deriv,account,underlying,expiry,symbol):
    """Exact identity from a shared authenticated master snapshot."""
    if not isinstance(cash,list) or not isinstance(deriv,list):
        raise EconomicsError("Authenticated instrument masters unavailable")
    stocks=[x for x in cash if isinstance(x,dict) and x.get("tradingsymbol")==underlying and x.get("exchange")=="NSE"
            and x.get("segment")=="NSE" and x.get("instrument_type")=="EQ"]
    options=[x for x in deriv if isinstance(x,dict) and x.get("tradingsymbol")==symbol and x.get("exchange")=="NFO"
             and x.get("segment")=="NFO-OPT" and x.get("name")==underlying and x.get("expiry")==expiry
             and x.get("instrument_type") in ("CE","PE")]
    if len(stocks)!=1 or len(options)!=1:
        raise EconomicsError("Exact stock-option and cash contract identity unavailable")
    o=options[0]
    cash_token=stocks[0].get("instrument_token")
    c=engine.Contract("kite",account,"NFO",underlying,symbol,o.get("instrument_token"),expiry,
                      "call" if o["instrument_type"]=="CE" else "put",o.get("lot_size"),
                      o.get("tick_size"),"stock_option")
    engine.validate_contract(c)
    strike=o.get("strike")
    scalar(strike)
    if type(cash_token) is not int or not 0<cash_token<2**53 or cash_token==c.token:
        raise EconomicsError("Invalid cash token mapping")
    return c,cash_token,strike


def scheduled_exit_price(ask, target_points, cost, size):
    """Round the hypothetical exit up only when float conversion loses value."""
    required = scalar(ask) + scalar(target_points) + scalar(cost, zero=True) / quantity(size)
    price = float(required)
    return math.nextafter(price, math.inf) if scalar(price) < required else price


def aligned_start(rows, cash_token, option_token, lag):
    """Ignore stale stream startup only. Freeze at the first time-aligned pair."""
    start = None
    for i, row in enumerate(rows):
        tick = row["tick"]
        stamp = tick.get("exchange_timestamp")
        receipt = row["callback_unix_ms"]
        if type(stamp) is not int or stamp <= 0 or not 0 <= receipt - stamp * 1000 <= lag:
            start = None
            continue
        if tick["instrument_token"] == cash_token:
            start, cash_ms = i, stamp * 1000
        elif start is not None and tick["instrument_token"] == option_token and 0 <= receipt - cash_ms <= lag:
            return rows[start:]
    return []


def decision_window(rows,cash_token,option_token):
    """Freeze the first option callback per distinct cash second, before reading prices.

    Keep intervening frames for sequence and depth validation. Never restart
    the window after a failed check or search later prices for a match.
    """
    start=None
    cash_time=last_used=None
    count=0
    for i,row in enumerate(rows):
        tick=row["tick"]
        if tick["instrument_token"]==cash_token:
            if start is None:
                start=i
            cash_time=tick.get("exchange_timestamp")
        elif start is not None and tick["instrument_token"]==option_token and cash_time!=last_used:
            last_used=cash_time
            count+=1
            if count==3:
                return rows[start:i+1]
    return []


async def capture(owner,account,contract,cash_token,strike,*,rules,duration_ms,session_allowed,grant,
                  decision_only=False):
    engine.validate_contract(contract)
    engine.validate_rules(rules)
    scalar(strike)
    if (contract.account!=account or type(cash_token) is not int or not 0<cash_token<2**53
            or cash_token==contract.token or type(duration_ms) is not int or not 3000<=duration_ms<=15000
            or not callable(session_allowed)):
        raise store.ResearchError("Invalid bounded transient stream enrollment")
    start=now_ms()
    if day(start)>=contract.expiry or not session_allowed(start,contract.venue):
        raise store.ResearchError("Regular non-expiry stock session required")
    if permission(owner,account,start+duration_ms+5000)!=grant:
        raise store.ResearchError("Transient stream authorization changed")
    cid=None
    try:
        info=await ticker.start_pcr_capture(owner,account,[cash_token,contract.token],capacity=1024,
                                             duration_ms=duration_ms+5000,transient=True)
        cid=info["capture_id"]
        await asyncio.sleep(duration_ms/1000)
        if permission(owner,account,now_ms())!=grant:
            raise store.ResearchError("Transient stream authorization changed")
        st=ticker.pcr_capture_status(owner,account)
        if st["capture_id"]!=cid:
            raise store.ResearchError("Transient stream binding changed")
        frames=tap.consume_transient(owner,account,cid)
        rows=[{"sequence":f.sequence,"epoch":f.snapshot.epoch,
               "callback_monotonic_ms":f.snapshot.received_ms,"callback_unix_ms":f.received_unix_ms,
               "tick":f.snapshot.tick} for f in frames]
        result={"version":"pcr-transient-scalp-v1","account_id":account,"contract":asdict(contract),
                "strike":strike,"capture_id":cid,"observations":len(rows),"option_observations":0,
                "status":"wait","reason":"Insufficient aligned streaming observations","decision":None,"signal":None,
                "replay":None,"actual_net_pnl":None,"qualified":False,"live_entry_authorized":False,
                "provider_entitlement_verified":False,"exchange_sequence_verified":False,
                "wire_arrival_verified":False,"new_subscriptions":0,"retention":"transient_memory_only",
                "market_wide":False,"performance_verified":False}
        all_rows = rows
        if decision_only:
            # consume_transient has already checked continuity for the whole tap.
            aligned = aligned_start(rows, cash_token, contract.token, rules.max_source_lag_ms)
            rows = decision_window(aligned, cash_token, contract.token)
            if not rows:
                cash = sum(r["tick"]["instrument_token"] == cash_token for r in all_rows)
                logging.getLogger(__name__).info(
                    "Extended PCR Scalp cash=%d options=%d first_pair=%s insufficient_window",
                    cash, len(all_rows) - cash, bool(aligned))
        if not rows:
            return result
        try:
            ticks=scalp_ticks(rows,contract=contract,stock_tokens={contract.underlying:cash_token},
                              capture_id=cid,max_lag_ms=rules.max_source_lag_ms,
                              **({"per_cash_second":True} if decision_only else {}))
            result["option_observations"]=len(ticks)
            if len(ticks)<3:
                return result
            d=engine.discover(ticks[:3],rules=rules,session_allowed=session_allowed)
            result.update(decision=d,status=d["status"],reason=d["reason"])
            if d["status"]=="candidate":
                t=ticks[2]
                result["signal"]={"source_ms":t.source_ms,"callback_ms":t.receipt_ms,"spot":t.spot,
                    "bid":t.bid,"ask":t.ask,"entry_cap":d["entry_cap"],"quantity":d["quantity"]}
                from app.services.pcr_scalp_observation import evidence
                result["signal"]["evidence"]=evidence(ticks,d)
                if decision_only:
                    from app.services.pcr_hits import scalp_exit
                    result["observed_exit"] = scalp_exit(all_rows, contract.token, result["signal"],
                                                         rules.max_hold_ms, session_allowed)
                if len(ticks)>=5:
                    result["replay"]=engine.evaluate(ticks,rules=rules,session_allowed=session_allowed)
                else:
                    result["reason"]="Insufficient later observations for sampled outcome"
            return result
        except EconomicsError as exc:
            if decision_only:
                category = next((k for k in ("stale", "depth", "aligned", "regressing", "tradable",
                                             "discontinuity", "gap", "session", "tick grid")
                                 if k in str(exc).lower()), "validation")
                logging.getLogger(__name__).info("Extended PCR Scalp rejected=%s", category)
            result.update(status="wait",reason=str(exc),decision=None,signal=None,replay=None)
            return result
    except ValueError as exc:
        raise store.ResearchError(str(exc)) from None
    finally:
        if cid is not None:
            tap.discard_transient(owner,account,cid)
