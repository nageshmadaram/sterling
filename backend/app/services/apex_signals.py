"""Live market-data scanner; never submits orders or creates paper runs."""
import asyncio
import sqlite3
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.engines.apex.live_signals import SignalEngine, MIN_LOT
from app.engines.apex.market_data import prepare
from app.engines.apex.research_view import scope_key
from app.engines.apex.universe import discover
from app.services import apex_signal_history
from app.services.exchanges.kite import accounts, ticker_manager as ticker
from app.services.kite_engine.market_hours import session_phase

IST = ZoneInfo("Asia/Kolkata")
_states = {}


def _now():
    return datetime.now(IST)


def _account(owner):
    return accounts.get_active(owner)


def _usable(acct):
    return bool(acct and acct.connected and not acct.is_paper)


def status(owner):
    now = _now()
    market = session_phase(now, exchange="NFO")
    acct = _account(owner)
    account = str(acct.id) if acct else None
    state = _states.get(owner)
    scope = scope_key(owner, account)
    result = {"account_scope":scope,"session_date":now.date().isoformat(),
              "market_phase":market,"mode":"SIGNALS","live_execution":False,
              "phase":"READY","reason":None,"capture":None,"data":None}
    if not _usable(acct):
        result.update(phase="BLOCKED", reason="CONNECT_MARKET_DATA_ACCOUNT")
        return result
    if state and state["account"] != account and not state["task"].done():
        result.update(phase="BLOCKED",reason="ACCOUNT_TRANSITION")
        return result
    if state and state["account"] == account and state["date"] == now.date():
        engine = state.get("engine")
        health = ticker.apex_capture_status(owner,account) if state.get("captured") else {}
        connected = bool(market=="continuous" and state["phase"]=="RUNNING" and health.get("connected")
                         and engine is not None and engine.epoch==health.get("epoch"))
        result.update(phase=state["phase"],reason=state.get("reason"),capture=health or None,
                      data=engine.snapshot(int(now.timestamp()*1000),connected) if engine else None,
                      reference_stocks=state.get("reference_stocks"),
                      fresh_reference_stocks=state.get("fresh_reference_stocks"))
        if market!="continuous":
            result.update(phase="MARKET_CLOSED",reason=market)
        return result
    if market != "continuous":
        result.update(phase="MARKET_CLOSED",reason=market)
    return result


async def _scan(owner, state):
    account = state["account"]
    captured = False
    try:
        acct = _account(owner)
        if not _usable(acct) or str(acct.id)!=account:
            state.update(phase="BLOCKED",reason="CONNECT_MARKET_DATA_ACCOUNT")
            return
        client = await accounts.acquire_client(acct)
        day = state["date"]
        snap = await asyncio.wait_for(prepare(client,session_date=day,min_lot=MIN_LOT,allow_partial=True),timeout=60)
        universe = await asyncio.to_thread(discover,snap["nse_rows"],snap["nfo_rows"],snap["spots"],
            session_date=day,master_date=date.fromisoformat(snap["master_date"]),
            min_lot=MIN_LOT,strikes_per_side=1,max_tokens=512)
        scope = scope_key(owner, account)
        state["engine"] = SignalEngine(universe,day,on_signal=lambda row: apex_signal_history.record(scope,day,row))
        state["reference_stocks"] = snap["requested_reference_stocks"]
        state["fresh_reference_stocks"] = snap["reference_stocks"]
        current = _account(owner)
        if not _usable(current) or str(current.id)!=account:
            state.update(phase="BLOCKED",reason="ACCOUNT_CHANGED")
            return
        if state["stop"].is_set() or session_phase(_now(),exchange="NFO")!="continuous":
            state.update(phase="STOPPED",reason=None)
            return
        if ticker.apex_capture_status(owner,account).get("started"):
            state.update(phase="BLOCKED",reason="EXISTING_APEX_CAPTURE")
            return
        tokens = sorted(set(state["engine"].contracts)|state["engine"].stock_ids)
        await ticker.start_apex_capture(owner,account,tokens)
        captured = state["captured"] = True
        state.update(phase="RUNNING",reason=None)
        while not state["stop"].is_set():
            now = _now()
            if now.date()!=day or session_phase(now,exchange="NFO")!="continuous":
                state.update(phase="MARKET_CLOSED",reason=None)
                break
            health = ticker.apex_capture_status(owner,account)
            if not health.get("started"):
                state.update(phase="BLOCKED",reason="CAPTURE_ENDED_OR_ACCOUNT_CHANGED")
                break
            engine = state["engine"]
            if not health.get("connected") or engine.epoch!=health.get("epoch"):
                engine.reset()
            for frame in ticker.drain_apex_capture(owner,account):
                engine.consume(frame,now_ms=int(now.timestamp()*1000),
                               connected=bool(health.get("connected")),epoch=health["epoch"])
            await asyncio.sleep(.1)
        if state["phase"]=="RUNNING":
            state.update(phase="STOPPED",reason=None)
    except asyncio.CancelledError:
        state.update(phase="STOPPED",reason=None)
        raise
    except (sqlite3.Error, OSError):
        state.update(phase="UNAVAILABLE",reason="SIGNAL_STORAGE_OR_IO_UNAVAILABLE")
    except Exception:
        state.update(phase="UNAVAILABLE",reason="MARKET_DATA_OR_DISCOVERY_UNAVAILABLE")
    finally:
        if state.get("engine"):
            state["engine"].reset()
        if captured:
            try:
                await ticker.stop_apex_capture(owner,account)
            except Exception:
                state.update(phase="UNAVAILABLE",reason="CAPTURE_CLEANUP_REQUIRED")
        state["captured"] = False


def history(owner, session_date=None, limit=100, offset=0):
    day = session_date or _now().date()
    acct = _account(owner) if owner else None
    scope = scope_key(owner, str(acct.id)) if acct and not acct.is_paper else None
    if not scope:
        return {"account_scope":None,"session_date":day.isoformat(),"state":"ACCOUNT_REQUIRED","signals":[],"total":0}
    rows, total = apex_signal_history.read(scope,day,limit,offset)
    return {"account_scope":scope,"session_date":day.isoformat(),"state":"RECORDED","signals":rows,"total":total}


async def start(owner):
    now = _now()
    acct = _account(owner)
    if not _usable(acct) or session_phase(now,exchange="NFO")!="continuous":
        return status(owner)
    state = _states.get(owner)
    if state and not state["task"].done():
        return status(owner)
    account = str(acct.id)
    state = {"account":account,"date":now.date(),"phase":"STARTING","reason":None,
             "stop":asyncio.Event(),"captured":False}
    _states[owner] = state
    state["task"] = asyncio.create_task(_scan(owner,state))
    return status(owner)


async def stop(owner):
    state = _states.get(owner)
    acct = _account(owner)
    if state and acct and str(acct.id)==state["account"] and not state["task"].done():
        state["stop"].set()
        await asyncio.shield(state["task"])
    return status(owner)
