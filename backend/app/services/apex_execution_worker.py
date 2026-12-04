"""APEX owned-campaign supervisor. Never discovers or originates new entries.

Existing orders need reconciliation independently of scanner connectivity,
market hours, new-entry switches and browser sessions. Management writes
remain explicitly configured and use only the canonical coordinator.
"""
import asyncio
import logging
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from app.engines.apex.depth import Book, Level, estimate_depth
from app.engines.apex.scanner import _decimal, _levels
from app.services import apex_execution_store as store
from app.services import apex_execution_reconciliation as recovery
from app.services import apex_execution_coordinator as manager
from app.services.exchanges.kite import accounts
from app.services.kite_engine.market_hours import session_phase
from app.services.simulation.quotes import _parse_ts

log=logging.getLogger(__name__)
IST=ZoneInfo("Asia/Kolkata")


def _clock():
    return int(time.time()*1000)


def _phase():
    return session_phase(datetime.now(IST),exchange="NFO")


def configured_management():
    if os.environ.get("STERLING_APEX_MANAGEMENT")!="1":
        return None
    names=("QUOTE_AGE_MS","EXIT_WORKING_MS","MAX_EXIT_ATTEMPTS",
           "STOP_LIMIT_BUFFER_TICKS","MAX_PROTECTION_ATTEMPTS")
    values=[int(os.environ["STERLING_APEX_"+name]) for name in names]
    return manager.ManagementPolicy(*values)


def quote_from_payload(c,row,*,received_ms,now_ms,policy):
    """Strict full-depth quote; no LTP fallback, no last-trade clock substitution."""
    if not isinstance(row,dict) or c.remaining<=0:
        return None
    try:
        stamp=_parse_ts(row.get("timestamp"))
        if stamp is None:
            return None
        exchange_ms=int(stamp*1000)
        if not 0<=now_ms-exchange_ms<=5000:
            return None
        depth=row["depth"]
        bids=tuple(Level(_decimal(x.price),x.quantity) for x in _levels(depth["buy"]))
        asks=tuple(Level(_decimal(x.price),x.quantity) for x in _levels(depth["sell"]))
        book=Book(c.symbol,received_ms,bids,asks)
        estimate=estimate_depth(book,instrument_id=c.symbol,quantity=c.remaining,
            tick=c.tick,now_ms=now_ms,max_age_ms=policy.quote_age_ms)
        return manager.ManagementQuote(c.uid,c.account_id,c.exchange,c.symbol,c.product,
            received_ms,exchange_ms,c.remaining,estimate.worst_sell)
    except (KeyError,TypeError,ValueError,ArithmeticError,AttributeError,OverflowError):
        return None


async def _quote(c,client,policy):
    # REST request bound to the exact owned account and contract; no scanner
    # dependency or cached browser quote. Use request start as conservative age.
    key=c.exchange+":"+c.symbol
    start=_clock()
    data=await client.get_quote([key])
    return quote_from_payload(c,data.get(key) if isinstance(data,dict) else None,
                              received_ms=start,now_ms=_clock(),policy=policy)


async def reconcile_only(c,client):
    recovery.replay_projection_receipts(c)
    if c.state in store.TERMINAL|{"PREPARED"}:
        return c
    c=await recovery.reconcile_entry(c,client)
    c=await recovery.reconcile_protection(c,client)
    return await recovery.reconcile_exit(c,client)


async def supervise_once():
    """Process a bounded set of actual durable campaigns, never scanner signals."""
    try:
        policy=configured_management()
    except (KeyError,TypeError,ValueError):
        log.error("APEX management policy invalid; reconciliation only")
        policy=None
    rows=await asyncio.to_thread(store.all_campaigns)
    for c in rows:
        try:
            recovery.replay_projection_receipts(c)
            if c.state in store.TERMINAL:
                continue
            if c.state=="PREPARED":
                now=_clock()
                if now>=c.entry_deadline_ms:
                    from app.engines.apex.execution_lifecycle import expire_unsent
                    store.change(c.uid,c.account_id,c.signal_id,c.revision,
                                 lambda row:expire_unsent(row,now_ms=now))
                continue
            account=accounts.get(c.uid,c.account_id)
            active=accounts.get_active(c.uid)
            if (account is None or active is None or active.id!=account.id
                    or account.is_paper or accounts.is_sim_account(account)
                    or not account.connected or not account.token_is_live):
                continue  # unavailable account is not flat; existing claims stay fenced
            client=await accounts.acquire_client(account)
            if policy is None:
                await reconcile_only(c,client)
            else:
                async def provider(row):
                    return await _quote(row,client,policy)
                await manager.cycle(c,client,quote_provider=provider,clock=_clock,
                                    market_phase_provider=_phase,policy=policy)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Do not expose broker credentials or raw error payloads to logs.
            log.error("APEX owned campaign management deferred; claims preserved")


async def supervise(interval=2):
    if not isinstance(interval,(int,float)) or not 1<=interval<=60:
        raise ValueError("bounded APEX supervision interval required")
    while True:
        try:
            await supervise_once()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.error("APEX campaign registry unavailable; supervision deferred")
        await asyncio.sleep(interval)
