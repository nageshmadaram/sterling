"""Capture real Kite observations and replay the exact Unified research session.

No order endpoints. Capture requires explicit data authorization, an isolated
research DB and explicit research limits. Replay never connects to a broker.
"""
import argparse
import asyncio
from datetime import datetime, time, date
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time as monotonic_time
from zoneinfo import ZoneInfo

from app.services.strategy_universe import discover, default_config, validate_config, selected_keys
from app.services.stepup_classification import validate_document, enrich
from app.services.stepup_unified_portfolio import Limits
from app.services.stepup_unified_session import UnifiedPaperSession
from app.services.stepup_unified_attribution import compare_replays
from app.services import stepup_unified_quote_gate
from app.services.kite_engine.market_hours import is_trading_day, session_phase
from app.core.exchange_calendar import special_session

IST=ZoneInfo("Asia/Kolkata")
VERSION="stepup-unified-observations-v4"
ORIGINAL_VERSION="stepup-unified-original-ticker-v1"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path,doc):
    with path.open("x",encoding="utf-8") as f:
        json.dump(doc,f,allow_nan=False,sort_keys=True,default=str)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()


def clock(s):
    dt=datetime.fromisoformat(s)
    if dt.tzinfo is None:
        raise ValueError("missing observation timezone")
    return dt.astimezone(IST)


def source_commit():
    root=Path(__file__).resolve().parents[2]
    def git(*args):
        return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
    if git("--no-optional-locks","status","--porcelain","--untracked-files=no"):
        raise ValueError("tracked research source checkout is dirty")
    return git("rev-parse","HEAD")


def capture_storage_guard(path,reserve,extra=0):
    """Fail before a managed capture writes to an absent or wrong card."""
    path=Path(path)
    marker=Path.home()/".config/sterling/storage-card.json"
    raw=os.environ.get("STERLING_CARD")
    if raw or marker.exists() or marker.is_symlink():
        if not raw or reserve<2*1024**3:
            raise ValueError("managed card workspace and reserve required")
        card=Path(raw)
        if not card.is_mount() or path.resolve()!=path or not path.is_relative_to(card):
            raise ValueError("capture path outside verified card")
    else:
        card=None
    ancestor=path
    while not ancestor.exists():
        ancestor=ancestor.parent
    if card is not None and (ancestor.stat().st_dev!=card.stat().st_dev
            or subprocess.check_output(["findmnt","-rn","-o","TARGET","-T",str(ancestor)],
                                       text=True).strip()!=str(card)):
        raise ValueError("capture mount mismatch")
    if shutil.disk_usage(ancestor).free<reserve+extra:
        raise ValueError("capture storage reserve insufficient")


def make_session(doc,master):
    if doc["schema"] not in (VERSION,ORIGINAL_VERSION) or doc["live_execution"] is not False:
        raise ValueError("wrong capture schema")
    day=date.fromisoformat(doc["day"])
    known=clock(doc["master_received"])
    if known.date()!=day:
        raise ValueError("master date mismatch")
    catalog=discover(master,[],day)
    if doc["classification"] is not None:
        catalog=enrich(catalog,validate_document(doc["classification"],known))
    config=validate_config(doc["config"])
    settings=doc["settings"]
    session=UnifiedPaperSession(doc["day"],catalog,master,selected_keys(catalog,config),
                config["segments"],Limits(**settings["limits"]),
                signal_source="original" if doc["schema"]==ORIGINAL_VERSION else "experimental",**settings["friction"])
    return session,catalog


