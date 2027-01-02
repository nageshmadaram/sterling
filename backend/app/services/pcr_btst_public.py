"""No-key reference data for NIFTY and SENSEX BTST screening. Never grants event clearance.

India API credits NSE Indices Limited. The independent event mirror can publish
one component without the other, so it is only evidence of known events.
"""
import asyncio
import contextvars
import csv
import io
import json
import logging
import os
import re
import time
from dataclasses import dataclass
from datetime import date,datetime,timedelta,timezone

import httpx

from app.services import research_workspace as store
from app.services.pcr_btst_exchange import SYMBOL
from app.engines.pcr.sampled_replay import ReplayError

MEMBERS="https://api.dharun.dev/v1/indices/nifty-50"
REPO="SandeepMandhan/ekdost-nse-data"
HEAD=f"https://api.github.com/repos/{REPO}/commits/main"
ROOT=f"https://raw.githubusercontent.com/{REPO}/"
ENV="STERLING_PCR_BTST_PUBLIC_CHECKS"
log=logging.getLogger(__name__)

# AMFI 6846 pp.38–39 plus BSE Index Services 20 Nov release (links in routing guide).
# Public event symbols. Verify independently against the BSE master at discovery.
SENSEX=frozenset("""
ADANIPORTS ASIANPAINT AXISBANK BAJFINANCE BEL BAJAJFINSV BHARTIARTL ETERNAL
HCLTECH HDFCBANK HINDUNILVR ICICIBANK INFY ITC INDIGO KOTAKBANK LT M&M MARUTI
NTPC POWERGRID RELIANCE SBIN SUNPHARMA TCS SHRIRAMFIN TATASTEEL TECHM TITAN ULTRACEMCO
""".split())
EFFECTIVE=date(2026,12,21)


def sensex_members(today):
    # Limit dated reference use to 30 days. Never roll the date forward on refresh.
    return SENSEX if EFFECTIVE<=today<EFFECTIVE+timedelta(days=30) else frozenset()



@dataclass(frozen=True)
class Snapshot:
    members: frozenset
    membership_date: date
    events: tuple
    updated: datetime | None
    financials: frozenset = frozenset()


def constituents(raw,now):
    payload=json.loads(raw)
    data=payload["data"]
    source=payload["meta"]["source"]
    retrieved=datetime.fromisoformat(source["retrieved"].replace("Z","+00:00"))
    if (retrieved.tzinfo is None or not timedelta(0)<=now-retrieved<=timedelta(days=7)
            or source["name"]!="NSE index constituents" or data["id"]!="nifty-50"
            or data["count"]!=50 or len(data["members"])!=50):
        raise ValueError("Membership identity or freshness")
    members=set()
    identifiers=set()
    for row in data["members"]:
        if (not SYMBOL.fullmatch(row["symbol"]) or row["series"]!="EQ"
                or not re.fullmatch("IN[A-Z0-9]{10}",row["isin"]) or not row["industry"].strip()):
            raise ValueError("Unexpected member")
        identifiers.add(row["isin"])
        members.add(row["symbol"])
    if len(members)!=50 or len(identifiers)!=50:
        raise ValueError("Ambiguous membership")
    return frozenset(members),retrieved.astimezone(store.IST).date()


def calendar(status,raw,members,now):
    info=json.loads(status)
    updated=datetime.strptime(info["updated"],"%Y-%m-%d %H:%M IST").replace(tzinfo=store.IST)
    if info["parts"]["events"]!="ok" or not timedelta(0)<=now-updated<=timedelta(days=4):
        raise ValueError("Event source unavailable")
    rows=csv.DictReader(io.StringIO(raw,newline=""),strict=True)
    if rows.fieldnames!=["date","symbol","kind","text"]:
        raise ValueError("Calendar columns changed")
    kinds=set()
    events=set()
    for row in rows:
        when=date.fromisoformat(row["date"])
        if None in row or not row["symbol"] or not row["text"] or row["kind"] not in ("board","ex"):
            raise ValueError("Malformed event")
        kinds.add(row["kind"])
        if row["symbol"] in members:
            events.add((when,row["symbol"],row["kind"]))
    if kinds!={"board","ex"}:
        raise ValueError("Partial calendar")
    return tuple(sorted(events)),updated


async def _get(client,url):
    async with client.stream("GET",url) as response:
        if response.status_code!=200:
            raise ValueError("Source unavailable")
        data=bytearray()
        async for chunk in response.aiter_bytes():
            if len(data)+len(chunk)>1_048_576:
                raise ValueError("Oversized response")
            data.extend(chunk)
        return data.decode("utf-8-sig")


