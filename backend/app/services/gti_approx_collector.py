"""Opt-in read-only GTI evidence capture inside the backend lifecycle.

One explicitly provisioned account. No broker order calls. Retry while the
capture window is open, never backdate a missed capture. A 15:23–15:29
snapshot covers the default 15:15 time exit on both supported timeframes.
"""
import asyncio
from datetime import datetime,time
import os
import re
from types import SimpleNamespace
from fastapi import Response
from app.core.logging import get_logger
from app.engines.gti_approx import IST
from app.services import gti_approx_research as research, gti_approx_archive as archive, gti_approx_roll as roll
from app.services.exchanges.kite import accounts

log=get_logger(__name__)

def phase(now):
    if time(8,55)<=now.time()<time(9,15):
        return "catalog"
    if time(15,23)<=now.time()<time(15,29):
        return "archive"
    if time(15,31)<=now.time()<time(15,45):
        return "roll_close"
    return None

def eligible(key):
    candidates=[a for a in accounts.live_accounts()
        if research.scope(a.user_id,str(a.id))==key and a.is_active
        and not a.is_paper and a.connected and a.token_is_live is True]
    if len(candidates)!=1:
        raise ValueError("GTI scoped account not eligible")
    a=candidates[0]
    active=accounts.get_active(a.user_id)
    if active is None or active.id!=a.id:
        raise ValueError("GTI active account ambiguous")
    return a

async def capture_once(key,now):
    from app.api.v1.endpoints import gti_approx as api
    mode=phase(now)
    if mode is None or not api.regular(now.date()):
        return
    a=eligible(key)
    user=SimpleNamespace(user_id=a.user_id)
    aid=str(a.id)
    if mode=="catalog":
        if await asyncio.to_thread(research.load,key,now.date()) is None:
            await api.capture_catalog(Response(),aid,user)
            log.info("GTI premarket catalog captured")
        if await asyncio.to_thread(roll.get,key,now.date(),"binding") is None:
            client=await accounts.acquire_client(a)
            rows=await client.get_pcr_instrument_master("NFO")
            if not accounts.client_is_current(client,user_id=a.user_id):
                raise ValueError("GTI broker identity changed")
            await asyncio.to_thread(roll.bind,key,rows,datetime.now(IST))
        return
    if mode=="roll_close":
        pending=[i for i in (3,5) if await asyncio.to_thread(roll.get,key,now.date(),str(i)) is None]
        if not pending:
            return
        await asyncio.to_thread(archive.require_space)
        client=await accounts.acquire_client(a)
        rows=await client.get_pcr_instrument_master("NFO")
        for i in pending:
            doc=await roll.capture_day(key,client,rows,now.date(),i)
            if eligible(key).id!=a.id or not accounts.client_is_current(client,user_id=a.user_id):
                raise ValueError("GTI broker identity changed")
            await asyncio.to_thread(roll.put,key,now.date(),str(i),doc)
        return
    snapshot=await asyncio.to_thread(research.load,key,now.date())
    if snapshot is None:
        raise ValueError("GTI premarket catalog missing")
    pending=[]
    for interval in (3,5):
        if await asyncio.to_thread(archive.load,key,now.date(),interval) is None:
            pending.append(interval)
    if not pending:
        return
    await asyncio.to_thread(archive.require_space)
    client=await accounts.acquire_client(a)
    rows=await client.get_pcr_instrument_master("NFO")
    current=research.catalog(rows,now.date())
    for interval in pending:
        stamp=datetime.now(IST)
        if stamp.date()!=now.date() or phase(stamp)!="archive":
            return
        base=await api.signals(Response(),now.date(),interval,aid,user)
        doc=await archive.collect(client,base,snapshot,current,interval)
        if eligible(key).id!=a.id or not accounts.client_is_current(client,user_id=a.user_id):
            raise ValueError("GTI broker identity changed")
        if datetime.now(IST).time()>=time(15,30):
            raise ValueError("GTI pre-expiry capture window elapsed")
        await asyncio.to_thread(archive.save,key,doc)
        log.info("GTI session evidence archived (%sm)",interval)

async def supervise():
    key=os.environ.get("STERLING_GTI_RESEARCH_SCOPE","").strip()
    if not key:
        return
    if not re.fullmatch(r"[0-9a-f]{64}",key):
        log.error("GTI research scope invalid; collector disabled")
        return
    while True:
        try:
            await asyncio.wait_for(capture_once(key,datetime.now(IST)),timeout=90)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # No credentials, broker payloads or account identifiers in logs.
            log.warning("GTI evidence capture unavailable (%s)",type(exc).__name__)
        await asyncio.sleep(60)