async def capture(args):
    from app.services.exchanges.kite import accounts
    from scripts.stepup_capture_scope import select_account, account_scope
    if not args.authorized:
        raise ValueError("explicit permission for Kite market-data capture required")
    root=Path(os.environ["STERLING_STATE_ROOT"]).resolve()
    db=Path(os.environ["STERLING_DB_PATH"]).resolve()
    if not db.is_relative_to(root) or not db.is_file():
        raise ValueError("isolated research DB required")
    capture_storage_guard(root,args.minimum_free_bytes)
    capture_storage_guard(args.output.absolute(),args.minimum_free_bytes)
    end=clock(args.end)
    now=datetime.now(IST)
    if end.date()!=now.date() or not now<end or end.time()>time(15,30):
        raise ValueError("end must be today, later than now and no later than 15:30 IST")
    if not is_trading_day(now.date(),exchange="NSE") or special_session(now.date()) is not None:
        raise ValueError("regular verified equity session required")
    if not 15<=args.interval<=25:
        raise ValueError("capture interval must be 15–25 seconds for rolling evidence")
    commit=source_commit()
    settings=read(args.settings)
    from app.services import db as research_db, strategy_universe_config as saved_config
    # Initialize only the already-validated isolated database copy; no live
    # database is opened by the collector. Confirm the resolved module path.
    if Path(research_db._DB_PATH).resolve()!=db or not research_db.init():
        raise ValueError("isolated research database initialization failed")
    accounts.bootstrap()
    account=select_account(accounts.live_accounts(),args.account_scope)
    scope_key=saved_config.config_key(account.user_id,str(account.id))
    config=validate_config(read(args.universe_config)) if args.universe_config else saved_config.load_config(scope_key)
    if args.classification:
        classification=validate_document(read(args.classification),now)
        classification_issue=None
    else:
        classification,classification_issue=saved_config.load_classification(scope_key,now)
    if classification is not None and clock(classification["valid_until"])<end:
        raise ValueError("classification expires before capture end")
    client=await accounts.acquire_client(account)
    output=args.output.resolve()
    ticker=None
    try:
        master,_,_=await client.get_strategy_instrument_catalog()
        # Serialize once; replay reconstructs from precisely the persisted master.
        master=json.loads(json.dumps(master,default=str,allow_nan=False))
        master_received=datetime.now(IST)
        manifest={"schema":ORIGINAL_VERSION if args.signal_source=="original" else VERSION,"day":now.date().isoformat(),
                  "master_received":master_received.isoformat(),"account_scope":account_scope(account),
                  "config":config,"classification":classification,"settings":settings,
                  "config_origin":"operator_override" if args.universe_config else "isolated_account_snapshot",
                  "classification_origin":"operator_override" if args.classification else "isolated_account_snapshot",
                  "classification_issue":classification_issue,
                  "source_commit":commit,"scheduled_end":end.isoformat(),"interval_seconds":args.interval,
                  "option_coverage_policy":"both sides at current near-ATM for every fresh dynamic candidate plus held and pending",
                  "source":"authenticated Kite instrument and quote observations",
                  "live_execution":False}
        session,catalog=make_session(manifest,master)
        if not session.plan["candidates"]:
            raise ValueError("no broker-derived candidates")
        capture_storage_guard(output,args.minimum_free_bytes,len(json.dumps(master,default=str,allow_nan=False).encode())+1024*1024)
        output.mkdir(parents=True,mode=0o700,exist_ok=False)
        write(output/"master.json",master)
        capture_storage_guard(output,args.minimum_free_bytes,1024*1024)
        manifest["master_sha256"]=digest(output/"master.json")
        write(output/"manifest.json",manifest)
        previous_request=-1e9
        tick_buffer=[]
        tick_overflow=False
        tick_gap=False
        tick_ever_connected=False
        if session.original is not None:
            from app.services.exchanges.kite.ticker import KiteTicker
            tokens=set(session.original.token_to_key)
            if not tokens:
                raise ValueError("no supported original ladder instruments")
            if len(tokens)>3000:
                raise ValueError("original ticker capture exceeds configured socket capacity")
            opening_deadline=datetime.combine(now.date(),time(9,15),tzinfo=IST)
            if datetime.now(IST)>=opening_deadline:
                raise ValueError("original ticker capture requires pre-open enrollment")
            subscribed=asyncio.Event()
            async def on_ticks(ticks):
                nonlocal tick_overflow
                stamp=monotonic_time.time_ns()//1_000_000
                if not time(9,15)<=datetime.fromtimestamp(stamp/1000,IST).time()<time(15,30):
                    return
                for tick in ticks:
                    token=tick.get("instrument_token")
                    if token not in tokens:
                        continue
                    if len(tick_buffer)>=100000:
                        tick_overflow=True
                        return
                    ohlc=tick.get("ohlc")
                    tick_buffer.append({"token":token,"received_ms":stamp,
                        "tick":{k:tick.get(k) for k in ("last_price","last_trade_time","exchange_timestamp","timestamp")},
                        "opening":ohlc.get("open") if isinstance(ohlc,dict) else None})
            async def on_status(status):
                nonlocal tick_gap,tick_ever_connected
                if status.get("connected") is True:
                    tick_ever_connected=True
                    # Subscription frames sent, not exchange acknowledgment.
                    subscribed.set()
                else:
                    subscribed.clear()
                    if tick_ever_connected and datetime.now(IST)>=opening_deadline:
                        tick_gap=True
            ticker=KiteTicker(account.api_key,account.access_token,on_ticks=on_ticks,on_status=on_status)
            await ticker.subscribe(sorted(tokens),mode="full")
            await ticker.start()
            remaining=(opening_deadline-datetime.now(IST)).total_seconds()
            if remaining<=0:
                raise ValueError("original ticker enrollment missed pre-open deadline")
            try:
                await asyncio.wait_for(subscribed.wait(),timeout=min(45.,remaining))
            except asyncio.TimeoutError:
                raise ValueError("original ticker subscription frames not sent before pre-open readiness deadline") from None
            if not subscribed.is_set() or not ticker.connected or datetime.now(IST)>=opening_deadline:
                raise ValueError("original ticker not ready before market open")
            ready_at=datetime.now(IST)
            if ready_at>=opening_deadline or set(ticker.status().get("subscribed",[]))!=tokens:
                raise ValueError("opening readiness deadline or local subscription mismatch")
            capture_storage_guard(output,args.minimum_free_bytes,1024*1024)
            write(output/"opening-readiness.json",{
                "schema":"stepup-unified-opening-readiness-v1","day":now.date().isoformat(),
                "source_commit":commit,"manifest_sha256":digest(output/"manifest.json"),
                "observed_at":ready_at.isoformat(),"eligible_candidates":len(session.plan["candidates"]),
                "ticker_supported":len(tokens),"subscription_requested_tokens":len(tokens),
                "subscription_frames_sent":True,
                "broker_acknowledgment_verified":False,"live_execution":False})
            print("ORIGINAL_TICKER_SUBSCRIBE_SENT_BEFORE_OPEN=TRUE", "ELIGIBLE="+str(len(session.plan["candidates"])), "TOKENS_SENT="+str(len(tokens)),flush=True)

        def take_ticks(receipt):
            nonlocal tick_gap
            if ticker is None:
                return {}
            if tick_overflow:
                raise ValueError("ticker capture buffer overflow; capture incomplete")
            # No await between receipt and buffer drain; only events already observed.
            boundary=int(receipt.timestamp()*1000)
            events=[e for e in tick_buffer if e["received_ms"]<=boundary]
            tick_buffer[:]=[e for e in tick_buffer if e["received_ms"]>boundary]
            connected=bool(ticker.connected) and not tick_gap
            tick_gap=False
            return {"ticker_events":events,"ticker_connected":connected}

        async def batches(keys):
            nonlocal previous_request
            if not keys:
                t=datetime.now(IST)
                return {},t,t,[]
            started=None
            quotes={}
            evidence=[]
            for i in range(0,len(keys),500):
                await asyncio.sleep(max(0,1.1-(monotonic_time.monotonic()-previous_request)))
                chunk=keys[i:i+500]
                before=datetime.now(IST)
                if started is None:
                    started=before
                previous_request=monotonic_time.monotonic()
                try:
                    result=await stepup_unified_quote_gate.quote(client,account_scope(account),chunk)
                    if not isinstance(result,dict):
                        raise ValueError("invalid quote mapping")
                    error=None
                except Exception as exc:
                    if type(exc).__name__ in ("KiteTokenError","KitePermissionError","TokenException","PermissionException"):
                        raise
                    result={}
                    message=str(exc)
                    error=message if message.startswith("STEPUP_") and len(message)<100 else type(exc).__name__
                after=datetime.now(IST)
                quotes.update({k:result[k] for k in chunk if k in result})
                evidence.append({"started":before.isoformat(),"received":after.isoformat(),
                                 "requested":len(chunk),"returned":len(result),"error":error})
            return quotes,started,after,evidence

        with (output/"frames.jsonl").open("x",encoding="utf-8") as log:
            while datetime.now(IST)<end:
                now=datetime.now(IST)
                if session_phase(now,exchange="NSE")!="continuous":
                    await asyncio.sleep(min(10,max(0,(end-now).total_seconds())))
                    continue
                capture_storage_guard(output,args.minimum_free_bytes)
                tic=monotonic_time.monotonic()
                keys=session.plan["scan_keys"]
                qmap={k:catalog[k]["quote_key"] for k in keys}
                raw,u_start,u_receipt,u_batches=await batches(sorted(set(qmap.values())))
                if u_receipt.time()>=time(15,30) or u_receipt>=end:
                    break
                # Do not treat excessively skewed multi-batch data as one
                # synchronous underlying observation; preserve the raw data.
                raw_by_key={k:raw.get(v) for k,v in qmap.items()}
                usable=(u_receipt-u_start).total_seconds()<=10
                underlying_ticks=take_ticks(u_receipt)
                requested=session.observe_underlyings(raw_by_key if usable else {},u_receipt,**underlying_ticks)
                options,o_start,o_receipt,o_batches=await batches(requested)
                option_ticks=take_ticks(o_receipt)
                # Record the final response even if it crosses session close;
                # the paper engine refuses new fills outside its session.
                record={"sequence":session.frames+1,"underlying_started":u_start.isoformat(),
                        "underlying_received":u_receipt.isoformat(),"underlying_batches":u_batches,
                        "underlying_usable":usable,"underlyings":raw_by_key,
                        "option_started":o_start.isoformat(),"option_received":o_receipt.isoformat(),
                        "option_batches":o_batches,"requested_options":requested,"options":options}
                if session.original is not None:
                    record.update(underlying_ticker=underlying_ticks,option_ticker=option_ticks)
                encoded=json.dumps(record,default=str,allow_nan=False)+"\n"
                # Preserve the reserve before committing a possibly large tick
                # frame. No silent truncation or deletion of prior evidence.
                capture_storage_guard(output,args.minimum_free_bytes,len(encoded.encode("utf-8")))
                log.write(encoded)
                log.flush()
                os.fsync(log.fileno())
                session.receive_options(options,o_start,o_receipt,**option_ticks)
                remaining=min(args.interval-(monotonic_time.monotonic()-tic),
                              (end-datetime.now(IST)).total_seconds())
                if remaining>0:
                    await asyncio.sleep(remaining)
            os.fsync(log.fileno())
        if source_commit()!=commit:
            raise ValueError("research source changed during capture")
        result=session.finish()
        result["capture_completed"]=True
        result["manifest_sha256"]=digest(output/"manifest.json")
        result["frames_sha256"]=digest(output/"frames.jsonl")
        capture_storage_guard(output,args.minimum_free_bytes,len(json.dumps(result,default=str,allow_nan=False).encode())+1024)
        write(output/"report.json",result)
        print(json.dumps({"frames":session.frames,"missing_required_option_quotes":session.missing_option_keys,
                          "report":str(output/"report.json"),"live_execution":False}))
    finally:
        try:
            if ticker is not None:
                await ticker.stop()
        finally:
            await accounts.release_client(str(account.id))


