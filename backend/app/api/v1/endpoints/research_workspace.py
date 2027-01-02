"""Extended research persistence and read-only provider acquisition."""
from datetime import date, datetime
from typing import Literal
import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from app.core.auth import UserContext, get_current_user
from app.services.exchanges.kite import accounts
from app.services import research_workspace as store
from app.engines.pcr import recorder
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/research-workspace", tags=["kite-research"])


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    account_id: str = Field(min_length=1, max_length=128)
    underlying: str = Field(min_length=1, max_length=50, pattern=r"^[A-Z0-9 .&_/-]+$")
    exchange: Literal["NFO", "BFO"]


class Capture(Scope):
    kind: Literal["chain", "curve"]
    recording: bool = False


class History(Scope):
    contract: str = Field(min_length=1, max_length=100, pattern=r"^[A-Z0-9&._-]+$")
    interval: Literal["day", "5minute", "15minute", "60minute"]
    from_date: str = Field(min_length=10,max_length=10)
    to_date: str = Field(min_length=10,max_length=10)


class OptionHistory(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    account_id: str = Field(min_length=1,max_length=128)
    snapshot_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    expiry: str
    strike: float = Field(gt=0,allow_inf_nan=False)
    side: Literal["call", "put"]
    interval: Literal["day", "5minute", "15minute", "60minute"]
    from_date: str = Field(min_length=10,max_length=10)
    to_date: str = Field(min_length=10,max_length=10)


def owned(user, account):
    if getattr(user, "view", "") == "simulation" or not accounts.get(user.user_id, account):
        raise HTTPException(403, "This research account is unavailable to the current user")


def safe(fn):
    try:
        return fn()
    except recorder.RecorderBusy as error:
        raise HTTPException(429,str(error)) from None
    except store.ResearchUnavailable as error:
        raise HTTPException(503,str(error)) from None
    except store.ResearchError as error:
        raise HTTPException(422, str(error)) from None


@router.get("")
def workspace(account_id: str = Query(min_length=1, max_length=128), underlying: str = Query(min_length=1, max_length=50), cursor: str = Query(default="",max_length=81), user: UserContext = Depends(get_current_user)):
    owned(user, account_id)
    safe(lambda: store.symbol(underlying))
    return safe(lambda: store.read(user.user_id, account_id, underlying, cursor))


@router.get("/pcr/recorder-status")
def recorder_status(account_id: str = Query(min_length=1,max_length=128), user: UserContext = Depends(get_current_user)):
    owned(user,account_id)
    return safe(lambda:store.recording_status(user.user_id,account_id))


@router.get("/pcr/archive-inventory")
def pcr_archive_inventory(account_id:str=Query(min_length=1,max_length=128),user:UserContext=Depends(get_current_user)):
    from app.services import pcr_archive_export as export
    owned(user,account_id)
    return safe(lambda:export.inventory(user.user_id,account_id))


@router.get("/pcr/archive-export")
def pcr_archive_export(account_id:str=Query(min_length=1,max_length=128),
                       kind:Literal["snapshots","receipts","streams","recordings","studies","opportunities"]=Query(),
                       cursor:str=Query(default="",max_length=1024),limit:int=Query(default=8,ge=1,le=16),
                       user:UserContext=Depends(get_current_user)):
    from app.services import pcr_archive_export as export
    from fastapi.responses import JSONResponse
    owned(user,account_id)
    result=safe(lambda:export.page(user.user_id,account_id,kind,cursor=cursor,limit=limit))
    return JSONResponse(result,headers={"Cache-Control":"no-store","Content-Disposition":f'attachment; filename="pcr-{kind}-{result["page_sha256"][:12]}.json"'})


@router.post("/capture")
async def capture(body: Capture, user: UserContext = Depends(get_current_user)):
    owned(user,body.account_id)
    if not body.recording:
        return await _capture(body,user)
    if body.kind != "chain":
        raise HTTPException(422,"PCR recording only supports chain observations")
    lease = await run_in_threadpool(lambda:safe(lambda:store.begin_record(user.user_id,body.account_id)))
    try:
        async with asyncio.timeout(90):
            return await _capture(body,user,lease=lease)
    except TimeoutError:
        raise HTTPException(503,"Research acquisition timed out; no automatic retry") from None
    finally:
        try:
            await run_in_threadpool(lambda:store.cancel_record(user.user_id,body.account_id,lease))
        except store.ResearchUnavailable:
            # A failed release cannot authorize another writer. The persisted
            # lease expires and a late writer is fenced by its token.
            pass


async def _capture(body, user, *, lease=None):
    snapshot,receipt=await _read_capture(body,user)
    owned(user,body.account_id)
    return {"account_id": body.account_id, "snapshot": await run_in_threadpool(lambda: safe(lambda: store.archive(user.user_id, body.account_id, snapshot, receipt=receipt, lease=lease)))}


async def _read_capture(body,user,*,window=None):
    """Authenticated acquisition without durable quote retention."""
    from app.api.v1.endpoints.kite import _run, _option_chain_payload, _resolve_chain_instrument
    receipt = None
    if body.kind == "chain":
        requested = int(time.time()*1000)
        raw = await _option_chain_payload(body.underlying, user, research=True, account_id=body.account_id,
                                          **({"window":window} if window else {}))
        available = int(time.time()*1000)
        if raw.get("option_exchange") != body.exchange:
            raise HTTPException(422, "Selected exchange does not match the broker chain")
        keys = sorted({body.exchange + ":" + leg["symbol"] for rows in raw.get("chain", {}).values() for row in rows for side in ("call", "put") if isinstance((leg := row.get(side)), dict) and isinstance(leg.get("symbol"), str)})
        if keys:
            async def metadata(client):
                return await client.get_research_contract_metadata(keys)
            raw["contract_metadata"] = await _run(user, metadata, expected_account_id=body.account_id)
        ready = int(time.time()*1000)
        snapshot = safe(lambda: store.chain_snapshot({**raw, "account_id": body.account_id}, body.underlying, body.account_id, ready))
        receipt = recorder.Receipt(requested,available,int(time.time()*1000))
    else:
        async def read_curve(client):
            master = await client.get_research_futures_universe(body.exchange)
            contracts = safe(lambda: store.curve_contracts(master, body.underlying, body.exchange, int(time.time() * 1000)))
            inst = _resolve_chain_instrument(body.underlying)
            spot_key = inst.zerodha_index_symbol
            expected_spot_venue = "BSE:" if body.exchange == "BFO" else "NSE:"
            if not spot_key.startswith(expected_spot_venue):
                spot_key = ""  # Do not join an unverified venue/spot mapping.
            keys = [body.exchange + ":" + row["contract"] for row in contracts] + ([spot_key] if spot_key else [])
            quotes = await client.get_quote(keys)
            return safe(lambda: store.curve_snapshot(contracts, quotes, spot_key, body.underlying, body.exchange, int(time.time() * 1000)))
        snapshot = await _run(user, read_curve, expected_account_id=body.account_id)
    return snapshot,receipt


@router.post("/historical")
async def historical(body: History, user: UserContext = Depends(get_current_user)):
    from app.api.v1.endpoints.kite import _run
    owned(user, body.account_id)
    try:
        start, end = date.fromisoformat(body.from_date), date.fromisoformat(body.to_date)
        if not 0 <= (end - start).days <= 30 or end > datetime.now(store.IST).date():
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "Choose an ordered range of at most31 calendar days ending no later than today") from None

    async def read_history(client):
        # Token is resolved afresh from the authenticated master, never trusted from the browser.
        master = await client.get_research_futures_universe(body.exchange)
        contracts = safe(lambda: store.curve_contracts(master, body.underlying, body.exchange, int(time.time() * 1000)))
        selected = next((row for row in contracts if row["contract"] == body.contract), None)
        if selected is None:
            raise HTTPException(422, "Select a currently listed futures contract for this underlying")
        matches = await client.search_instruments(body.contract, body.exchange, 50)
        matches = [row for row in matches if row.get("tradingsymbol") == body.contract and row.get("exchange") == body.exchange and row.get("segment") == body.exchange + "-FUT" and row.get("instrument_type") == "FUT" and str(row.get("expiry", ""))[:10] == selected["expiry"]]
        if len(matches) != 1 or not str(matches[0].get("instrument_token", "")).isdigit() or int(matches[0]["instrument_token"]) <= 0:
            raise HTTPException(422, "Historical instrument token could not be uniquely verified")
        raw = await client.get_historical(int(matches[0]["instrument_token"]), body.interval, start.isoformat() + " 00:00:00", end.isoformat() + " 23:59:59", continuous=False, oi=True)
        return safe(lambda: store.historical_snapshot(raw, body.contract, body.underlying, body.exchange, body.interval, start, end, int(time.time() * 1000)))
    snapshot = await _run(user, read_history, expected_account_id=body.account_id)
    return {"account_id": body.account_id, "snapshot": await run_in_threadpool(lambda: safe(lambda: store.archive(user.user_id, body.account_id, snapshot)))}



@router.post("/option-history")
async def option_history(body: OptionHistory, user: UserContext = Depends(get_current_user)):
    from app.api.v1.endpoints.kite import _run
    owned(user, body.account_id)
    observation = safe(lambda: store.find(user.user_id, body.account_id, body.snapshot_id))
    if observation["kind"] != "chain":
        raise HTTPException(422, "Select a captured option-chain observation")
    expiry = next((r for r in observation["expiries"] if r["expiry"] == body.expiry), None)
    row = next((r for r in expiry["rows"] if r["strike"] == body.strike), None) if expiry else None
    if not row or not row.get(body.side + "_token") or not row.get(body.side + "_symbol"):
        raise HTTPException(422, "No authenticated contract metadata was recorded for this option")
    try:
        start, end = date.fromisoformat(body.from_date), date.fromisoformat(body.to_date)
        if not 0 <= (end-start).days <= 30 or end > datetime.now(store.IST).date() or end > date.fromisoformat(body.expiry):
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "Choose at most31 calendar days ending no later than today or contract expiry") from None
    async def read_option(client):
        from app.engines.pcr.archive_evidence import archived_contract_matches
        # Archived tokens are not permanent identities. Refuse expired contracts
        # and revalidate the exact listed instrument before a historical read.
        if date.fromisoformat(body.expiry) < datetime.fromtimestamp(time.time(), store.IST).date():
            raise HTTPException(422, "Expired Kite contract history cannot be verified; use existing saved candles")
        name, token = row[body.side + "_symbol"], row[body.side + "_token"]
        key = observation["exchange"] + ":" + name
        try:
            current = await client.get_research_contract_metadata([key])
        except ValueError:
            raise HTTPException(422, "Current option master identity is ambiguous") from None
        if not isinstance(current, dict) or not archived_contract_matches(
            current.get(key), symbol=name, exchange=observation["exchange"],
            expiry=body.expiry, strike=body.strike, side=body.side, token=token):
            raise HTTPException(422, "Archived option token no longer matches the current broker master")
        raw = await client.get_historical(token, body.interval, start.isoformat()+" 00:00:00",end.isoformat()+" 23:59:59",continuous=False,oi=True)
        result = safe(lambda: store.historical_snapshot(raw,row[body.side+"_symbol"],observation["underlying"],observation["exchange"],body.interval,start,end,int(time.time()*1000)))
        result.update(option_type=body.side,expiry=body.expiry,strike=body.strike,metadata_source_snapshot=body.snapshot_id)
        return result
    snapshot = await _run(user,read_option,expected_account_id=body.account_id)
    return {"account_id":body.account_id,"snapshot":await run_in_threadpool(lambda:safe(lambda:store.archive(user.user_id,body.account_id,snapshot)))}