async def fetch(client,now):
    raw=await _get(client,MEMBERS)
    members,asof=constituents(raw,now)
    financials=frozenset(row["symbol"] for row in json.loads(raw)["data"]["members"]
                         if row["industry"].strip()=="Financial Services")
    try:
        revision=json.loads(await _get(client,HEAD))["sha"]
        if not re.fullmatch("[0-9a-f]{40}",revision):
            raise ValueError("Invalid event version")
        base=ROOT+revision+"/"
        # Match status and event rows to the same immutable publication.
        status=await _get(client,base+"status.json")
        data=await _get(client,base+"events/events.csv")
        events,updated=calendar(status,data,members | SENSEX,now)
    except (httpx.HTTPError,ValueError,KeyError,TypeError,csv.Error,AttributeError,OverflowError):
        events,updated=(),None
    return Snapshot(members,asof,events,updated,financials)


_snapshot=None
_job=None
_next=0.


async def _refresh():
    global _snapshot,_next
    try:
        async with asyncio.timeout(15):
            async with httpx.AsyncClient(timeout=5,follow_redirects=False,trust_env=False,
                    headers={"User-Agent":"SterlingResearch/1.0 (+https://www.sterlinghq.me)"}) as client:
                _snapshot=await fetch(client,datetime.now(timezone.utc))
        log.info("BTST public check members=%d calendar=%s",len(_snapshot.members),bool(_snapshot.updated))
    except Exception as exc:
        _snapshot=None
        log.warning("BTST public check unavailable (%s)",type(exc).__name__)
    finally:
        _next=time.monotonic()+(900 if _snapshot and _snapshot.updated else 300)


def refresh():
    global _job
    if (os.getenv(ENV)=="1" and time.monotonic()>=_next and (_job is None or _job.done())):
        _job=asyncio.create_task(_refresh(),context=contextvars.Context())


def summary(now):
    snap=_snapshot
    if os.getenv(ENV)!="1" or not snap or time.monotonic()>=_next:
        return None
    today=now.astimezone(store.IST).date()
    def upcoming(names):
        return [{"date":t.isoformat(),"symbol":symbol,"kind":kind}
                for t,symbol,kind in snap.events if t>=today and symbol in names][:5]
    entries=upcoming(snap.members)
    names=sensex_members(today)

    return {"members":len(snap.members),"members_asof":snap.membership_date.isoformat(),
            "events_asof":snap.updated.isoformat() if snap.updated else None,
            "next_event":entries[0]["date"] if entries else None,
            "upcoming":entries,
            "sensex":{"effective":EFFECTIVE.isoformat(),"members":sorted(names),
                      "upcoming":upcoming(names)} if names else None,
            "clearance":False}


def precheck(master,now,venue="NFO"):
    """Compare reference members with the verified Kite cash mapping. No quotes leave Sterling."""
    from app.services.pcr_foreground_btst import next_session
    snap=_snapshot
    if not summary(now) or not snap:
        return None
    from app.services.pcr_btst_exchange import map_members
    today=now.astimezone(store.IST).date()
    names=sensex_members(today) if venue=="BFO" else snap.members
    if not names or venue not in ("NFO","BFO"):
        return None
    try:
        map_members(master,"BSE" if venue=="BFO" else "NSE",sorted(names))
    except (ReplayError,TypeError,ValueError):
        return "mapping"
    if snap.updated is None:
        return "event_gap"
    try:
        exit_day=date.fromisoformat(next_session(today.isoformat(),venue))
    except (LookupError,ValueError,ReplayError):
        return "calendar"
    if any(symbol in names and today<=d<=exit_day for d,symbol,_ in snap.events):
        return "known_event"
    return "unconfirmed"


def research_context(owner,account,name,exchange,plan,now):
    """Opt-in research only. No assertion of overnight clearance or verified membership."""
    from app.services.pcr_btst_exchange import INDICES,digest
    from app.services.pcr_mode_rotation import enrollment
    from app.engines.pcr.sampled_replay import day
    scope=os.getenv("STERLING_PCR_BTST_PARTIAL_SCOPE")
    if (not scope or scope!=digest([owner,account]) or "BTST" not in enrollment(owner,account)
            or (name,exchange) not in INDICES):
        raise ReplayError("BTST partial research unavailable")
    moment=datetime.fromtimestamp(now/1000,store.IST)
    snap=_snapshot
    if not snap or not summary(moment) or not plan.entry_start_ms<=now<plan.entry_cutoff_ms:
        raise ReplayError("Public BTST context unavailable")
    venue,count=INDICES[name,exchange]
    today=moment.date()
    names=snap.members if exchange=="NFO" else sensex_members(today)
    sector=sorted(names & snap.financials)
    if len(names)!=count or not names<=snap.members or not 2<=len(sector)<count:
        raise ReplayError("Incomplete public breadth basket")
    end=date.fromisoformat(day(plan.exit_cutoff_ms))
    if any(today<=d<=end and symbol in names for d,symbol,_ in snap.events):
        raise ReplayError("Known member event overlaps BTST window")
    return dict(owner=owner,account=account,underlying=name,exchange=exchange,
                exchange_symbols=sorted(names),sector_members=[venue+":"+x for x in sector],
                membership_evidence_id=digest([name,str(snap.membership_date),sorted(names),sector]),
                event_evidence_id=digest(["partial",str(snap.updated),str(snap.events)]),
                event_status="partial",event_coverage_through_ms=None)