def reproduce(source, *, completed, alternative_settings=None, qualification_sink=None, comparison=None):
    manifest=read(source/"manifest.json")
    master_path=source/"master.json"
    frames=source/"frames.jsonl"
    manifest_hash=digest(source/"manifest.json")
    before=digest(frames)
    if source_commit()!=manifest["source_commit"]:
        raise ValueError("replay requires original clean source commit")
    if digest(master_path)!=manifest["master_sha256"]:
        raise ValueError("capture instrument master fingerprint mismatch")
    alternate=alternative_settings is not None
    if comparison is not None and (alternate or manifest["schema"]!=ORIGINAL_VERSION):
        raise ValueError("matched comparison requires exact original source")
    session,_=make_session({**manifest,"settings":alternative_settings} if alternate else manifest,read(master_path))
    unavailable_alternate_requests=0
    known=clock(manifest["master_received"])
    with frames.open(encoding="utf-8") as log:
        for i,line in enumerate(log,1):
            # Never salvage a half-written JSON object or invent a frame.
            if not line.endswith("\n"):
                raise ValueError("truncated frame; preserve original capture")
            rec=json.loads(line)
            if rec["sequence"]!=i:
                raise ValueError("capture sequence mismatch")
            u_start,u_receipt=clock(rec["underlying_started"]),clock(rec["underlying_received"])
            o_start,o_receipt=clock(rec["option_started"]),clock(rec["option_received"])
            if not known<=u_start<=u_receipt<=o_start<=o_receipt:
                raise ValueError("capture clock mismatch")
            usable=(u_receipt-u_start).total_seconds()<=10
            if rec["underlying_usable"] is not usable:
                raise ValueError("capture usability mismatch")
            underlying_ticks=rec["underlying_ticker"] if session.original is not None else {}
            option_ticks=rec["option_ticker"] if session.original is not None else {}
            comparison_arg={"comparison":comparison} if comparison is not None else {}
            requested=session.observe_underlyings(rec["underlyings"] if usable else {},u_receipt,**underlying_ticks,**comparison_arg)
            if qualification_sink is not None:
                qualification_sink(session,u_receipt)
            recorded=rec["requested_options"]
            if not alternate and requested!=recorded:
                raise ValueError("recorded contract requests differ from frozen replay")
            if not isinstance(recorded,list) or len(recorded)!=len(set(recorded)):
                raise ValueError("invalid recorded contract request identity")
            unavailable_alternate_requests+=len(set(requested)-set(recorded))
            # Only recorded/requested quotes can support a paper fill.
            quotes={k:v for k,v in rec["options"].items() if k in recorded}
            session.receive_options(quotes,o_start,o_receipt,**option_ticks,**comparison_arg)
    if (digest(frames)!=before or digest(source/"manifest.json")!=manifest_hash
            or digest(master_path)!=manifest["master_sha256"] or source_commit()!=manifest["source_commit"]):
        raise ValueError("capture or source changed during replay")
    result=session.finish()
    result["capture_completed"]=completed
    result["frames_sha256"]=before
    result["manifest_sha256"]=manifest_hash
    if alternate:
        result["alternative_settings"]=alternative_settings
        result["unobserved_alternative_contract_requests"]=unavailable_alternate_requests
        result["alternative_replay_only"]=True
    return result