class ParticipantDate(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    account_id: str = Field(min_length=1,max_length=128)
    report_date: str


@router.post("/participants")
async def participants(body: ParticipantDate,user: UserContext = Depends(get_current_user)):
    import httpx
    from app.services.research_participants import parse_report
    owned(user,body.account_id)
    try:
        requested=date.fromisoformat(body.report_date)
        if not date(2013,1,1)<=requested<=datetime.now(store.IST).date():raise ValueError()
    except ValueError:
        raise HTTPException(422,'Choose an existing report date from2013 through today') from None
    # Fixed public origin/path, no caller-supplied URL, cookies, auth or redirects.
    url='https://nsearchives.nseindia.com/content/nsccl/fao_participant_oi_'+requested.strftime('%d%m%Y')+'.csv'
    try:
        async with httpx.AsyncClient(timeout=12,follow_redirects=False,trust_env=False) as client:
            async with client.stream('GET',url,headers={'Accept':'text/csv','User-Agent':'Sterling-Research/1'}) as response:
                if response.status_code!=200:raise HTTPException(503,'NSE participant report is unavailable for this date; no substitute data was saved')
                raw=bytearray()
                async for chunk in response.aiter_bytes():
                    raw.extend(chunk)
                    if len(raw)>1000000:raise HTTPException(503,'Participant response exceeds the supported size')
        text=raw.decode('utf-8-sig')
    except (httpx.HTTPError,UnicodeError):
        raise HTTPException(503,'NSE participant source could not be read; no substitute data was saved') from None
    snapshot=safe(lambda:parse_report(text,requested));snapshot['source_url']=url
    return {'account_id':body.account_id,'snapshot':await run_in_threadpool(lambda:safe(lambda:store.archive(user.user_id,body.account_id,snapshot)))}


@router.get("/screen")
def research_screen(account_id: str = Query(min_length=1,max_length=128),user: UserContext = Depends(get_current_user)):
    owned(user,account_id)
    return safe(lambda:store.screen(user.user_id,account_id))


class ScreenTarget(BaseModel):
    model_config = ConfigDict(extra='forbid',strict=True)
    underlying: str = Field(min_length=1,max_length=50,pattern=r'^[A-Z0-9 .&_/-]+$')
    exchange: Literal['NFO','BFO']


class ScreenCapture(BaseModel):
    model_config = ConfigDict(extra='forbid',strict=True)
    account_id: str = Field(min_length=1,max_length=128)
    targets: list[ScreenTarget] = Field(min_length=1,max_length=3)


@router.post('/screen/capture')
async def capture_screen(body: ScreenCapture,user: UserContext = Depends(get_current_user)):
    from app.api.v1.endpoints.kite import _run
    owned(user,body.account_id)
    if len({(r.underlying,r.exchange) for r in body.targets})!=len(body.targets):
        raise HTTPException(422,'Select distinct underlying/venue combinations')
    results=[]
    for target in body.targets:
        try:
            async def verify(client):
                master=await client.get_research_futures_universe(target.exchange)
                return safe(lambda:store.curve_contracts(master,target.underlying,target.exchange,int(time.time()*1000)))
            await _run(user,verify,expected_account_id=body.account_id)
            result=await capture(Capture(account_id=body.account_id,underlying=target.underlying,exchange=target.exchange,kind='chain'),user)
            results.append({'underlying':target.underlying,'exchange':target.exchange,'snapshot_id':result['snapshot']['id'],'status':'saved'})
        except HTTPException as error:
            results.append({'underlying':target.underlying,'exchange':target.exchange,'status':'unavailable','reason':str(error.detail)})
    return {'account_id':body.account_id,'results':results,'coverage':'requested_batch_only_not_market_wide'}


@router.get('/observation/{identity}')
def observation(identity: str,account_id: str = Query(min_length=1,max_length=128),user: UserContext = Depends(get_current_user)):
    owned(user,account_id)
    record=safe(lambda:store.find(user.user_id,account_id,identity))
    return {'account_id':account_id,'snapshot':{'id':identity,**record},'capture_receipt':safe(lambda:store.capture_receipt(user.user_id,account_id,identity))}


class PcrPricingScenario(BaseModel):
    """Explicit assumptions on an owned archived quote observation."""
    model_config = ConfigDict(extra="forbid", strict=True)
    account_id: str = Field(min_length=1, max_length=128)
    snapshot_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    expiry: str = Field(min_length=10, max_length=10)
    expiry_ms: int = Field(gt=0, le=4_102_444_800_000)
    discount: float = Field(gt=0, le=2, allow_inf_nan=False)
    strikes: list[float] = Field(min_length=2, max_length=12)


@router.post("/pcr/pricing-scenario")
def pcr_pricing_scenario(body: PcrPricingScenario, user: UserContext = Depends(get_current_user)):
    from app.engines.pcr.research_parity import parity_scenario
    import math
    owned(user, body.account_id)
    observation = safe(lambda: store.find(user.user_id, body.account_id, body.snapshot_id))
    if observation.get("kind") != "chain" or observation.get("provider") != "kite" or observation.get("quote_evidence_version") != 1:
        raise HTTPException(422, "A versioned Kite quote evidence capture is required")
    if datetime.fromtimestamp(body.expiry_ms/1000, store.IST).date().isoformat() != body.expiry:
        raise HTTPException(422, "Assumed expiry instant does not match the selected contract date")
    expiry = next((e for e in observation.get("expiries", []) if e["expiry"] == body.expiry), None)
    if expiry is None or len(set(body.strikes)) != len(body.strikes) or any(not math.isfinite(k) or k <= 0 for k in body.strikes):
        raise HTTPException(422, "Select distinct recorded strikes for the requested expiry")
    rows = [row for row in expiry["rows"] if row["strike"] in body.strikes]
    if len(rows) != len(body.strikes):
        raise HTTPException(422, "Requested strikes are absent from the archived observation")
    result = parity_scenario(rows, discount=body.discount, expiry_ms=body.expiry_ms)
    if result is None:
        raise HTTPException(422, "No consistent synchronized forward interval for these quotes and assumptions")
    return {"account_id": body.account_id, "snapshot_id": body.snapshot_id,
            "underlying": observation["underlying"], "exchange": observation["exchange"],
            "expiry": body.expiry, "result": result,
            "limitations": ["Explicit assumed discount and expiry instant, not exchange-verified inputs",
                            "Conditional model IV in decimal units; forward Greeks, not spot Greeks",
                            "Archived quote observation, not live executable prices or a signal"]}


class PcrSampledReplay(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    account_id: str = Field(min_length=1, max_length=128)
    snapshot_ids: list[str] = Field(min_length=3, max_length=120)
    expiry: str = Field(min_length=10, max_length=10)
    strike: float = Field(gt=0, allow_inf_nan=False)
    side: Literal["call","put","dual"]
    lots: int = Field(ge=1, le=20)
    cost_rupees: float = Field(ge=0, le=1e12, allow_inf_nan=False)
    target_rupees: float = Field(gt=0, le=1e12, allow_inf_nan=False)
    stop_rupees: float = Field(gt=0, le=1e12, allow_inf_nan=False)
    max_gap_ms: int = Field(gt=0, le=180000)
    min_delay_ms: int = Field(gt=0, le=180000)
    max_entry_delay_ms: int = Field(gt=0, le=180000)


@router.post("/pcr/sampled-replay")
def pcr_sampled_replay(body: PcrSampledReplay, user: UserContext = Depends(get_current_user)):
    import re
    from app.engines.pcr.sampled_replay import replay, ReplayError
    from app.services.kite_engine.market_hours import is_market_open, POLICY_VERSION
    owned(user, body.account_id)
    if len(set(body.snapshot_ids)) != len(body.snapshot_ids) or any(
        not re.fullmatch(r"[a-f0-9]{64}", identity) for identity in body.snapshot_ids
    ):
        raise HTTPException(422, "Distinct owned snapshot identities required")
    # Use one bounded archive read transaction; never accept client market prices.
    observations = safe(lambda: store.find_many(user.user_id, body.account_id, body.snapshot_ids))
    try:
        def session_allowed(stamp, exchange):
            # Deliberately use a conservative 15:30 IST research bound even
            # if the general session policy allows later trading. This is
            # not a statement of contract-specific exchange expiry rules.
            moment = datetime.fromtimestamp(stamp/1000, store.IST)
            return moment.hour*60+moment.minute < 930 and is_market_open(
                moment, exchange=exchange, include_special=False)
        result = replay(observations, session_allowed=session_allowed,
                        **body.model_dump(exclude={"account_id","snapshot_ids"}))
    except ReplayError as error:
        raise HTTPException(422, str(error)) from None
    return {"account_id":body.account_id,"snapshot_ids":body.snapshot_ids,
            "underlying":observations[0]["underlying"],"exchange":observations[0]["exchange"],
            "expiry":body.expiry,"strike":body.strike,"result":result,"calendar_policy":POLICY_VERSION,
            "limitations":["Selected sample sequence only; no interpolation or intrainterval barrier ordering",
                           "Hypothetical displayed-depth fills, not actual execution; no atomic paired fill assumption",
                           "Explicit assumed round-trip additional charges/slippage, excluding already modeled spread",
                           "Source timestamps do not establish local capture availability or uninterrupted feed",
                           "Regular-session calendar guard and conservative 15:30 IST research cutoff; not contract expiry verification",
                           "Single-session research only; not a validated signal or performance estimate"]}


@router.get("/pcr/replay-index")
def pcr_replay_index(account_id: str = Query(min_length=1,max_length=128),
                     underlying: str = Query(min_length=1,max_length=50),
                     exchange: Literal["NFO","BFO"] = Query(...),
                     user: UserContext = Depends(get_current_user)):
    owned(user,account_id)
    return safe(lambda:store.replay_index(user.user_id,account_id,underlying,exchange))


class PcrBaseline(Scope):
    snapshot_ids: list[str] = Field(min_length=3,max_length=3)
    expiry: str = Field(min_length=10,max_length=10)


@router.post("/pcr/six-principles")
def pcr_six_principles(body: PcrBaseline,user: UserContext = Depends(get_current_user)):
    import re
    from app.engines.pcr.six_principles import evaluate
    from app.engines.pcr.sampled_replay import ReplayError
    from app.services.kite_engine.market_hours import is_market_open, POLICY_VERSION
    owned(user,body.account_id)
    if len(set(body.snapshot_ids))!=3 or any(not re.fullmatch(r"[a-f0-9]{64}",x) for x in body.snapshot_ids):
        raise HTTPException(422,"Three distinct owned observation identities required")
    try:
        if date.fromisoformat(body.expiry).isoformat()!=body.expiry:
            raise ValueError()
    except ValueError:
        raise HTTPException(422,"Exact ISO expiry required") from None
    frames=safe(lambda:store.find_many(user.user_id,body.account_id,body.snapshot_ids))
    if any(f.get("underlying")!=body.underlying or f.get("exchange")!=body.exchange for f in frames):
        raise HTTPException(422,"Observation scope does not match requested underlying and venue")
    def session_allowed(stamp,exchange):
        moment=datetime.fromtimestamp(stamp/1000,store.IST)
        return moment.hour*60+moment.minute<930 and is_market_open(moment,exchange=exchange,include_special=False)
    try:
        result=evaluate(frames,expiry=body.expiry,session_allowed=session_allowed)
    except ReplayError as error:
        raise HTTPException(422,str(error)) from None
    return {"account_id":body.account_id,"snapshot_ids":body.snapshot_ids,
            "underlying":body.underlying,"exchange":body.exchange,"expiry":body.expiry,
            "calendar_policy":POLICY_VERSION,"result":result}


class PcrContinuationTrial(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    account_id: str = Field(min_length=1,max_length=128)
    snapshot_ids: list[str] = Field(min_length=5,max_length=120)
    expiry: str = Field(min_length=10,max_length=10)
    min_spot_bps: float = Field(gt=0,le=1000,allow_inf_nan=False)
    min_imbalance: float = Field(ge=0,le=1,allow_inf_nan=False)
    lots: int = Field(ge=1,le=20)
    cost_rupees: float = Field(ge=0,le=1e12,allow_inf_nan=False)
    target_rupees: float = Field(gt=0,le=1e12,allow_inf_nan=False)
    stop_rupees: float = Field(gt=0,le=1e12,allow_inf_nan=False)
    max_gap_ms: int = Field(gt=0,le=180000)
    min_delay_ms: int = Field(gt=0,le=180000)
    max_entry_delay_ms: int = Field(gt=0,le=180000)


@router.post("/pcr/continuation-trial")
def pcr_continuation_trial(body: PcrContinuationTrial,user: UserContext = Depends(get_current_user)):
    import re
    from app.engines.pcr.continuation import experiment
    from app.engines.pcr.sampled_replay import ReplayError
    from app.services.kite_engine.market_hours import is_market_open, POLICY_VERSION
    owned(user,body.account_id)
    if (len(set(body.snapshot_ids))!=len(body.snapshot_ids) or
        any(not re.fullmatch(r"[a-f0-9]{64}",x) for x in body.snapshot_ids) or
        not body.min_delay_ms<=body.max_entry_delay_ms<=body.max_gap_ms):
        raise HTTPException(422,"Invalid ordered observation sequence or entry-delay bounds")
    try:
        if date.fromisoformat(body.expiry).isoformat()!=body.expiry:
            raise ValueError()
    except ValueError:
        raise HTTPException(422,"Exact ISO expiry required") from None
    observations=safe(lambda:store.find_many(user.user_id,body.account_id,body.snapshot_ids))
    def session_allowed(stamp,exchange):
        moment=datetime.fromtimestamp(stamp/1000,store.IST)
        return moment.hour*60+moment.minute<930 and is_market_open(moment,exchange=exchange,include_special=False)
    try:
        result=experiment(observations,session_allowed=session_allowed,
                          **body.model_dump(exclude={"account_id","snapshot_ids"}))
    except ReplayError as error:
        raise HTTPException(422,str(error)) from None
    return {"account_id":body.account_id,"snapshot_ids":body.snapshot_ids,
            "underlying":observations[0]["underlying"],"exchange":observations[0]["exchange"],
            "expiry":body.expiry,"calendar_policy":POLICY_VERSION,"result":result,
            "limitations":["Three selected source-timed observations; no receipt-time proof",
                "Price-only vs partial PCR continuation hypothesis; not full six-principle baseline",
                "Fixed ATM at decision, same hypothetical depth execution and explicit additional costs",
                "Manual sample selection can bias results; no validated strategy or probability",
                "Regular single-session research only; IV, max pain, BTST and expiry-specific hypotheses remain separate"]}


class PcrContinuationBatch(Scope):
    from_date: str = Field(min_length=10,max_length=10)
    to_date: str = Field(min_length=10,max_length=10)
    expiry: str = Field(min_length=10,max_length=10)
    window_size: int = Field(ge=5,le=20)
    min_spot_bps: float = Field(gt=0,le=1000,allow_inf_nan=False)
    min_imbalance: float = Field(ge=0,le=1,allow_inf_nan=False)
    lots: int = Field(ge=1,le=20)
    cost_rupees: float = Field(ge=0,le=1e12,allow_inf_nan=False)
    target_rupees: float = Field(gt=0,le=1e12,allow_inf_nan=False)
    stop_rupees: float = Field(gt=0,le=1e12,allow_inf_nan=False)
    max_gap_ms: int = Field(gt=0,le=180000)
    min_delay_ms: int = Field(gt=0,le=180000)
    max_entry_delay_ms: int = Field(gt=0,le=180000)


@router.post("/pcr/continuation-batch")
def pcr_continuation_batch(body: PcrContinuationBatch,user: UserContext = Depends(get_current_user)):
    from app.engines.pcr.continuation_batch import evaluate
    from app.engines.pcr.sampled_replay import ReplayError
    from app.services.kite_engine.market_hours import is_market_open, POLICY_VERSION
    owned(user,body.account_id)
    try:
        start,end,expiry=(date.fromisoformat(x) for x in (body.from_date,body.to_date,body.expiry))
        if not 0<=(end-start).days<=30 or end>expiry or end>datetime.now(store.IST).date():
            raise ValueError()
        if not body.min_delay_ms<=body.max_entry_delay_ms<=body.max_gap_ms:
            raise ValueError()
    except ValueError:
        raise HTTPException(422,"Invalid date range, expiry or entry delay bounds") from None
    observations=safe(lambda:store.pcr_batch_range(user.user_id,body.account_id,body.underlying,body.exchange,start,end))
    def session_allowed(stamp,exchange):
        moment=datetime.fromtimestamp(stamp/1000,store.IST)
        return moment.hour*60+moment.minute<930 and is_market_open(moment,exchange=exchange,include_special=False)
    rules=body.model_dump(exclude={"account_id","underlying","exchange","from_date","to_date"})
    try:
        result=evaluate(observations,session_allowed=session_allowed,**rules)
    except ReplayError as error:
        raise HTTPException(422,str(error)) from None
    return {"account_id":body.account_id,"underlying":body.underlying,"exchange":body.exchange,
            "from_date":body.from_date,"to_date":body.to_date,"rules":rules,
            "snapshot_ids":[x["id"] for x in observations],"calendar_policy":POLICY_VERSION,"result":result,
            "limitations":["All saved captures in selected scope and dates, not all market observations",
                "Fixed non-overlapping capture-count windows; trailing partial windows reported, not evaluated",
                "Observed complete-case outcomes only; incomplete candidates and rejected contexts remain unknown",
                "Fixed expiry, fixed ATM, explicit costs, regular-session research; not a portfolio backtest",
                "Window duration varies with capture cadence; no statistical independence, significance or signal qualification asserted"]}


class PcrStrikeComparison(Scope):
    chain_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    curve_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    expiry: str = Field(min_length=10,max_length=10)
    mode: Literal["call","put","dual"]
    lots: int = Field(ge=1,le=20)
    cost_rupees: float = Field(ge=0,le=1e9,allow_inf_nan=False)
    target_rupees: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    loss_budget: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    max_spread_points: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    annual_rate: float = Field(ge=-.1,le=.5,allow_inf_nan=False)
    expiry_ms: int = Field(gt=0,le=4102444800000)
    scenario_ms: int = Field(gt=0,le=4102444800000)
    max_skew_ms: int = Field(ge=1,le=30000)
    up_bps: float = Field(gt=0,le=5000,allow_inf_nan=False)
    down_bps: float = Field(ge=-5000,lt=0,allow_inf_nan=False)
    iv_shift_pp: float = Field(ge=-100,le=100,allow_inf_nan=False)


@router.post("/pcr/strike-comparison")
def pcr_strike_comparison(body: PcrStrikeComparison,user: UserContext = Depends(get_current_user)):
    from app.engines.pcr.strike_comparison import Rules, compare
    from app.engines.pcr.sampled_replay import ReplayError
    from app.services.kite_engine.market_hours import is_market_open, POLICY_VERSION
    owned(user,body.account_id)
    if body.chain_id==body.curve_id:
        raise HTTPException(422,"Distinct chain and curve archive identities required")
    chain=safe(lambda:store.find(user.user_id,body.account_id,body.chain_id))
    curve=safe(lambda:store.find(user.user_id,body.account_id,body.curve_id))
    if any(x.get("underlying")!=body.underlying or x.get("exchange")!=body.exchange for x in (chain,curve)):
        raise HTTPException(422,"Requested underlying or exchange mismatch")
    rules=Rules(**body.model_dump(exclude={"account_id","underlying","exchange","chain_id","curve_id","expiry","mode"}))
    def session_allowed(stamp,exchange):
        moment=datetime.fromtimestamp(stamp/1000,store.IST)
        return moment.hour*60+moment.minute<930 and is_market_open(moment,exchange=exchange,include_special=False)
    try:
        result=compare(chain,curve,expiry=body.expiry,mode=body.mode,rules=rules,session_allowed=session_allowed)
    except ReplayError as error:
        raise HTTPException(422,str(error)) from None
    return {"account_id":body.account_id,"underlying":body.underlying,"exchange":body.exchange,
            "chain_id":body.chain_id,"curve_id":body.curve_id,"expiry":body.expiry,
            "calendar_policy":POLICY_VERSION,"rules":body.model_dump(exclude={"account_id","underlying","exchange","chain_id","curve_id","expiry","mode"}),
            "result":result}


class PcrContinuationSelection(PcrStrikeComparison):
    mode: Literal["continuation"]
    prior_chain_ids: list[str] = Field(min_length=2,max_length=2)
    min_spot_bps: float = Field(gt=0,le=1000,allow_inf_nan=False)
    min_imbalance: float = Field(ge=0,le=1,allow_inf_nan=False)


@router.post("/pcr/continuation-selection")
def pcr_continuation_selection(body: PcrContinuationSelection,user: UserContext = Depends(get_current_user)):
    import re
    from app.engines.pcr.continuation_selection import select
    from app.engines.pcr.strike_comparison import Rules
    from app.engines.pcr.sampled_replay import ReplayError
    from app.services.kite_engine.market_hours import is_market_open, POLICY_VERSION
    owned(user,body.account_id)
    ids=[*body.prior_chain_ids,body.chain_id]
    if len(set(ids+[body.curve_id]))!=4 or any(not re.fullmatch(r"[a-f0-9]{64}",x) for x in ids):
        raise HTTPException(422,"Three distinct ordered chain observations and one curve required")
    frames=safe(lambda:store.find_many(user.user_id,body.account_id,ids))
    curve=safe(lambda:store.find(user.user_id,body.account_id,body.curve_id))
    if any(x.get("underlying")!=body.underlying or x.get("exchange")!=body.exchange for x in [*frames,curve]):
        raise HTTPException(422,"Requested underlying or exchange mismatch")
    params=body.model_dump(exclude={"account_id","underlying","exchange","chain_id","curve_id","expiry",
                                   "mode","prior_chain_ids","min_spot_bps","min_imbalance"})
    def session_allowed(stamp,exchange):
        moment=datetime.fromtimestamp(stamp/1000,store.IST)
        return moment.hour*60+moment.minute<930 and is_market_open(moment,exchange=exchange,include_special=False)
    try:
        result=select(frames,curve,expiry=body.expiry,rules=Rules(**params),
                      min_spot_bps=body.min_spot_bps,min_imbalance=body.min_imbalance,session_allowed=session_allowed)
    except ReplayError as error:
        raise HTTPException(422,str(error)) from None
    return {"account_id":body.account_id,"underlying":body.underlying,"exchange":body.exchange,
            "chain_id":body.chain_id,"prior_chain_ids":body.prior_chain_ids,"curve_id":body.curve_id,
            "expiry":body.expiry,"calendar_policy":POLICY_VERSION,
            "rules":{**params,"min_spot_bps":body.min_spot_bps,"min_imbalance":body.min_imbalance},
            "result":result}


@router.get("/pcr/comparison-index")
def pcr_comparison_index(account_id: str = Query(min_length=1,max_length=128),
                         underlying: str = Query(min_length=1,max_length=50),
                         exchange: Literal["NFO","BFO"] = Query(),
                         user: UserContext = Depends(get_current_user)):
    owned(user,account_id)
    return safe(lambda:store.comparison_index(user.user_id,account_id,underlying,exchange))


class PcrFrozenStudy(Scope):
    train_from: str = Field(min_length=10,max_length=10)
    train_to: str = Field(min_length=10,max_length=10)
    validation_from: str = Field(min_length=10,max_length=10)
    validation_to: str = Field(min_length=10,max_length=10)
    test_from: str = Field(min_length=10,max_length=10)
    test_to: str = Field(min_length=10,max_length=10)
    embargo_days: int = Field(ge=1,le=7)
    expiry: str = Field(min_length=10,max_length=10)
    window_size: int = Field(ge=5,le=20)
    min_spot_bps: float = Field(gt=0,le=1000,allow_inf_nan=False)
    min_imbalance: float = Field(ge=0,le=1,allow_inf_nan=False)
    lots: int = Field(ge=1,le=20)
    cost_rupees: float = Field(ge=0,le=1e12,allow_inf_nan=False)
    cost_low_rupees: float | None = Field(default=None,ge=0,le=1e12,allow_inf_nan=False)
    cost_high_rupees: float | None = Field(default=None,ge=0,le=1e12,allow_inf_nan=False)
    require_prospective_test: bool | None = None
    b0_policy: dict | None = None
    b0_comparisons: dict | None = None
    target_rupees: float = Field(gt=0,le=1e12,allow_inf_nan=False)
    stop_rupees: float = Field(gt=0,le=1e12,allow_inf_nan=False)
    max_gap_ms: int = Field(gt=0,le=180000)
    min_delay_ms: int = Field(gt=0,le=180000)
    max_entry_delay_ms: int = Field(gt=0,le=180000)


class PcrStudyIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    account_id: str = Field(min_length=1,max_length=128)
    study_id: str = Field(pattern=r"^[a-f0-9]{64}$")


@router.post("/pcr/studies")
def pcr_register_study(body:PcrFrozenStudy,user:UserContext=Depends(get_current_user)):
    from app.services import pcr_frozen_study
    owned(user,body.account_id)
    return safe(lambda:pcr_frozen_study.register(user.user_id,body.account_id,
                                               body.model_dump(exclude={"account_id"},exclude_none=True)))


@router.post("/pcr/studies/run")
def pcr_run_study(body:PcrStudyIdentity,user:UserContext=Depends(get_current_user)):
    from app.services import pcr_frozen_study
    from app.engines.pcr.sampled_replay import ReplayError
    owned(user,body.account_id)
    try:
        return safe(lambda:pcr_frozen_study.run(user.user_id,body.account_id,body.study_id))
    except ReplayError as error:
        raise HTTPException(422,str(error)) from None


@router.get("/pcr/studies/{study_id}")
def pcr_get_study(study_id:str,account_id:str=Query(min_length=1,max_length=128),
                  user:UserContext=Depends(get_current_user)):
    from app.services import pcr_frozen_study
    owned(user,account_id)
    return safe(lambda:pcr_frozen_study.get(user.user_id,account_id,study_id))


class PcrLifecycle(PcrContinuationSelection):
    end_ms: int = Field(gt=0,le=4102444800000)
    min_entry_delay_ms: int = Field(gt=0,le=180000)
    max_entry_delay_ms: int = Field(gt=0,le=180000)
    max_gap_ms: int = Field(gt=0,le=180000)
    max_hold_ms: int = Field(gt=0,le=600000)
    stop_rupees: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    trail_activation_rupees: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    trail_distance_rupees: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    exit_mode: Literal["target","trailing"]
    structure_exit: bool


@router.post("/pcr/continuation-lifecycle")
def pcr_continuation_lifecycle(body:PcrLifecycle,user:UserContext=Depends(get_current_user)):
    import re
    from dataclasses import fields
    from app.engines.pcr.opportunity_lifecycle import ExitRules,lifecycle
    from app.engines.pcr.strike_comparison import Rules
    from app.engines.pcr.sampled_replay import ReplayError
    from app.services.kite_engine.market_hours import is_market_open,POLICY_VERSION
    owned(user,body.account_id)
    ids=[*body.prior_chain_ids,body.chain_id]
    if len(set(ids+[body.curve_id]))!=4 or any(not re.fullmatch(r"[a-f0-9]{64}",x) for x in ids):
        raise HTTPException(422,"Distinct decision chain and curve identities required")
    frames=safe(lambda:store.find_many(user.user_id,body.account_id,ids))
    curve=safe(lambda:store.find(user.user_id,body.account_id,body.curve_id))
    if any(x.get("underlying")!=body.underlying or x.get("exchange")!=body.exchange for x in [*frames,curve]):
        raise HTTPException(422,"Requested underlying or exchange mismatch")
    later=safe(lambda:store.lifecycle_slice(user.user_id,body.account_id,body.underlying,body.exchange,body.chain_id,body.end_ms))
    def session_allowed(stamp,exchange):
        moment=datetime.fromtimestamp(stamp/1000,store.IST)
        return moment.hour*60+moment.minute<930 and is_market_open(moment,exchange=exchange,include_special=False)
    try:
        result=lifecycle(frames,curve,[x["frame"] for x in later],expiry=body.expiry,
                         rules=Rules(**{f.name:getattr(body,f.name) for f in fields(Rules)}),
                         exit_rules=ExitRules(**{f.name:getattr(body,f.name) for f in fields(ExitRules)}),
                         min_spot_bps=body.min_spot_bps,min_imbalance=body.min_imbalance,session_allowed=session_allowed)
    except ReplayError as error:
        raise HTTPException(422,str(error)) from None
    return {"account_id":body.account_id,"underlying":body.underlying,"exchange":body.exchange,
            "request":body.model_dump(),"later_snapshot_ids":[x["id"] for x in later],
            "calendar_policy":POLICY_VERSION,"result":result}


@router.post("/pcr/opportunities/evaluate")
def pcr_publish_opportunity(body:PcrLifecycle,user:UserContext=Depends(get_current_user)):
    """Recompute from owned archives on the server; never accept result JSON."""
    from app.services import pcr_opportunity_ledger
    reply=pcr_continuation_lifecycle(body,user)
    saved=safe(lambda:pcr_opportunity_ledger.publish_continuation(user.user_id,body.account_id,reply))
    return {"account_id":body.account_id,**saved}


@router.get("/pcr/opportunities")
def pcr_opportunities(account_id:str=Query(min_length=1,max_length=128),
                      user:UserContext=Depends(get_current_user)):
    from app.services import pcr_opportunity_ledger
    owned(user,account_id)
    return safe(lambda:pcr_opportunity_ledger.index(user.user_id,account_id))


@router.get("/pcr/opportunities/history")
def pcr_signal_history(account_id:str=Query(min_length=1,max_length=128),
                       until_ms:int|None=Query(default=None,gt=0),cursor:str=Query(default="",max_length=81),
                       days:int=Query(default=7,ge=7,le=15),as_of_ms:int|None=Query(default=None,gt=0),
                       strategy:Literal["All","Scalp","Intraday","BTST","Expiry","Dual"]=Query(default="All"),
                       user:UserContext=Depends(get_current_user)):
    from app.services import pcr_opportunity_ledger as ledger
    owned(user,account_id)
    return safe(lambda:ledger.history(user.user_id,account_id,until_ms=until_ms,cursor=cursor,strategy=strategy,days=days,as_of_ms=as_of_ms))


@router.get("/pcr/opportunities/{identity}")
def pcr_opportunity_detail(identity:str,account_id:str=Query(min_length=1,max_length=128),
                           user:UserContext=Depends(get_current_user)):
    from app.services import pcr_opportunity_ledger
    owned(user,account_id)
    return safe(lambda:pcr_opportunity_ledger.get(user.user_id,account_id,identity))


class PcrForegroundSecondary(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    underlying: str = Field(min_length=1,max_length=50,pattern=r"^[A-Z0-9 .&_/-]+$")
    exchange: Literal["NFO","BFO"]
    expiry: str = Field(min_length=10,max_length=10)
    expiry_ms: int = Field(gt=0,le=4102444800000)


class PcrForegroundLifecycleRules(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    min_entry_delay_ms: int = Field(ge=1,le=180000)
    max_entry_delay_ms: int = Field(ge=1,le=180000)
    max_gap_ms: int = Field(ge=1,le=180000)
    max_hold_ms: int = Field(ge=1,le=600000)
    stop_rupees: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    trail_activation_rupees: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    trail_distance_rupees: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    exit_mode: Literal["target","trailing"]
    structure_exit: bool


class PcrBtstSettings(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    entry_start_ms: int = Field(gt=0,le=4102444800000)
    entry_cutoff_ms: int = Field(gt=0,le=4102444800000)
    exit_start_ms: int = Field(gt=0,le=4102444800000)
    exit_cutoff_ms: int = Field(gt=0,le=4102444800000)
    min_close_location: float = Field(ge=.5,le=1,allow_inf_nan=False)
    min_breadth: float = Field(ge=.5,le=1,allow_inf_nan=False)
    max_calendar_nights: int = Field(ge=1,le=7)
    allow_nonconsecutive_dates: bool


class PcrForegroundScan(Scope):
    secondary: PcrForegroundSecondary | None = None
    btst: PcrBtstSettings | None = None
    lifecycle: PcrForegroundLifecycleRules | None = None
    mode: Literal["continuation","context_continuation","breakout","reversal","directional","dual","hero_zero","btst"] = "continuation"
    context_min_relative_volume: float | None = Field(default=None,gt=0,le=1000,allow_inf_nan=False)
    context_min_directional_breadth: float | None = Field(default=None,ge=.5,le=1,allow_inf_nan=False)
    context_min_wall_reduction: float | None = Field(default=None,gt=0,le=1,allow_inf_nan=False)
    context_breakout_buffer_bps: float | None = Field(default=None,ge=0,le=1000,allow_inf_nan=False)
    expiry_entry_cutoff_ms: int | None = Field(default=None,gt=0,le=4102444800000)
    expiry_exit_start_ms: int | None = Field(default=None,gt=0,le=4102444800000)
    expiry_exit_cutoff_ms: int | None = Field(default=None,gt=0,le=4102444800000)
    expiry_stop_rupees: float | None = Field(default=None,gt=0,le=1e9,allow_inf_nan=False)
    expiry_min_minutes: float | None = Field(default=None,gt=0,le=1440,allow_inf_nan=False)
    expiry_max_minutes: float | None = Field(default=None,gt=0,le=1440,allow_inf_nan=False)
    expiry_min_wall_reduction: float | None = Field(default=None,gt=0,le=1,allow_inf_nan=False)
    expiry_min_gamma: float | None = Field(default=None,gt=0,le=1e9,allow_inf_nan=False)
    expiry_max_theta_cost: float | None = Field(default=None,gt=0,le=1e9,allow_inf_nan=False)
    expiry_max_hero_premium: float | None = Field(default=None,gt=0,le=1e9,allow_inf_nan=False)
    monitor_id: str | None = Field(default=None,pattern=r"^[a-f0-9]{32}$")
    expiry: str = Field(min_length=10,max_length=10)
    forward_method: Literal["futures","parity"] = "futures"
    lots: int = Field(ge=1,le=20)
    cost_rupees: float = Field(ge=0,le=1e9,allow_inf_nan=False)
    target_rupees: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    loss_budget: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    planning_stop_rupees: float | None = Field(default=None,gt=0,le=1e9,allow_inf_nan=False)
    max_spread_points: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    annual_rate: float = Field(ge=-.1,le=.5,allow_inf_nan=False)
    expiry_ms: int = Field(gt=0,le=4102444800000)
    scenario_seconds: int | None = Field(default=None,ge=1,le=600)
    max_skew_ms: int = Field(ge=1,le=30000)
    up_bps: float = Field(gt=0,le=5000,allow_inf_nan=False)
    down_bps: float = Field(ge=-5000,lt=0,allow_inf_nan=False)
    iv_shift_pp: float = Field(ge=-100,le=100,allow_inf_nan=False)
    min_spot_bps: float = Field(gt=0,le=1000,allow_inf_nan=False)
    min_imbalance: float = Field(ge=0,le=1,allow_inf_nan=False)


@router.post("/pcr/foreground-scan")
async def pcr_foreground_scan(body:PcrForegroundScan,user:UserContext=Depends(get_current_user)):
    return await _foreground_scan(body,user)


async def _foreground_scan(body,user,*,scheduled=False):
    from dataclasses import fields
    from app.services import pcr_foreground_monitor as monitor
    from app.engines.pcr.strike_comparison import Rules,validate
    from app.engines.pcr.sampled_replay import ReplayError
    from app.engines.pcr import intraday_research
    from app.services import pcr_kite_context, pcr_foreground_expiry, pcr_foreground_lifecycle as tracking
    from app.engines.pcr import opportunity_lifecycle
    from app.engines.pcr.execution_economics import planning_levels, EconomicsError
    from app.engines.pcr import expiry_research, btst_research
    from app.services import pcr_foreground_btst
    from app.engines.pcr.btst_research import SCOPES
    from app.engines.pcr.sampled_replay import day
    contextual=body.mode in ("context_continuation","breakout","reversal")
    expiry_mode=body.mode in ("directional","dual","hero_zero")
    btst_mode=body.mode=="btst"
    from app.services.kite_engine.market_hours import is_market_open,POLICY_VERSION
    owned(user,body.account_id)
    def allowed(stamp,exchange):
        moment=datetime.fromtimestamp(stamp/1000,store.IST)
        try:
            return moment.hour*60+moment.minute<930 and is_market_open(moment,exchange=exchange,include_special=False)
        except LookupError:
            return False
    def rules_at(stamp):
        return Rules(**{f.name:(body.expiry_exit_start_ms+body.scenario_seconds*1000 if expiry_mode else body.btst.exit_start_ms if btst_mode else stamp+body.scenario_seconds*1000) if f.name=="scenario_ms" else
                        getattr(body,f.name) for f in fields(Rules)})
    now=int(time.time()*1000)
    scopes=[(body.underlying,body.exchange,body.expiry,body.expiry_ms)]
    if body.secondary is not None:
        secondary=body.secondary
        scopes.append((secondary.underlying,secondary.exchange,secondary.expiry,secondary.expiry_ms))
    context_rules=None
    expiry_rules=None
    exit_rules=None
    btst_plan=btst_rules=btst_grant=None
    try:
        if body.planning_stop_rupees is not None and (
                btst_mode or expiry_mode or body.lifecycle is not None or
                not body.cost_rupees < body.planning_stop_rupees <= body.loss_budget):
            raise ReplayError("Planning stop requires intraday decision-only mode and costs < stop <= loss budget")
        if btst_mode:
            if body.btst is None or body.secondary is not None or body.lifecycle is not None or (body.underlying,body.exchange) not in SCOPES:
                raise ReplayError("BTST requires explicit overnight windows and one admitted index; no intraday lifecycle")
            active=accounts.get_active(user.user_id)
            if active is None or active.id!=body.account_id or active.connected is not True or active.is_paper is not False:
                raise ReplayError("Connected active real BTST research account required")
            b=body.btst
            btst_plan=btst_research.SessionPlan(day(b.entry_start_ms),day(b.exit_start_ms),b.entry_start_ms,
                b.entry_cutoff_ms,b.exit_start_ms,b.exit_cutoff_ms,body.expiry_ms,POLICY_VERSION)
            # Decision adapter converts the explicit rupee target to points
            # using the selected contract's actual lot quantity.
            btst_rules=btst_research.Rules(body.lots,body.cost_rupees,body.target_rupees,body.loss_budget,
                body.max_spread_points,body.min_spot_bps,body.min_imbalance,b.min_close_location,b.min_breadth,
                30000,30000,30000,b.max_calendar_nights,b.allow_nonconsecutive_dates,"up")
            btst_research.validate_rules(btst_rules)
            pcr_foreground_btst.check_windows(btst_plan,body.expiry,body.exchange,btst_rules,now,allowed)
            btst_grant=pcr_foreground_btst.grant(user.user_id,body.account_id,body.underlying,body.exchange,btst_plan,now)
        elif body.btst is not None or body.scenario_seconds is None:
            raise ReplayError("Explicit strategy-specific assumptions required")
        if body.lifecycle is not None:
            if body.secondary is not None:
                raise ReplayError("Lifecycle observation requires one enrolled scope within six-cycle limit")
            exit_rules=opportunity_lifecycle.ExitRules(**body.lifecycle.model_dump())
            opportunity_lifecycle.validate(exit_rules,body.target_rupees)
        if contextual:
            if any(v[1]!="NFO" for v in scopes):
                raise ReplayError("Current contextual provider is restricted to NFO stock options")
            context_rules=intraday_research.Rules(body.min_spot_bps,body.min_imbalance,
                body.context_min_relative_volume,body.context_min_directional_breadth,
                body.context_min_wall_reduction,30000,body.context_breakout_buffer_bps)
            intraday_research.validate(context_rules)
        if expiry_mode:
            cutoffs=(body.expiry_entry_cutoff_ms,body.expiry_exit_start_ms,body.expiry_exit_cutoff_ms)
            if (any(x is None for x in cutoffs) or not cutoffs[0]<cutoffs[1]<=cutoffs[2]
                    or (now>=cutoffs[0] and not (exit_rules is not None and body.monitor_id is not None))):
                raise ReplayError("Explicit future expiry entry and liquidation windows required")
            if exit_rules is not None and exit_rules.stop_rupees!=body.expiry_stop_rupees:
                raise ReplayError("Expiry decision and sampled lifecycle must share the same stop assumption")
            expiry_rules=expiry_research.Rules(body.lots,body.cost_rupees,body.target_rupees,
                body.expiry_stop_rupees,body.loss_budget,body.max_spread_points,30000,
                exit_rules.max_gap_ms if exit_rules else 180000,
                exit_rules.min_entry_delay_ms if exit_rules else 1000,
                exit_rules.max_entry_delay_ms if exit_rules else 30000,
                body.expiry_min_minutes,body.expiry_max_minutes,body.min_spot_bps,body.min_imbalance,
                body.expiry_min_wall_reduction,body.expiry_min_gamma,body.expiry_max_theta_cost,
                body.expiry_max_hero_premium,("up","down") if body.mode=="dual" else ("up",))
            expiry_research.validate(expiry_rules,body.mode)
        from dataclasses import replace
        rules=rules_at(now)
        if len({v[:3] for v in scopes})!=len(scopes):
            raise ReplayError("Distinct enrolled underlying/venue/expiry scopes required")
        for underlying,exchange,expiry,cutoff in scopes:
            safe(lambda:store.symbol(underlying))
            validate(replace(rules,expiry_ms=cutoff),expiry)
            if expiry_mode and ((underlying,exchange) not in SCOPES or expiry!=day(now) or
                    not cutoffs[2]<cutoff or rules.scenario_ms>cutoffs[2] or
                    any(day(x)!=expiry or not allowed(x,exchange) for x in cutoffs)):
                raise ReplayError("Expiry research requires admitted cash-settled index scope and same-session windows")
            if not allowed(now,exchange):
                raise ReplayError("Regular verified market session unavailable")
    except ReplayError as error:
        raise HTTPException(422,str(error)) from None
    key=(body.model_dump_json(exclude={"monitor_id"}),)
    identity,s=safe(lambda:monitor.begin(user.user_id,body.account_id,key,body.monitor_id))
    if body.monitor_id is None:
        asyncio.get_running_loop().call_later(monitor.TTL_MS/1000,monitor.close,user.user_id,body.account_id,identity)
    enrolled=scopes[s.cycles%len(scopes)]
    body=body.model_copy(update=dict(zip(("underlying","exchange","expiry","expiry_ms"),enrolled)))
    lease=None
    completed=False
    lifecycle=s.lifecycle
    try:
        lease=await run_in_threadpool(lambda:safe(lambda:store.begin_record(user.user_id,body.account_id)))
        async with asyncio.timeout(25):
            market_context=None
            context_error=None
            if lifecycle is None and contextual and len(s.scope_frames.get(enrolled,[]))>=2:
                from app.api.v1.endpoints.kite import _run
                async def read_context(client):
                    try:
                        return await pcr_kite_context.acquire(client,body.underlying,now_ms=int(time.time()*1000)),None
                    except (ReplayError,LookupError) as exc:
                        # _run maps arbitrary exceptions to generic broker errors.
                        # Preserve an expected missing-evidence WAIT without retry.
                        return None,str(exc)
                market_context,context_error=await _run(user,read_context,expected_account_id=body.account_id)
            btst_evidence=None
            if btst_mode and len(s.scope_frames.get(enrolled,[]))>=2:
                from app.api.v1.endpoints.kite import _run
                async def read_btst(client):
                    try:
                        return await pcr_foreground_btst.acquire(client,body.underlying,body.exchange,btst_plan,btst_grant),None
                    except (ReplayError,store.ResearchError,LookupError) as exc:
                        return None,str(exc)
                btst_evidence,context_error=await _run(user,read_btst,expected_account_id=body.account_id)
            selection={}
            if scheduled and (expiry_mode or btst_mode):
                prior=s.scope_frames.get(enrolled,[])
                strikes=tuple(r["strike"] for r in prior[0]["expiries"][0]["rows"]) if prior else ()
                selection["window"]=(body.expiry,strikes)
            frame,receipt=await _read_capture(Capture(account_id=body.account_id,underlying=body.underlying,
                                                      exchange=body.exchange,kind="chain"),user,**selection)
            now=int(time.time()*1000)
            monitor.check_frame(frame,receipt,(body.underlying,body.exchange),body.expiry,now,allowed)
            frames=(s.scope_frames.get(enrolled,[])+[frame])[-3:]
            curve=None
            if lifecycle is None and len(frames)==3 and body.forward_method=="futures":
                curve,_=await _read_capture(Capture(account_id=body.account_id,underlying=body.underlying,
                                                     exchange=body.exchange,kind="curve"),user)
            now=int(time.time()*1000)
            # Reject a slow acquisition even if earlier timestamps were fresh.
            monitor.check_frame(frame,receipt,(body.underlying,body.exchange),body.expiry,now,allowed)
            if lifecycle is not None:
                lifecycle=await run_in_threadpool(lambda:tracking.advance(lifecycle,frame,receipt,now=now,allowed=allowed))
                result={"status":"wait","reason":lifecycle["reason"],"card":None,"decision":None}
            elif btst_mode:
                receipts=(s.scope_receipts.get(enrolled,[])+[receipt])[-3:]
                result=await run_in_threadpool(lambda:pcr_foreground_btst.evaluate(frames,receipts,curve,
                    expiry=body.expiry,rules=rules_at(now),btst_rules=btst_rules,plan=btst_plan,evidence=btst_evidence,
                    now=now,session_allowed=allowed,forward_method=body.forward_method))
            elif expiry_mode:
                plan=expiry_research.Plan(body.expiry,body.expiry_entry_cutoff_ms,body.expiry_exit_start_ms,
                    body.expiry_exit_cutoff_ms,body.expiry_ms,rules_at(now).scenario_ms,POLICY_VERSION,"cash")
                receipts=(s.scope_receipts.get(enrolled,[])+[receipt])[-3:]
                result=await run_in_threadpool(lambda:pcr_foreground_expiry.evaluate(frames,receipts,curve,
                    expiry=body.expiry,rules=rules_at(now),expiry_rules=expiry_rules,plan=plan,mode=body.mode,
                    now=now,session_allowed=allowed,forward_method=body.forward_method))
            else:
                result=await run_in_threadpool(lambda:monitor.evaluate(frames,curve,expiry=body.expiry,rules=rules_at(now),
                    now=now,min_spot_bps=body.min_spot_bps,min_imbalance=body.min_imbalance,session_allowed=allowed,forward_method=body.forward_method,
                    mode=body.mode,market_context=market_context,context_rules=context_rules))
            if context_error is not None:
                result={"status":"wait","reason":context_error,"card":None,"decision":None}
            owned(user,body.account_id)
            active=accounts.get_active(user.user_id)
            if active is None or active.id!=body.account_id:
                raise HTTPException(409,"Active research account changed")
            if btst_mode and (active.connected is not True or active.is_paper is not False or
                    pcr_foreground_btst.grant(user.user_id,body.account_id,body.underlying,body.exchange,
                    btst_plan,int(time.time()*1000))!=btst_grant):
                raise ReplayError("Reviewed overnight evidence or account changed during acquisition")
            # Shared descriptive projection for every foreground candidate, including expiry pairs.
            # Never change the hypothesis because optional display evidence is unavailable.
            if result["status"]=="candidate":
                from app.services.pcr_card_intelligence import build
                try:
                    result["card"]["intelligence"]=await run_in_threadpool(
                        lambda:build(frames,result["card"],session_allowed=allowed))
                except ReplayError:
                    result["card"]["intelligence"]=None
            # Do not publish an already stale candidate after CPU evaluation.
            if int(time.time()*1000)-now>5000:
                result={"status":"wait","reason":"Evaluation exceeded freshness window","card":None,"decision":None}
            if result["status"]=="candidate":
                card=result["card"]
                stop=(body.expiry_stop_rupees if expiry_mode else
                      body.lifecycle.stop_rupees if body.lifecycle is not None else body.planning_stop_rupees)
                try:
                    levels=planning_levels(debit=card["debit"],size=card["quantity"],
                        round_trip_cost=body.cost_rupees,target_rupees=body.target_rupees,
                        stop_rupees=stop,overnight=btst_mode)
                    if body.planning_stop_rupees is not None and levels["stop_reference"] is None:
                        raise EconomicsError("Configured stop has no positive below-entry reference for selected contract")
                    from app.services.pcr_card_intelligence import dynamic_levels
                    card["dynamic_levels"]=dynamic_levels(frames,card)
                    card["planning"]=levels
                except EconomicsError as error:
                    result={"status":"wait","reason":str(error),"card":None,"decision":None}
            if exit_rules is not None and lifecycle is None and result["status"]=="candidate":
                try:
                    policy=tracking.Policy(exit_rules,body.target_rupees,body.cost_rupees,body.loss_budget,
                        body.lots,body.max_spread_points,rules_at(now).scenario_ms,
                        body.expiry_entry_cutoff_ms if expiry_mode else None,
                        body.expiry_exit_start_ms if expiry_mode else None,
                        body.expiry_exit_cutoff_ms if expiry_mode else None,
                        body.expiry_max_hero_premium if body.mode=='hero_zero' else None,
                        int(body.expiry_min_minutes*60000) if expiry_mode else 0,
                        body.expiry_ms if expiry_mode else None)
                    lifecycle=await run_in_threadpool(lambda:tracking.start(result,frame,receipt,p=policy,now=now,allowed=allowed))
                except (ReplayError,tracking.EconomicsError) as error:
                    result={"status":"wait","reason":str(error),"card":None,"decision":None}
            if lifecycle is not None and s.cycles+1>=monitor.MAX_CYCLES and lifecycle["state"] not in tracking.TERMINAL:
                lifecycle=tracking.finish(lifecycle,"incomplete","Bounded monitor ended before observed entry or exit",now)
                result={"status":"wait","reason":lifecycle["reason"],"card":None,"decision":None}
            terminal=(lifecycle is not None and lifecycle["state"] in tracking.TERMINAL) or (btst_mode and result["status"]=="candidate")
            remaining=safe(lambda:monitor.finish(identity,s,frame,enrolled,receipt,lifecycle=lifecycle,terminal=terminal))
            completed=True
            return {"account_id":body.account_id,"underlying":body.underlying,"exchange":body.exchange,
                    "expiry":body.expiry,"monitor_id":identity,"remaining":remaining,"observations":len(frames),
                    "evaluated_ms":now,"calendar_policy":POLICY_VERSION,"result":result,"lifecycle":tracking.public(lifecycle),
                    "enrolled_scopes":len(scopes),"cycle":s.cycles,"mode":body.mode,
                    "qualified":False,"live_entry_authorized":False,"market_wide":False,
                    "provider_capacity_verified":False,"retention":"transient_memory_only",
                    "performance_verified":False}
    except TimeoutError:
        raise HTTPException(503,"Foreground acquisition timed out; monitor stopped") from None
    except ReplayError as error:
        raise HTTPException(422,str(error)) from None
    finally:
        if not completed:
            monitor.close(user.user_id,body.account_id,identity)
        if lease is not None:
            try:
                await run_in_threadpool(lambda:store.cancel_record(user.user_id,body.account_id,lease))
            except store.ResearchUnavailable:
                pass


class PcrForegroundStop(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    account_id: str = Field(min_length=1,max_length=128)
    monitor_id: str = Field(pattern=r"^[a-f0-9]{32}$")


@router.post("/pcr/foreground-stop")
def pcr_foreground_stop(body:PcrForegroundStop,user:UserContext=Depends(get_current_user)):
    from app.services import pcr_foreground_monitor as monitor
    owned(user,body.account_id)
    monitor.close(user.user_id,body.account_id,body.monitor_id)
    return {"account_id":body.account_id,"monitor_id":body.monitor_id,"stopped":True}


@router.get("/pcr/operational-readiness")
def pcr_operational_readiness(account_id:str=Query(min_length=1,max_length=128),
                              user:UserContext=Depends(get_current_user)):
    """Observed local state only; no credential exposure or new broker calls."""
    from app.services.exchanges.kite import ticker_manager
    owned(user,account_id)
    account=accounts.get_active(user.user_id)
    matches=account is not None and getattr(account,"id",None)==account_id
    connected=bool(matches and getattr(account,"connected",False) is True
                   and getattr(account,"is_paper",True) is False)
    status=ticker_manager.status(user.user_id)
    stream_matches=bool(connected and status.get("account_id")==account_id)
    stream_connected=bool(stream_matches and status.get("active") is True and status.get("connected") is True)
    tokens=status.get("subscribed")
    token_count=len(set(t for t in tokens if type(t) is int and t>0)) if stream_connected and isinstance(tokens,list) else None
    now=int(time.time()*1000)
    last=status.get("last_tick_ms")
    # Do not interpret unknown timestamp units as evidence of fresh exchange data.
    callback_age=now-last if stream_connected and type(last) is int and 0<last<=now and now-last<=86400000 else None
    archive=safe(lambda:store.recording_status(user.user_id,account_id))
    return {"account_id":account_id,"observed_ms":now,"active_account_matches":matches,
            "connected_real_account":connected,"shared_ticker_connected":stream_connected,
            "shared_subscribed_tokens":token_count,"last_tick_age_ms":callback_age,
            "archive_capacity_available":archive["archive_capacity_available"],
            "provider_entitlement_verified":False,"provider_capacity_verified":False,
            "retention_authorized":False,"automatic_recording":False,
            "market_wide":False,"qualified":False,"live_entry_authorized":False,
            "blockers":["Provider entitlement and retention permission not independently verified",
                        "Shared subscription capacity and exchange timestamp provenance not independently verified",
                        "Contextual and stock-stream publication authority not bound to runtime"]}


class PcrTransientScalp(Scope):
    expiry: str = Field(min_length=10,max_length=10)
    symbol: str = Field(min_length=1,max_length=100,pattern=r"^[A-Z0-9&._-]+$")
    duration_ms: int = Field(ge=3000,le=15000)
    lots: int = Field(ge=1,le=20)
    round_trip_cost: float = Field(ge=0,le=1e9,allow_inf_nan=False)
    target_points: float = Field(ge=1,le=1e9,allow_inf_nan=False)
    loss_budget: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    scenario_exit_price: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    max_spread_points: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    max_source_lag_ms: int = Field(ge=1,le=10000)
    max_gap_ms: int = Field(ge=1,le=30000)
    min_entry_delay_ms: int = Field(ge=1,le=30000)
    max_entry_delay_ms: int = Field(ge=1,le=60000)
    min_bid_velocity: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    min_bid_acceleration: float = Field(ge=0,le=1e9,allow_inf_nan=False)
    stop_points: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    max_hold_ms: int = Field(ge=1,le=600000)
    exit_mode: Literal["fixed_target","trailing"]
    trail_activation_points: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    trail_distance_points: float = Field(gt=0,le=1e9,allow_inf_nan=False)
    structure_exit: bool


@router.post("/pcr/transient-scalp")
async def pcr_transient_scalp(body:PcrTransientScalp,user:UserContext=Depends(get_current_user)):
    return await _capture_scalp(body,user)


async def _capture_scalp(body,user,scheduled=None):
    from dataclasses import fields, replace
    from app.services import pcr_transient_scalp as scalp
    from app.engines.pcr.scalp_research import Rules,validate_rules
    from app.engines.pcr.execution_economics import EconomicsError
    from app.services.kite_engine.market_hours import is_market_open
    from app.api.v1.endpoints.kite import _run
    owned(user,body.account_id)
    def allowed(stamp,exchange):
        moment=datetime.fromtimestamp(stamp/1000,store.IST)
        try:
            return moment.hour*60+moment.minute<930 and is_market_open(moment,exchange=exchange,include_special=False)
        except LookupError:
            return False
    def check_account():
        owned(user,body.account_id)
        active=accounts.get_active(user.user_id)
        if active is None or active.id!=body.account_id or active.connected is not True or active.is_paper is not False:
            raise HTTPException(409,"Connected active real research account required")
    check_account()
    now=scalp.now_ms()
    try:
        if (body.exchange!="NFO" or date.fromisoformat(body.expiry).isoformat()!=body.expiry
                or datetime.fromtimestamp(now/1000,store.IST).date().isoformat()>=body.expiry
                or not allowed(now,body.exchange)):
            raise EconomicsError("Regular non-expiry NFO stock-option session required")
        rules=Rules(**{f.name:getattr(body,f.name) for f in fields(Rules)})
        validate_rules(rules)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from None
    grant=safe(lambda:scalp.permission(user.user_id,body.account_id,now+45000))
    lease=None
    try:
        lease=await run_in_threadpool(lambda:safe(lambda:store.begin_record(user.user_id,body.account_id)))
        async with asyncio.timeout(40):
            async def metadata(client):
                try:
                    return await scalp.enroll(client,body.account_id,body.underlying,body.expiry,body.symbol)
                except EconomicsError as exc:
                    raise HTTPException(422,str(exc)) from None
            contract,cash_token,strike=await _run(user,metadata,expected_account_id=body.account_id)
            if scheduled:
                from app.services import pcr_market_board as board
                from app.services.pcr_provider import Scope as ProviderScope,KiteResearchProvider
                expected,guard=scheduled
                if (cash_token,contract.token,contract.lot_size)!=(expected[3],expected[4],expected[5]):
                    raise HTTPException(409,"Scheduled contract changed")
                scope=ProviderScope("kite",user.user_id,body.account_id)
                async def verify(bound):
                    await guard()
                    if bound!=scope:
                        raise HTTPException(403,"Scope changed")
                async def reference(client):
                    reader=KiteResearchProvider(scope,client,verify)
                    key="NFO:"+contract.symbol
                    quotes=(await reader.quote((key,))).require_scope(scope)
                    q,_=board.quote(quotes,key,contract.token,scalp.now_ms())
                    book=board._research_book(q.get("depth"))
                    if not book:
                        raise HTTPException(409,"Option book unavailable")
                    return book["sell"][0]["price"]
                ask=await _run(user,reference,expected_account_id=body.account_id)
                rules=replace(rules,scenario_exit_price=scalp.scheduled_exit_price(
                    ask,body.target_points,body.round_trip_cost,contract.lot_size*body.lots))
                validate_rules(rules)
                await guard()
            check_account()
            result=await scalp.capture(user.user_id,body.account_id,contract,cash_token,strike,
                rules=rules,duration_ms=body.duration_ms,session_allowed=allowed,grant=grant,
                **({"decision_only":True} if scheduled else {}))
            check_account()
            if safe(lambda:scalp.permission(user.user_id,body.account_id,scalp.now_ms()))!=grant:
                raise HTTPException(403,"Transient stream authorization changed")
            return result
    except TimeoutError:
        raise HTTPException(503,"Bounded transient stream evaluation timed out") from None
    except (EconomicsError,store.ResearchError) as exc:
        raise HTTPException(422,str(exc)) from None
    finally:
        if lease is not None:
            try:
                await run_in_threadpool(lambda:store.cancel_record(user.user_id,body.account_id,lease))
            except store.ResearchUnavailable:
                pass


class PcrAutomaticStart(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    account_id: str = Field(min_length=1,max_length=128)


class PcrAutomaticStop(PcrAutomaticStart):
    job_id: str = Field(pattern=r"^[a-f0-9]{32}$")


class PcrApprovedAutomaticStart(PcrAutomaticStart):
    repeat: bool = False
    modes: list[Literal["continuation","context_continuation","breakout","reversal","directional","dual","hero_zero","btst"]] | None = Field(default=None,min_length=1,max_length=8)


def _pcr_regular_scan_deadline(check):
    from datetime import time as clock
    now=datetime.now(store.IST)
    # Existing foreground acquisition uses the regular 15:30 IST cutoff.
    close=int(datetime.combine(now.date(),clock(15,30),tzinfo=store.IST).timestamp()*1000)
    return min(close,getattr(check,"session_expires_ms",close))


@router.post("/pcr/automatic-scan")
async def pcr_automatic_start(body:PcrApprovedAutomaticStart,request:Request,user:UserContext=Depends(get_current_user)):
    from pydantic import ValidationError
    from app.services import pcr_automatic_scan as scan
    owned(user,body.account_id)
    async def check():
        owned(user,body.account_id)
        active=accounts.get_active(user.user_id)
        if active is None or active.id!=body.account_id or active.connected is not True or active.is_paper is not False:
            raise HTTPException(409,"Connected active real research account required")
    await check()
    grant=safe(lambda:scan.permission(user.user_id,body.account_id))
    check=_background_research_check(request,user,body.account_id)
    await check()
    try:
        plans=[PcrForegroundScan.model_validate(p) for p in grant["plans"]]
        from app.services.pcr_plan_selection import select_plans
        plans=select_plans(plans,getattr(body,"modes",None))
    except (ValidationError,ValueError):
        raise HTTPException(422,"Operator research plan schema or distinct scope invalid") from None
    async def read(plan,identity):
        return await pcr_foreground_scan(plan.model_copy(update={"monitor_id":identity}),user)
    deadline=_pcr_regular_scan_deadline(check)
    return safe(lambda:scan.start(user.user_id,body.account_id,grant,plans,read,check,
        repeat_approved=getattr(body,"repeat",False),session_deadline_ms=deadline))


class PcrHistoryRecovery(PcrAutomaticStart):
    from_ms: int = Field(gt=0,le=4102444800000)
    until_ms: int = Field(gt=0,le=4102444800000)


@router.post("/pcr/opportunities/recover")
async def pcr_recover_history(body:PcrHistoryRecovery,request:Request,user:UserContext=Depends(get_current_user)):
    """Explicit account-scoped research reconstruction, no broker acquisition."""
    from pydantic import ValidationError
    from app.services import pcr_automatic_scan as scan,pcr_history_recovery as recovery
    owned(user,body.account_id)
    grant=safe(lambda:scan.permission(user.user_id,body.account_id))
    check=_background_research_check(request,user,body.account_id)
    await check()
    try:
        plans=[PcrForegroundScan.model_validate(p) for p in grant["plans"]]
    except (ValidationError,ValueError):
        raise HTTPException(422,"Approved recovery plan schema invalid") from None
    return await run_in_threadpool(lambda:safe(lambda:recovery.recover(user.user_id,body.account_id,grant,plans,
        lambda:scan.permission(user.user_id,body.account_id),check.write_guard,start=body.from_ms,end=body.until_ms,
        now=int(time.time()*1000),allowed=_stream_session_allowed)))


@router.post("/pcr/opportunities/recover-scalp")
async def pcr_recover_scalp_history(body:PcrHistoryRecovery,request:Request,user:UserContext=Depends(get_current_user)):
    """Read stopped owned stream archives; never acquire new broker data."""
    from app.services import pcr_stream_pipeline as pipeline,pcr_scalp_history_recovery as recovery
    owned(user,body.account_id)
    grant=safe(lambda:pipeline.permission(user.user_id,body.account_id))
    check=_background_research_check(request,user,body.account_id)
    await check()
    try:
        return await recovery.recover(user.user_id,body.account_id,grant,start=body.from_ms,end=body.until_ms,
            now=int(time.time()*1000),check=check,guard=check.write_guard,session_allowed=_stream_session_allowed)
    except store.ResearchUnavailable as exc:
        raise HTTPException(503,str(exc)) from None
    except store.ResearchError as exc:
        raise HTTPException(422,str(exc)) from None


@router.get("/pcr/job-metadata")
async def pcr_job_metadata(account_id:str=Query(min_length=1,max_length=128),
                           kind:Literal["universe_sweep","stream_repeat"]=Query(...),
                           user:UserContext=Depends(get_current_user)):
    from app.services import pcr_job_journal as journal,pcr_universe_scan as universe,pcr_stream_pipeline as stream
    owned(user,account_id)
    active=accounts.get_active(user.user_id)
    if active is None or active.id!=account_id or active.connected is not True or active.is_paper is not False:
        raise HTTPException(409,"Connected active real research account required")
    permission=universe.permission if kind=="universe_sweep" else stream.permission
    grant=safe(lambda:permission(user.user_id,account_id))
    if grant.get("retain_job_metadata") is not True:
        return {"account_id":account_id,"kind":kind,"metadata":None}
    metadata=await run_in_threadpool(lambda:safe(lambda:journal.latest(user.user_id,account_id,kind,grant)))
    return {"account_id":account_id,"kind":kind,"metadata":metadata}


@router.get("/pcr/signal-status")
async def pcr_signal_status(account_id:str=Query(min_length=1,max_length=128),
                            user:UserContext=Depends(get_current_user)):
    """Read-only landing status; does not request broker quotes."""
    from app.services import pcr_universe_scan as universe
    from app.services.kite_engine.market_hours import is_market_open
    owned(user,account_id)
    active=accounts.get_active(user.user_id)
    connected=bool(active is not None and active.id==account_id
                   and active.connected is True and active.is_paper is False)
    now=datetime.now(store.IST)
    try:
        market_open=now.hour*60+now.minute<930 and all(
            is_market_open(now,exchange=v,include_special=False) for v in ("NFO","BFO"))
        market="open" if market_open else "closed"
    except LookupError:
        market="unknown"
    from app.services import pcr_market_board as board
    board_configured=board_auto=board_history=False
    try:
        board_grant=board.permission(user.user_id,account_id)
        board_auto=board_grant.get("auto_board") is True
        board_history="board_history" in board_grant
        board_configured=True
    except store.ResearchError:
        pass
    board_open=[v for v in ("NFO","BFO") if board.allowed(int(now.timestamp()*1000),v)]
    configured=False
    universe_history=False
    automatic_history=False
    try:
        g=universe.permission(user.user_id,account_id)
        configured=g.get("allow_full_sweep") is True
        universe_history="signal_history" in g
    except store.ResearchError:
        pass
    from app.services import pcr_automatic_scan as automatic, pcr_stream_pipeline as pipeline
    from pydantic import ValidationError
    approved=[]
    approved_rolling_sweeps=1
    scalp=False
    scalp_repeat=False
    # Configuration is independent of present connectivity. Do not report
    # a missing retention grant just because the broker is disconnected.
    try:
        grant=automatic.permission(user.user_id,account_id)
        plans=[PcrForegroundScan.model_validate(p) for p in grant["plans"]]
        if len({(p.underlying,p.exchange,p.expiry,p.mode) for p in plans})==len(plans):
            automatic_history="signal_history" in grant
            approved_rolling_sweeps=grant.get("rolling_sweeps",1)
            approved=[{"mode":m,"exchange":e} for m,e in sorted({(p.mode,p.exchange) for p in plans})]
    except (store.ResearchError,ValidationError,ValueError):
        pass
    try:
        stream_grant=pipeline.permission(user.user_id,account_id)
        scalp=True
        scalp_repeat="repeat" in stream_grant
    except store.ResearchError:
        pass
    from app.services import pcr_mode_rotation as modes
    from app.services.scan_scheduler import scheduler
    key=("kite",user.user_id,account_id,"extended-pcr")
    lane=scheduler.lanes.get(key)
    rotation=getattr(lane,"rotation",None)
    enabled=modes.enrollment(user.user_id,account_id)
    states={m:rotation.states.get(m,"pending") for m in enabled} if rotation else {}
    if _board_pauses.get(key)==now.date():
        states=dict.fromkeys(enabled,"paused")
    reference=None
    if "BTST" in enabled:
        from app.services import pcr_btst_public
        pcr_btst_public.refresh()
        reference=pcr_btst_public.summary(now)
    return {"background_modes":enabled,"mode_states":states,"btst_reference":reference,
            "schedule_revision":rotation.revision if rotation else 0,
            "active_mode":rotation.current if rotation else None,
            "account_id":account_id,"market":market,"connected":connected,
            "scanner_configured":configured,"board_configured":board_configured,"board_auto":board_auto,"board_history":board_history,"board_open":board_open,"approved_scopes":approved,"approved_rolling_sweeps":approved_rolling_sweeps,
            "scalp_configured":scalp,"scalp_repeat_configured":scalp_repeat,
            "universe_history_configured":universe_history,"automatic_history_configured":automatic_history,
            "live_entry_authorized":False}


@router.get("/pcr/automatic-scan")
async def pcr_automatic_status(account_id:str=Query(min_length=1,max_length=128),
                               user:UserContext=Depends(get_current_user)):
    from app.services import pcr_automatic_scan as scan
    owned(user,account_id)
    active=accounts.get_active(user.user_id)
    if active is None or active.id!=account_id or active.connected is not True or active.is_paper is not False:
        raise HTTPException(409,"Connected active real research account required")
    return {"account_id":account_id,"job":safe(lambda:scan.get(user.user_id,account_id))}


@router.post("/pcr/automatic-stop")
async def pcr_automatic_stop(body:PcrAutomaticStop,user:UserContext=Depends(get_current_user)):
    from app.services import pcr_automatic_scan as scan
    owned(user,body.account_id)
    try:
        return await scan.stop(user.user_id,body.account_id,body.job_id)
    except store.ResearchError as exc:
        raise HTTPException(422,str(exc)) from None


def _background_research_check(request,user,account_id):
    """Capture only verified session metadata, never retain the access token."""
    from app.core import auth,tokens
    from app.services.auth import user_store
    try:
        claims=tokens.decode(auth._bearer(request),expected_typ="access")
        version,expires=claims["ver"],claims["exp"]
        if claims["sub"]!=user.user_id or claims.get("mfa") is not True or type(version) is not int or type(expires) is not int:
            raise ValueError()
    except (tokens.TokenError,ValueError,TypeError,KeyError):
        raise HTTPException(403,"Verified real session required for unattended research") from None
    owner,role=user.user_id,user.role
    async def check():
        owned(user,account_id)
        active=accounts.get_active(owner)
        persisted=await run_in_threadpool(lambda:user_store.get_by_id(owner))
        current=await run_in_threadpool(lambda:user_store.session_is_current(owner,version,require_mfa=True))
        if (active is None or active.id!=account_id or active.connected is not True or active.is_paper is not False
                or persisted is None or persisted.role!=role or not current or time.time()>=expires):
            raise HTTPException(403,"Research session, role or active account no longer valid")
    def write_guard(conn):
        # Use the same transaction as research persistence. No nested SQLite
        # connection or access-token material is needed to check this fence.
        row=conn.execute("""SELECT u.token_version,u.is_active,u.role,t.active
            FROM users u LEFT JOIN user_totp t ON t.user_id=u.id WHERE u.id=?""",(owner,)).fetchone()
        account=conn.execute("""SELECT is_active,is_paper,LENGTH(access_token_enc)
            FROM kite_accounts WHERE user_id=? AND id=?""",(owner,account_id)).fetchone()
        if (row is None or tuple(row)!=(version,1,role,1) or time.time()>=expires
                or account is None or account[0]!=1 or account[1]!=0 or not account[2]):
            raise store.ResearchError("Persisted research session or account authorization changed")
    check.write_guard=write_guard
    check.session_version=version
    check.session_expires_ms=expires*1000
    return check


@router.post("/pcr/durable-recording")
async def pcr_durable_start(body:PcrAutomaticStart,request:Request,user:UserContext=Depends(get_current_user)):
    from app.services import pcr_durable_recorder as durable
    from app.services.kite_engine.market_hours import is_market_open
    owned(user,body.account_id)
    grant=safe(lambda:durable.permission(user.user_id,body.account_id))
    check=_background_research_check(request,user,body.account_id)
    def allowed(stamp,exchange):
        moment=datetime.fromtimestamp(stamp/1000,store.IST)
        try:
            return moment.hour*60+moment.minute<930 and is_market_open(moment,exchange=exchange,include_special=False)
        except LookupError:
            return False
    if not all(allowed(durable.now_ms(),p["exchange"]) for p in grant["scopes"]):
        raise HTTPException(422,"Regular recording session unavailable")
    async def read(scope):
        return await _read_capture(Capture(account_id=body.account_id,kind="chain",recording=True,**scope),user)
    try:
        return await durable.start(user.user_id,body.account_id,grant,read,check,allowed,write_check=check.write_guard)
    except store.ResearchUnavailable as exc:
        raise HTTPException(503,str(exc)) from None
    except store.ResearchError as exc:
        raise HTTPException(422,str(exc)) from None


@router.get("/pcr/durable-recording")
async def pcr_durable_status(account_id:str=Query(min_length=1,max_length=128),
                             user:UserContext=Depends(get_current_user)):
    from app.services import pcr_durable_recorder as durable
    owned(user,account_id)
    return {"account_id":account_id,"job":await run_in_threadpool(
        lambda:safe(lambda:durable.status(user.user_id,account_id)))}


@router.post("/pcr/durable-recording-stop")
async def pcr_durable_stop(body:PcrAutomaticStop,user:UserContext=Depends(get_current_user)):
    from app.services import pcr_durable_recorder as durable
    owned(user,body.account_id)
    return await run_in_threadpool(lambda:safe(lambda:durable.stop(user.user_id,body.account_id,body.job_id)))


def _stream_session_allowed(stamp,exchange):
    from app.services.kite_engine.market_hours import is_market_open
    moment=datetime.fromtimestamp(stamp/1000,store.IST)
    try:
        return moment.hour*60+moment.minute<930 and is_market_open(moment,exchange=exchange,include_special=False)
    except LookupError:
        return False


async def _durable_stream_cycle(user,account_id,g,check):
    from app.services import pcr_stream_pipeline as pipeline
    from app.engines.pcr.execution_economics import EconomicsError
    from app.api.v1.endpoints.kite import _run
    await check()
    if safe(lambda:pipeline.permission(user.user_id,account_id))!=g:
        raise HTTPException(403,"Durable stream authorization changed")
    allowed=_stream_session_allowed
    if not allowed(int(time.time()*1000),"NFO"):
        raise HTTPException(422,"Regular stock-option session unavailable")
    lease=None
    try:
        lease=await run_in_threadpool(lambda:safe(lambda:store.begin_record(user.user_id,account_id)))
        async with asyncio.timeout(45):
            async def enroll(client):
                try:
                    return await pipeline.enroll(client,g)
                except (EconomicsError,store.ResearchError) as exc:
                    raise HTTPException(422,str(exc)) from None
            grant,rules=await _run(user,enroll,expected_account_id=account_id)
            return await pipeline.run(user.user_id,account_id,g,grant,rules,check=check,
                                      write_check=check.write_guard,session_allowed=allowed)
    except TimeoutError:
        raise HTTPException(503,"Durable stream cycle timed out; retained evidence may require reconciliation") from None
    except store.ResearchUnavailable as exc:
        raise HTTPException(503,str(exc)) from None
    except (ValueError,store.ResearchError) as exc:
        raise HTTPException(422,str(exc)) from None
    finally:
        if lease is not None:
            try:
                await run_in_threadpool(lambda:store.cancel_record(user.user_id,account_id,lease))
            except store.ResearchUnavailable:
                pass


@router.post("/pcr/durable-stream-cycle")
async def pcr_durable_stream_cycle(body:PcrAutomaticStart,request:Request,user:UserContext=Depends(get_current_user)):
    from app.services import pcr_stream_pipeline as pipeline,pcr_stream_job as jobs
    owned(user,body.account_id)
    safe(lambda:jobs.check_idle(user.user_id))
    g=safe(lambda:pipeline.permission(user.user_id,body.account_id))
    check=_background_research_check(request,user,body.account_id)
    return await _durable_stream_cycle(user,body.account_id,g,check)


@router.post("/pcr/durable-stream-job")
async def pcr_stream_job_start(body:PcrAutomaticStart,request:Request,user:UserContext=Depends(get_current_user)):
    from app.services import pcr_stream_pipeline as pipeline,pcr_stream_job as jobs
    owned(user,body.account_id)
    account_id=body.account_id
    g=safe(lambda:pipeline.permission(user.user_id,account_id))
    check=_background_research_check(request,user,account_id)
    async def cycle():
        return await _durable_stream_cycle(user,account_id,g,check)
    try:
        safe(lambda:jobs.check_idle(user.user_id))
        if "repeat" not in g:
            raise store.ResearchError("Explicit repeat authorization required")
        await pipeline.preflight(user.user_id,account_id,g,cycles=g["repeat"]["cycles"],
                                 check=check,write_check=check.write_guard)
        return await jobs.start(user.user_id,account_id,g,cycle,check,_stream_session_allowed)
    except store.ResearchUnavailable as exc:
        raise HTTPException(503,str(exc)) from None
    except store.ResearchError as exc:
        raise HTTPException(422,str(exc)) from None


@router.get("/pcr/scalp-capture-progress")
async def pcr_scalp_capture_progress(request:Request,account_id:str=Query(min_length=1,max_length=128),
                                     user:UserContext=Depends(get_current_user)):
    from app.services import pcr_stream_pipeline as pipeline,pcr_scalp_progress as progress
    owned(user,account_id)
    check=_background_research_check(request,user,account_id)
    g=safe(lambda:pipeline.permission(user.user_id,account_id))
    try:
        return await progress.current(user.user_id,account_id,policy=g,check=check,
                                      allowed=_stream_session_allowed)
    except store.ResearchError as exc:
        raise HTTPException(422,str(exc)) from None


@router.get("/pcr/durable-stream-job")
async def pcr_stream_job_status(account_id:str=Query(min_length=1,max_length=128),user:UserContext=Depends(get_current_user)):
    from app.services import pcr_stream_job as jobs
    owned(user,account_id)
    active=accounts.get_active(user.user_id)
    if active is None or active.id!=account_id or active.connected is not True or active.is_paper is not False:
        raise HTTPException(409,"Connected active real research account required")
    return {"account_id":account_id,"job":safe(lambda:jobs.status(user.user_id,account_id))}


@router.post("/pcr/durable-stream-job-stop")
async def pcr_stream_job_stop(body:PcrAutomaticStop,user:UserContext=Depends(get_current_user)):
    from app.services import pcr_stream_job as jobs
    owned(user,body.account_id)
    return safe(lambda:jobs.stop(user.user_id,body.account_id,body.job_id))


class PcrUniverseStart(PcrAutomaticStart):
    scan_all: bool = False
    page_index: int = Field(default=0,ge=0,le=1023)
    expected_universe_id: str | None = Field(default=None,pattern=r"^[a-f0-9]{64}$")


@router.post("/pcr/universe-scan")
async def pcr_universe_scan_start(body:PcrUniverseStart,request:Request,user:UserContext=Depends(get_current_user)):
    from pydantic import ValidationError
    from app.services import pcr_universe_scan as universe,pcr_automatic_scan as scan
    from app.api.v1.endpoints.kite import _run
    from app.services.kite_engine.market_hours import is_market_open
    owned(user,body.account_id)
    g=safe(lambda:universe.permission(user.user_id,body.account_id))
    if body.scan_all and (g.get("allow_full_sweep") is not True or body.page_index!=0 or body.expected_universe_id is not None):
        raise HTTPException(422,"Full sweep requires explicit grant and fresh discovery")
    safe(lambda:scan.check_start(user.user_id))
    check=_background_research_check(request,user,body.account_id)
    await check()
    now=datetime.now(store.IST)
    if not all(is_market_open(now,exchange=venue,include_special=False) for venue in ("NFO","BFO")) or now.hour*60+now.minute>=930:
        raise HTTPException(422,"Regular Indian derivatives session required")
    lease=None
    try:
        lease=await run_in_threadpool(lambda:safe(lambda:store.begin_record(user.user_id,body.account_id)))
        async with asyncio.timeout(25):
            async def discover(client):
                try:
                    return await universe.acquire(client,g)
                except store.ResearchError as exc:
                    raise HTTPException(422,str(exc)) from None
            catalog=await _run(user,discover,expected_account_id=body.account_id)
        await check()
        if body.scan_all:
            raw,coverage=safe(lambda:universe.sweep(catalog,g))
        else:
            raw,coverage=safe(lambda:universe.page(catalog,g,body.page_index,body.expected_universe_id))
        try:
            plans=[PcrForegroundScan.model_validate(p) for p in raw]
        except ValidationError:
            raise HTTPException(422,"Operator universe assumptions do not match the continuation hypothesis") from None
        async def read(plan,identity):
            return await pcr_foreground_scan(plan.model_copy(update={"monitor_id":identity}),user)
        # Master acquisition consumed the shared lease. Wait the ordinary
        # acquisition interval before starting the first scope; no bypass.
        return safe(lambda:scan.start(user.user_id,body.account_id,g,plans,read,check,
            permission_check=universe.permission,universe_coverage=None if body.scan_all else coverage,
            sweep_coverage=coverage if body.scan_all else None,initial_delay=35,
            session_deadline_ms=_pcr_regular_scan_deadline(check)))
    except TimeoutError:
        raise HTTPException(503,"Broker universe discovery timed out; no automatic retry") from None
    finally:
        if lease is not None:
            try:
                await run_in_threadpool(lambda:store.cancel_record(user.user_id,body.account_id,lease))
            except store.ResearchUnavailable:
                pass


class PcrBoardRead(PcrAutomaticStart):
    exchanges: list[Literal["NFO","BFO"]] = Field(min_length=1,max_length=2)
    monitor_id: str | None = Field(default=None,pattern=r"^[a-f0-9]{32}$")


@router.get("/pcr/board-history")
def pcr_board_history(day: date, account_id: str = Query(min_length=1,max_length=128),
                      symbol: str = Query(default="",max_length=64),
                      index_page: int = Query(default=0,ge=0,le=3750),
                      stock_page: int = Query(default=0,ge=0,le=3750),
                      user: UserContext = Depends(get_current_user)):
    from app.services import pcr_board_history as history
    owned(user,account_id)
    return safe(lambda:history.read(user.user_id,account_id,day,symbol=symbol,
                                   index_page=index_page,stock_page=stock_page))


@router.post("/pcr/market-board")
async def pcr_market_board(body:PcrBoardRead,request:Request,user:UserContext=Depends(get_current_user)):
    check = _background_research_check(request,user,body.account_id)
    return await _board_sample(body,user,check,request.is_disconnected)


async def _board_sample(body, user, session_check, disconnected):
    from app.services import pcr_market_board as board, pcr_foreground_monitor as monitor
    from app.services.pcr_provider import Scope as ProviderScope, KiteResearchProvider
    from app.api.v1.endpoints.kite import _run
    from pydantic import ValidationError
    account=body.account_id
    owner=user.user_id
    owned(user,account)
    grant=safe(lambda:board.permission(owner,account))
    params=grant["assumptions"]
    stop=params.get("planning_stop_rupees")
    if stop is not None and (type(stop) not in (float,int) or
            type(params["cost_rupees"]) not in (float,int) or type(params["loss_budget"]) not in (float,int)
            or not params["cost_rupees"]<stop<=params["loss_budget"]):
        raise HTTPException(422,"Reviewed stop must exceed costs and fit the loss budget.")
    venues=tuple(sorted(set(body.exchanges)))
    scope=ProviderScope("kite",owner,account)

    async def check(bound):
        await session_check()
        if bound!=scope or safe(lambda:board.permission(owner,account))!=grant:
            raise HTTPException(403,"Research permissions changed")
        if await disconnected():
            raise HTTPException(409,"Board closed")
        if not all(board.allowed(int(time.time()*1000),v) for v in venues):
            raise HTTPException(409,"Regular verified derivatives session required")

    await check(scope)
    key=("market-board",venues,grant)
    identity,s=safe(lambda:monitor.begin(owner,account,key,body.monitor_id))
    if body.monitor_id is None:
        asyncio.get_running_loop().call_later(monitor.TTL_MS/1000,monitor.close,owner,account,identity)
    complete=False
    lease=None
    try:
        lease=await run_in_threadpool(lambda:safe(lambda:store.begin_record(owner,account,True)))
        await check(scope)
        cycle=s.cycles+1
        def board_plans(basket):
            plans={}
            for item in basket["items"]:
                r=item["row"]
                plans[r["exchange"],r["underlying"]]=PcrForegroundScan(
                    **grant["assumptions"],account_id=account,underlying=r["underlying"],
                    exchange=r["exchange"],expiry=r["expiry"],expiry_ms=r["expiry_ms"])
            return plans

        if cycle==3 and s.frames:
            s.frames[0]["_plans"]=board_plans(s.frames[0])

        async def read(client):
            if s.frames and s.frames[0]["date"]!=datetime.now(store.IST).date().isoformat():
                raise HTTPException(409,"Market date changed. Restart the scan.")
            reader=KiteResearchProvider(scope,client,check)
            if getattr(session_check,"observe",None) and "board_history" in grant:
                from app.services import pcr_hits
                try:
                    changed = await pcr_hits.observe(reader,owner,account,venues,session_check.write_guard,
                                                     s.frames[0] if s.frames else None)
                    if changed:
                        session_check.exits_changed()
                except Exception as exc:
                    import logging
                    logging.getLogger(__name__).warning("PCR exit sampling unavailable (%s)",type(exc).__name__)
                    await check(scope)
            return await board.acquire(reader,venues,s.frames[0] if s.frames else None)
        async with asyncio.timeout(65):
            basket=await _run(user,read,expected_account_id=account)
            await check(scope)
            plans=basket.pop("_plans",None) or board_plans(basket)
            now=int(time.time()*1000)
            rows=await run_in_threadpool(board.results,basket,plans,cycle,now)
            await check(scope)
            if int(time.time()*1000)-now>5000:
                raise HTTPException(409,"Evaluation exceeded the freshness window.")
            if cycle==3 and getattr(session_check,"observe",None):
                session_check.observe(basket)
            safe(lambda:monitor.finish(identity,s,basket,terminal=cycle==3))
            complete=True
            batch = dict(account_id=account,monitor_id=identity,cycle=cycle,rows=rows,
                excluded=basket["excluded"],universe_id=basket["universe_id"],evaluated_ms=now,
                qualified=False,live_entry_authorized=False,retention="transient_memory_only")
        if cycle == 3 and "board_history" in grant:
            from app.services import pcr_board_history as history
            try:
                batch["history_saved"] = await run_in_threadpool(
                    history.save, owner, account, grant, getattr(session_check,"write_guard",None), rows,
                    history.observations(basket))
            except store.ResearchError:
                batch["history_error"] = "History save failed. This scan may be missing from saved signals."
            await check(scope)
        return batch
    except TimeoutError:
        raise HTTPException(503,"Kite batch timed out. No partial results published.") from None
    except (ValidationError,store.ResearchError):
        raise HTTPException(422,"Check the approved research assumptions and current Kite listings.") from None
    finally:
        if not complete:
            monitor.close(owner,account,identity)
        if lease is not None:
            await run_in_threadpool(lambda:store.cancel_record(owner,account,lease,True))


class BoardSchedule(PcrAutomaticStart):
    exchanges: list[Literal["NFO", "BFO"]] = Field(max_length=2)
    action: Literal["watch", "heartbeat", "pause", "resume"] = "watch"


_board_pauses = {}


def _board_failure(exc):
    code = getattr(exc, "status_code", None)
    return {
        401: "Reconnect Zerodha Kite.",
        403: "Check your signed-in session and research permissions.",
        409: "Session, observation window or broker connection changed.",
        422: "Check current contracts, permissions or another active monitor.",
        429: "Broker or research scan busy.",
        503: "Kite data or research storage temporarily unavailable.",
    }.get(code, "Market read failed. No partial signals published.")


async def _scheduled_board_sweep(lane, user, account, venues, grant, session, generation):
    from app.services import pcr_foreground_monitor as monitor, pcr_market_board as board
    from app.services.pcr_scan_schedule import INTERVAL_SECONDS
    owner = user.user_id
    body = PcrBoardRead(account_id=account, exchanges=list(venues))

    async def guard():
        await (lane.authorize or session)()
        active = accounts.get_active(owner)
        if (not lane.active() or active is None or accounts._client_identity(active) != generation
                or safe(lambda: board.permission(owner, account)) != grant):
            raise HTTPException(403, "Scheduled research authorization changed")

    def write_guard(conn):
        if not lane.active():
            raise store.ResearchError("Schedule stopped")
        (lane.authorize or session).write_guard(conn)

    guard.write_guard = write_guard
    if getattr(lane,"rotation",None):
        guard.observe = lane.rotation.observe
        def exits_changed():
            lane.rotation.revision += 1
        guard.exits_changed = exits_changed

    async def disconnected():
        return not lane.active()

    try:
        for cycle in (1, 2, 3):
            if cycle > 1 and not await lane.wait(INTERVAL_SECONDS):
                return None
            await guard()
            batch = await _board_sample(body, user, guard, disconnected)
            body.monitor_id = batch["monitor_id"]
            if batch["cycle"] != cycle:
                raise HTTPException(409, "Unexpected sample sequence")
            lane.progress = cycle
            lane.total = len(batch["rows"])
            if cycle == 3:
                return batch
            del batch
    finally:
        if body.monitor_id:
            monitor.close(owner, account, body.monitor_id)


@router.post("/pcr/market-schedule")
async def pcr_market_schedule(body: BoardSchedule, request: Request,
                              user: UserContext = Depends(get_current_user)):
    """Renew a transient read-only lane. No request or bearer token enters the job."""
    from app.services import pcr_market_board as board, pcr_automatic_scan as automatic
    from app.services.scan_scheduler import scheduler
    owner, account = user.user_id, body.account_id
    owned(user, account)
    key = ("kite", owner, account, "extended-pcr")
    session = _background_research_check(request, user, account)
    await session()
    now = int(time.time() * 1000)
    venues = tuple(sorted(set(body.exchanges)))
    grant = safe(lambda: board.permission(owner, account))
    if grant.get("auto_board") is not True:
        raise HTTPException(403, "Automatic board access is not enabled")
    result = dict(account_id=account, live_entry_authorized=False, qualified=False,
                  retention="transient_memory_only", progress=0, total=0, completed=0,
                  latest=None, reason=None, retry_seconds=0)
    day = datetime.now(store.IST).date()
    if body.action == "pause":
        _board_pauses[key] = day
        scheduler.stop(key)
    if body.action == "resume" or _board_pauses.get(key) != day:
        _board_pauses.pop(key, None)
    if key in _board_pauses:
        return dict(result, state="paused")
    if not venues or not all(board.allowed(now, v) for v in venues):
        scheduler.stop(key)
        return dict(result, state="closed")
    active = accounts.get_active(owner)
    if active is None or active.id != account:
        raise HTTPException(403, "Active account changed")
    generation = accounts._client_identity(active)
    from app.services import pcr_mode_rotation as modes
    enabled=modes.enrollment(owner,account)
    existing=getattr(scheduler.lanes.get(key),"rotation",None)
    if automatic.running(owner) and not (existing and existing.current):
        scheduler.stop(key)
        return dict(result, state="busy")
    close=datetime.fromtimestamp(now/1000,store.IST).replace(hour=15,minute=30,second=0,microsecond=0)
    limit=int(close.timestamp()*1000) if enabled else now+180000
    lease = (min(limit,session.session_expires_ms,grant["valid_until_ms"])-now)/1000
    if lease<=0:
        raise HTTPException(403,"Refresh your session")

    async def sweep(lane):
        if not hasattr(lane,"rotation"):
            lane.rotation = modes.Rotation()
        rotation = lane.rotation
        if "BTST" in enabled and venues:
            from app.services import pcr_btst_public
            pcr_btst_public.refresh()
        batch = await _scheduled_board_sweep(lane,user,account,venues,grant,session,generation)
        if not batch or not enabled or not lane.active():
            return batch
        lane.latest = batch
        try:
            choice = rotation.choose(owner,account,venues,int(time.time()*1000),PcrForegroundScan.model_validate)
        except (ValueError,store.ResearchError,KeyError,TypeError):
            rotation.states.update(dict.fromkeys(enabled,"incomplete"))
            return batch
        if not choice:
            return batch
        try:
            # Last board read holds the same account-wide paced recorder slot.
            status=await run_in_threadpool(store.recording_status,owner,account)
            delay=((status["next_allowed_ms"] or 0)-int(time.time()*1000))/1000
            if delay>0 and not await lane.wait(delay+.05):
                return batch
            choice=rotation.choose(owner,account,venues,int(time.time()*1000),PcrForegroundScan.model_validate)
            if not choice:
                return batch
        except (ValueError,store.ResearchError,store.ResearchUnavailable,KeyError,TypeError):
            rotation.states.update(dict.fromkeys(enabled,"incomplete"))
            return batch
        mode = choice[1]

        def allowed():
            active = accounts.get_active(owner)
            if (not lane.active() or active is None or active.id!=account
                    or accounts._client_identity(active)!=generation
                    or board.permission(owner,account)!=grant
                    or mode not in modes.enrollment(owner,account)
                    or not all(board.allowed(int(time.time()*1000),v) for v in venues)):
                raise store.ResearchError("Scheduled research session changed")

        async def check():
            await (lane.authorize or session)()
            allowed()

        def write_guard(conn):
            (lane.authorize or session).write_guard(conn)
            allowed()

        check.write_guard = write_guard

        async def read(plan,identity):
            try:
                reply=await _foreground_scan(plan.model_copy(update={"monitor_id":identity}),user,scheduled=True)
            except HTTPException as exc:
                modes.log.warning("Extended PCR %s acquisition failed http=%s",plan.mode,exc.status_code)
                raise
            if reply["observations"]==3:
                result=reply["result"]
                checks=(result.get("decision") or {}).get("checks",{})
                modes.log.info("Extended PCR %s evaluated=%s failed=%s",plan.mode,result["status"],
                               ",".join(k for k,v in checks.items() if not v) or "none_reported")
            return reply

        async def capture(eligible,check):
            from app.services import pcr_transient_scalp as scalp
            permission = scalp.permission(owner,account,scalp.now_ms()+45000)
            contract = eligible[rotation.cursor % len(eligible)]
            rotation.cursor += 1
            name,expiry,symbol,_,_,lot = contract
            a=grant["assumptions"]
            # Freeze a hypothetical exit before observing any streaming ticks.
            target=max(1.,a["target_rupees"]/(a["lots"]*lot))
            body=PcrTransientScalp(account_id=account,underlying=name,exchange="NFO",expiry=expiry,
                symbol=symbol,duration_ms=15000,lots=a["lots"],round_trip_cost=a["cost_rupees"],
                target_points=target,loss_budget=a["loss_budget"],max_spread_points=a["max_spread_points"],
                scenario_exit_price=target,  # refreshed under the recorder lease
                max_source_lag_ms=3000,max_gap_ms=3000,min_entry_delay_ms=1000,max_entry_delay_ms=3000,
                min_bid_velocity=.05,min_bid_acceleration=0.,stop_points=1.,max_hold_ms=5000,
                exit_mode="fixed_target",trail_activation_points=target,trail_distance_points=.5,structure_exit=True)
            result=await _capture_scalp(body,user,(contract,check))
            await check()
            if result["status"]=="candidate":
                await run_in_threadpool(modes.save_scalp,owner,account,contract,result,write_guard,permission)
                return True
            diagnostics=result.get("decision") or {}
            failed=[k for k,v in diagnostics.get("checks",{}).items() if not v]
            modes.log.info("Extended PCR Scalp samples=%d failed=%s",result["option_observations"],
                           ",".join(failed) or "alignment_or_book")
            if result["option_observations"]<3:
                raise modes.StreamGap("Insufficient stream observations")
            return False

        await rotation.run(choice,owner=owner,account=account,lane=lane,check=check,read=read,
            capture=capture,deadline=_pcr_regular_scan_deadline(lane.authorize or session))
        return batch

    scope = (venues, day, generation, session.session_version, user.role, grant, enabled)
    lane = scheduler.ensure(key, scope, sweep, lease=lease, interval=35, describe=_board_failure, authorize=session)
    if not lane:
        return dict(result, state="busy")
    result.update(state="running", progress=lane.progress, total=lane.total, completed=lane.completed,
                  reason=lane.reason, retry_seconds=max(0, int(lane.retry_at-time.monotonic()+.99)))
    latest = lane.latest
    if (body.action != "heartbeat" and latest is not None
            and 0 <= now - latest["evaluated_ms"] < 300000):
        result["latest"] = latest
    return result