def replay(args):
    source=args.capture.resolve()
    capture_report=read(source/"report.json")
    if capture_report.get("capture_completed") is not True:
        raise ValueError("completed capture report required")
    result=reproduce(source,completed=True)
    if result!=capture_report:
        raise ValueError("replay does not reproduce frozen capture report")
    write(args.output,result)
    print(json.dumps({"replay":"REPRODUCED","frames":result["frames"],
                      "live_execution":False,"promotion_eligible":False}))


def recover(args):
    source=args.capture.resolve()
    if (source/"report.json").exists():
        raise ValueError("completed report exists; use exact replay instead")
    result=reproduce(source,completed=False)
    # A recovered report is not a completed session, and is deliberately
    # ineligible for the normal publication path.
    result["recovery_only"]=True
    write(args.output,result)
    print(json.dumps({"recovery":"PARTIAL_ONLY","frames":result["frames"],
                      "live_execution":False,"promotion_eligible":False}))


def sensitivity(args):
    source=args.capture.resolve()
    original=read(source/"report.json")
    if original.get("capture_completed") is not True or reproduce(source,completed=True)!=original:
        raise ValueError("original capture must reproduce before alternative replay")
    manifest=read(source/"manifest.json")
    if args.command=="rank-compare":
        if manifest["schema"]!=ORIGINAL_VERSION:
            raise ValueError("rank comparison requires original-source capture")
        baseline=manifest["settings"]
        if baseline["friction"].get("unified_rank_limit",5)!=5:
            raise ValueError("rank comparison requires a top-five baseline")
        settings={**baseline,"friction":{**baseline["friction"],"unified_rank_limit":"all"}}
    else:
        settings=read(args.settings)
    if digest(source/"manifest.json")!=original["manifest_sha256"]:
        raise ValueError("manifest changed before sensitivity")
    alternative=reproduce(source,completed=True,alternative_settings=settings)
    # The gap calculation uses the same pinned tape, not a reconstructed series.
    max_gap=0.
    prior=None
    with (source/"frames.jsonl").open(encoding="utf-8") as log:
        for line in log:
            stamp=clock(json.loads(line)["underlying_received"])
            if prior is not None:
                max_gap=max(max_gap,(stamp-prior).total_seconds())
            prior=stamp
    if (digest(source/"frames.jsonl")!=original["frames_sha256"]
            or digest(source/"manifest.json")!=original["manifest_sha256"]
            or read(source/"report.json")!=original):
        raise ValueError("capture changed during matched opportunity comparison")
    alternative["matched_opportunity_analysis"]=compare_replays(original,alternative,manifest["settings"],settings,
        max_gap_seconds=max_gap,classification_available=manifest["classification"] is not None)
    alternative["original_report_sha256"]=digest(source/"report.json")
    alternative["qualification"]="Alternative paper settings on recorded quotes only; absent contracts remain missing. Not independent out-of-sample proof."
    reserve=getattr(args,"minimum_free_bytes",None)
    if reserve is None:
        write(args.output,alternative)
    else:
        if type(reserve) is not int or reserve<=0:
            raise ValueError("positive comparison storage reserve required")
        payload=(json.dumps(alternative,allow_nan=False,sort_keys=True,default=str)+"\n").encode("utf-8")
        if shutil.disk_usage(args.output.parent).free<reserve+len(payload):
            raise ValueError("insufficient comparison storage reserve")
        # Exclusive output; never replace an existing comparison or capture.
        with args.output.open("xb") as out:
            out.write(payload)
            out.flush()
            os.fsync(out.fileno())
    print(json.dumps({"alternative_replay":"COMPLETE","frames":alternative["frames"],
                      "unobserved_contract_requests":alternative["unobserved_alternative_contract_requests"],
                      "live_execution":False,"promotion_eligible":False}))


def main():
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("STERLING_LIVE_EXECUTION=0 required")
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    c=sub.add_parser("capture")
    c.add_argument("--output",type=Path,required=True)
    c.add_argument("--settings",type=Path,required=True)
    c.add_argument("--classification",type=Path)
    c.add_argument("--universe-config",type=Path)
    c.add_argument("--account-scope")
    c.add_argument("--end",required=True)
    c.add_argument("--interval",type=int,default=15)
    c.add_argument("--minimum-free-bytes",type=int,required=True)
    c.add_argument("--authorized",action="store_true")
    c.add_argument("--signal-source",choices=("original","experimental"),default="original")
    r=sub.add_parser("replay")
    r.add_argument("--capture",type=Path,required=True)
    r.add_argument("--output",type=Path,required=True)
    partial=sub.add_parser("recover")
    partial.add_argument("--capture",type=Path,required=True)
    partial.add_argument("--output",type=Path,required=True)
    alt=sub.add_parser("sensitivity")
    alt.add_argument("--capture",type=Path,required=True)
    alt.add_argument("--settings",type=Path,required=True)
    alt.add_argument("--output",type=Path,required=True)
    rank=sub.add_parser("rank-compare",help="Compare top five vs every ranked Unified candidate using the same frozen capture")
    rank.add_argument("--capture",type=Path,required=True)
    rank.add_argument("--output",type=Path,required=True)
    rank.add_argument("--minimum-free-bytes",type=int)
    args=p.parse_args()
    if args.command=="capture":
        if args.minimum_free_bytes<=0:
            p.error("positive storage reserve required")
        asyncio.run(capture(args))
    elif args.command=="replay":
        replay(args)
    elif args.command=="recover":
        recover(args)
    else:
        sensitivity(args)


if __name__=="__main__":
    main()
