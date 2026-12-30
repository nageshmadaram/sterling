"""Account-scoped equity breadth research scanner, no order execution."""
from app.services.scan_scheduler import scheduler as scan_scheduler
import asyncio
from collections import Counter
import logging
from datetime import datetime, date
import time
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from app.services import strategy_universe_config as universe, stepup_signals, stepup_classification, stepup_unified_quote_gate
from app.services.stepup_tape import scope_digest
from app.services.strategy_universe import selected_keys, fingerprint
from app.services.stepup_dynamic_book import DynamicSnapshotBook, ms, clock
from app.services.stepup_market_breadth import scanner_plan, sector_plan, summarize_breadth, Regime, gate_watches, sector_watches
from app.services.kite_engine.market_hours import session_phase, is_trading_day
from app.core.exchange_calendar import special_session
from app.core.runtime_identity import running_sha
from app.services.stepup_unified import evaluate as evaluate_unified
from app.services import stepup_next_dynamic_ticker as ticker_book
from app.services import stepup_next_observed_history as observed_history
from app.services.stepup_next_qualification import select_original
from app.services.stepup_unified_options import select_contract, preview, index_master, MAX_QUOTE_AGE_MS
from app.services import stepup_unified_manual_signals as manual, stepup_unified_signal_history as signal_history

IST=ZoneInfo("Asia/Kolkata")
_states={}
_lock=asyncio.Lock()
INTERVAL=15
_log=logging.getLogger(__name__)



async def flush_manual_history(state,scope,day):
    """Persist actual emitted lifecycle events; retain unsaved events for retry."""
    retained=state.get("manual_unified")
    if retained is None:
        return True
    events=retained["lane"].events
    cursor=retained.get("history_cursor",0)
    if len(events)<=cursor:
        return True
    try:
        saved=await asyncio.to_thread(signal_history.save,scope,day,events[cursor:])
        state["adopted_history_status"]=saved
        if saved in ("SAVED","UNCHANGED","CAPACITY_REACHED","NO_ADOPTED_EVENTS"):
            retained["history_cursor"]=len(events)
            return True
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        state["adopted_history_status"]="HISTORY_WRITE_UNAVAILABLE"
    return False


async def retire_state(state):
    """Close a modeled lifecycle without inventing a market exit or fill."""
    retained=state.get("manual_unified")
    if retained is None:
        return True
    lane=retained["lane"]
    if not lane.finished:
        lane.finish()
    retained["blocked"]=True
    return await flush_manual_history(state,state["quote_scope"],state["identity"][0])


def core_observations(rows, catalog, audit, now, *, feed_blocked, market_open):
    """Expose actual fresh ladder transitions before the additional gates.

    Not PHP parity, a qualified watch, a contract selection or an option entry.
    Do not count the opening seed as a transition or resurrect invalid paths.
    """
    from math import isfinite
    if feed_blocked or not market_open or now.hour*60+now.minute>=900:
        return []
    reasons={r["key"]:r["unified"] for r in audit}
    out=[]
    for key,row in rows.items():
        if (key not in catalog or row.get("data_eligible") is not True
                or row.get("direction") not in ("BUY","SELL")
                or type(row.get("transitions")) is not int or row["transitions"]<=0
                or not row.get("trigger_time")):
            continue
        try:
            age=ms(now)-ms(clock(row["received_at"]))
            levels=[row[k] for k in ("ltp","entry","stop","target")]
            if not 0<=age<=10_000 or not all(type(v) in (int,float) and isfinite(v) and v>0 for v in levels):
                continue
        except (ValueError,TypeError,KeyError,OverflowError):
            continue
        decision=reasons.get(key,{})
        out.append({**{k:row.get(k) for k in ("direction","ltp","entry","stop","target",
                      "received_at","trigger_time","transitions","reward_risk")},
                    "key":key,"symbol":catalog[key]["symbol"],
                    "watch_side":"CE" if row["direction"]=="BUY" else "PE",
                    "stage":decision.get("stage"),"state":decision.get("state","UNAVAILABLE"),
                    "reason":decision.get("reason","Qualification evidence unavailable"),
                    "actionable":False,"live_execution":False})
    return sorted(out,key=lambda r:(r["trigger_time"],r["key"]),reverse=True)


async def scan(user, account_id, mode="unified", *, source="experimental", include_previews=True):
    if source not in ("experimental", "original"):
        raise HTTPException(422,"INVALID_SIGNAL_SOURCE")
    if mode not in ("market","sector","unified"):
        raise HTTPException(422,"INVALID_BREADTH_MODE")
    async with _lock:
        key,catalog,coverage,client,stamp=await universe.context(user,account_id)
        quote_scope=scope_digest(user.user_id,account_id)
        config=universe.load_config(key)
        now=datetime.now(IST)
        day=now.date().isoformat()
        doc,classification_issue=universe.load_classification(key,now)
        if doc:
            try:
                catalog=stepup_classification.enrich(catalog,doc)
            except ValueError:
                doc=None
                classification_issue="CLASSIFICATION_IDENTITY_CONFLICT"
        selected=selected_keys(catalog,config)
        plan=scanner_plan(catalog,selected,segments=config['segments'])
        sectors=sector_plan(catalog,plan)
        eligible=plan["scan_keys"]
        universe_id=fingerprint(catalog,set(eligible)|selected)
        identity=(day,stamp,universe_id,universe.revision(config),stepup_classification.digest(doc) if doc else None)
        for old_key in list(_states):
            if _states[old_key]["identity"][0]!=day:
                if await retire_state(_states[old_key]):
                    _states.pop(old_key)
        state=_states.get(key)
        if state is None or state["identity"]!=identity:
            if state is not None and not await retire_state(state):
                # Never overwrite an unsaved old modeled lifecycle.
                raise HTTPException(503,"ADOPTED_HISTORY_RETIREMENT_PENDING")
            state={"identity":identity,"quote_scope":quote_scope,"book":DynamicSnapshotBook(day,eligible),
                   "at":-1e9,"error":None,"market":Regime(),"sectors":{}}
            _states[key]=state
        book=state["book"]
        ticker_state=None
        if source=="original":
            clock_minutes=now.hour*60+now.minute
            ticker_state=await ticker_book.prepare(user.user_id,account_id,stamp,day,catalog,plan,identity,
                subscribe=9*60<=clock_minutes<15*60+30 and is_trading_day(now.date(),exchange="NSE") and special_session(now.date()) is None)
            if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
                raise HTTPException(409,"ACCOUNT_CHANGED")
        open_now=session_phase(now,exchange="NSE")=="continuous" and special_session(now.date()) is None and now.hour*60+now.minute<930
        new_frame=False
        if open_now and eligible and time.monotonic()-state["at"]>=INTERVAL:
            state["at"]=time.monotonic()
            quotes={}
            frame_started=time.monotonic()
            try:
                for i in range(0,len(eligible),500):
                    chunk=eligible[i:i+500]
                    response=await paced_quote(client,quote_scope,[catalog[k]["quote_key"] for k in chunk])
                    if not isinstance(response,dict):
                        raise ValueError("quote mapping invalid")
                    shard_received=datetime.now(IST)
                    for k in chunk:
                        q=response.get(catalog[k]["quote_key"])
                        if isinstance(q,dict) and q.get("instrument_token")==catalog[k]["instrument_token"]:
                            try:
                                if clock(q.get("exchange_timestamp") or q.get("timestamp")) > shard_received:
                                    continue
                            except (ValueError, TypeError, OverflowError):
                                continue
                            quotes[k]=q
                if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
                    raise HTTPException(409,"ACCOUNT_CHANGED")
                receipt=datetime.now(IST)
                state["last_context_attempt_at"]=receipt.isoformat()
                state["context_batch_span_seconds"]=round(time.monotonic()-frame_started,3)
                if receipt.date().isoformat()!=day or session_phase(receipt,exchange="NSE")!="continuous" or receipt.hour*60+receipt.minute>=930:
                    book.missing_frame()
                elif time.monotonic()-frame_started>10:
                    raise ValueError("underlying snapshot batch skew too large")
                else:
                    book.observe(quotes,receipt)
                    state["last_context_receipt_at"]=receipt.isoformat()
                    new_frame=True
                state["error"]=None
            except HTTPException:
                book.missing_frame()
                raise
            except Exception as exc:
                book.missing_frame()
                message=str(exc)
                state["error"]=message if message.startswith("STEPUP_") and len(message)<100 else "BROKER_QUOTE_UNAVAILABLE"
        now=datetime.now(IST)
        open_now=session_phase(now,exchange="NSE")=="continuous" and special_session(now.date()) is None and now.hour*60+now.minute<930
        rows=book.rows(now) if open_now else {}
        breadth=summarize_breadth(rows,plan["references"])
        # Do not hide materially unresolved identities in the denominator.
        unresolved=len(plan["quarantine"])
        if unresolved and len(plan["references"])/(len(plan["references"])+unresolved)<.80:
            breadth.update(candidate=None,reason="ECONOMIC_IDENTITY_COVERAGE_LOW",coverage=0)
        # Both global and sector persistence advance only on new quote
        # receipts, even if the broad market itself is mixed.
        evaluation_at=max(0,book.last_receipt)
        market=state["market"].update(breadth,evaluation_at)
        # Both policies update on identical observations, regardless of UI toggle.
        sector_results=sector_watches(rows,sectors,market,state["sectors"],evaluation_at) if doc else []
        unified=evaluate_unified(rows,plan,sectors,market,sector_results,trackers=state.setdefault("unified_trackers",{}),at=evaluation_at)
        def display(r):
            key=r["symbol"]
            return {**r,"key":key,"symbol":catalog[key]["symbol"],"broker_token":catalog[key]["instrument_token"],
                    "watch_side":"CE" if r["direction"]=="BUY" else "PE"}
        market_watches=[display(r) for r in gate_watches(rows,plan["candidates"],market)]
        for sector in sector_results:
            sector["watches"]=[display(r) for r in sector["watches"]]
        unified["raw_watches"]=[display(r) for r in unified["raw_watches"]]
        unified["lanes"]={p:[display(r) for r in v] for p,v in unified["lanes"].items()}
        watches=(market_watches if mode=="market" else unified["lanes"]["unified"] if mode=="unified" else [r for s in sector_results for r in s["watches"]])
        original=None
        if ticker_state is not None:
            original=ticker_book.snapshot(user.user_id,ticker_state,now,market_open=open_now)
            original_eval=select_original(original["rows"],rows,plan,sectors,market,
                trackers=state.setdefault("original_trackers",{}),at=evaluation_at)
            choices=original_eval["unified"] if mode=="unified" else original_eval["sectoral"] if mode=="sector" else original_eval["lanes"]["market"][:5]
            watches=[display(r) for r in choices]
            if not open_now or now.hour*60+now.minute>=900:
                watches=[]
            original["qualified_counts"]=original_eval["qualified_counts"]
            original["raw_watch_count"]=len(original_eval["raw_watches"])
        # Read-only option economics are deliberately separate from the raw
        # directional qualification. Cache only within a single observed frame.
        option_previews={}
        if include_previews and (mode=="unified" or source=="original") and watches and open_now and not (source=="original" and mode=="unified"):
            preview_identity=(source,mode,book.last_receipt,tuple((r["key"],r["transitions"]) for r in watches))
            if new_frame or state.get("preview_identity")!=preview_identity:
                state["preview_identity"]=preview_identity
                state["option_frame"]=book.last_receipt
                state["option_previews"]={}
                try:
                    master,_,_=await client.get_strategy_instrument_catalog()
                    option_index=index_master(master)
                    state["option_index"]=option_index
                    contracts={r["key"]:select_contract(catalog[r["key"]],r,option_index,date.fromisoformat(day),config["segments"]) for r in watches}
                    keys=sorted({c["key"] for c in contracts.values() if c})
                    if keys:
                        if len(keys)>500:
                            raise ValueError("option preview batch too large")
                        option_quotes=await paced_quote(client,quote_scope,keys)
                    else:
                        option_quotes={}
                    receipt=datetime.now(IST)
                    if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
                        raise HTTPException(409,"ACCOUNT_CHANGED")
                    if not isinstance(option_quotes,dict):
                        raise ValueError("invalid option mapping")
                    current=book.rows(receipt)
                    if ticker_state is not None:
                        checked=ticker_book.snapshot(user.user_id,ticker_state,receipt,
                            market_open=session_phase(receipt,exchange="NSE")=="continuous")
                        refreshed=select_original(checked["rows"],current,plan,sectors,market,
                            trackers=state["original_trackers"],at=evaluation_at)
                        valid=refreshed["unified"] if mode=="unified" else refreshed["sectoral"] if mode=="sector" else refreshed["lanes"]["market"][:5]
                        current={r["key"]:r for r in valid}
                    for r in watches:
                        k=r["key"]
                        contract=contracts[k]
                        p=preview(contract,option_quotes.get(contract["key"]) if contract else None,receipt)
                        row=current.get(k,{})
                        if (row.get("status")!="WATCH" or row.get("transitions")!=r["transitions"]
                                or row.get("direction")!=r["direction"]
                                or session_phase(receipt,exchange="NSE")!="continuous"):
                            p={"contract":contract,"status":"WAIT","reason":"UNDERLYING_NO_LONGER_CURRENT","live_execution":False}
                        state["option_previews"][k]=p
                    if ticker_state is not None:
                        watches=[display(current[r["key"]]) for r in watches if r["key"] in current and current[r["key"]]["transitions"]==r["transitions"] and current[r["key"]]["direction"]==r["direction"] and receipt.hour*60+receipt.minute<900]
                    state["option_receipt"]=ms(receipt)
                except HTTPException:
                    raise
                except Exception:
                    state["option_previews"]={}
            if (state.get("preview_identity")==preview_identity and state.get("option_frame")==book.last_receipt
                    and 0<=ms(datetime.now(IST))-state.get("option_receipt",-1)<=MAX_QUOTE_AGE_MS):
                option_previews={k:v for k,v in state.get("option_previews",{}).items() if k in {r["key"] for r in watches}}
            for r in watches:
                r["option_preview"]=option_previews.get(r["key"],{"status":"WAIT","reason":"OPTION_EVIDENCE_UNAVAILABLE","contract":None,"live_execution":False})
        # Final account, session and ticker recheck also applies when an
        # option request times out or a stream disconnects during an await.
        if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
            raise HTTPException(409,"ACCOUNT_CHANGED")
        now=datetime.now(IST)
        open_now=(now.date().isoformat()==day and session_phase(now,exchange="NSE")=="continuous"
                  and special_session(now.date()) is None and now.hour*60+now.minute<930)
        if ticker_state is not None:
            latest=ticker_book.snapshot(user.user_id,ticker_state,now,market_open=open_now)
            final_rows=book.rows(now) if open_now else {}
            final_breadth=summarize_breadth(final_rows,plan["references"])
            if unresolved and len(plan["references"])/(len(plan["references"])+unresolved)<.80:
                final_breadth.update(candidate=None,reason="ECONOMIC_IDENTITY_COVERAGE_LOW",coverage=0)
            market=state["market"].update(final_breadth,evaluation_at)
            checked=select_original(latest["rows"],final_rows,plan,sectors,market,
                trackers=state["original_trackers"],at=evaluation_at)
            valid=checked["unified"] if mode=="unified" else checked["sectoral"] if mode=="sector" else checked["lanes"]["market"][:5]
            valid_by_key={r["key"]:r for r in valid}
            # Revalidation can veto, but cannot introduce a newly ranked watch
            # whose contract was not requested in this response.
            confirmed=[]
            for prior in watches:
                row=valid_by_key.get(prior["key"])
                if not row or row["direction"]!=prior["direction"] or row["transitions"]!=prior["transitions"]:
                    continue
                item=display(row)
                p=prior.get("option_preview")
                if p:
                    try:
                        quote_age=ms(now)-ms(clock(p["quote_time"]))
                    except (ValueError,TypeError,KeyError,OverflowError):
                        quote_age=-1
                    if p.get("status")=="OBSERVED_DEPTH":
                        current_contract=select_contract(catalog[row["key"]],row,state.get("option_index",{}),date.fromisoformat(day),config["segments"])
                        prior_contract=p.get("contract") or {}
                        if not 0<=quote_age<=MAX_QUOTE_AGE_MS:
                            p={"status":"WAIT","reason":"OPTION_DEPTH_STALE","contract":prior_contract,"live_execution":False}
                        elif not current_contract or current_contract["instrument_token"]!=prior_contract.get("instrument_token") or current_contract["key"]!=prior_contract.get("key"):
                            p={"status":"WAIT","reason":"OPTION_SELECTION_CHANGED","contract":current_contract,"live_execution":False}
                    item["option_preview"]=p
                confirmed.append(item)
            watches=confirmed if open_now and now.hour*60+now.minute<900 and not latest["feed_blocked"] else []
            latest["qualified_counts"]=checked["qualified_counts"]
            latest["raw_watch_count"]=len(checked["raw_watches"])
            original=latest
            sector_results=sector_watches(final_rows,sectors,market,state["sectors"],evaluation_at) if doc else []
            # The original endpoint must never expose experimental watches
            # under a generic "unified" or sector-results response field.
            unified={**checked,"raw_watches":[display(r) for r in checked["raw_watches"]],
                "lanes":{p:[display(r) for r in v] for p,v in checked["lanes"].items()},
                "unified":[display(r) for r in checked["unified"]],
                "sectoral":[display(r) for r in checked["sectoral"]],
                "qualified_all": {m:[display(r) for r in v] if open_now and now.hour*60+now.minute<900 and not latest["feed_blocked"] else []
                                  for m,v in checked["qualified_all"].items()}}
            # Keep unresolved economic identities visible without counting
            # them as evaluated candidates or inventing ladder evidence.
            for key in sorted(set(plan["quarantine"]) & selected):
                item=catalog[key]
                blocked={"stage":None,"state":"UNAVAILABLE","reason":"Economic listing identity unresolved"}
                unified["audit"].append({"key":key,"symbol":item["symbol"],"sector":item.get("sector"),
                    "direction":None,"reward_risk":None,"momentum_r":None,"provisional_rank":None,
                    "unified_rank":None,"sectoral_rank":None,"unified":blocked,"sectoral":blocked,
                    "market_state":"UNKNOWN","sector_state":"UNKNOWN"})
            for row in unified["audit"]:
                if row["key"] in latest.get("unsupported",{}):
                    blocked={"stage":None,"state":"UNAVAILABLE","reason":latest["unsupported"][row["key"]]}
                    row["unified"]=row["sectoral"]=blocked
                row["symbol"]=catalog[row["key"]]["symbol"]
            unified["core_observations"]=core_observations(latest["rows"],catalog,unified["audit"],now,
                feed_blocked=latest["feed_blocked"],market_open=open_now)
            for sector in sector_results:
                sector["watches"]=[display(r) for r in checked["sectoral"] if r["sector"]==sector["sector"]]
        qualification_observed_at=now.isoformat()
        # Persist the original qualification at the actual pre-option receipt.
        # Both the headless and authenticated UI paths use this same writer.
        if source=="original" and open_now and now.hour*60+now.minute<900 and time.monotonic()-state.get("history_attempt",-1e9)>=5:
            state["history_attempt"]=time.monotonic()
            evidence={"session_date":day,"signal_source":"original","market_open":True,
                      "live_execution":False,"evaluated_at":now.isoformat(),
                      "original_ticker":original,"unified":unified}
            try:
                observed=observed_history.observation_rows(evidence,stamp)
                audit=observed_history.audit_rows(evidence)
                if observed or audit:
                    state["observed_history_status"]=await asyncio.to_thread(observed_history.save,quote_scope,day,observed,audit=audit)
            except (OSError,ValueError,TypeError,KeyError,AttributeError):
                state["observed_history_status"]="HISTORY_WRITE_UNAVAILABLE"
            if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
                raise HTTPException(409,"ACCOUNT_CHANGED")
        # Adopted manual signals use the real original scanner's same
        # account-scoped context and ticker, not the separate research observer.
        adopted=None
        adopted_config_status=None
        if source=="original" and mode=="unified":
            adopted=manual.empty("MARKET_CLOSED")
            if not open_now:
                # Validate account-specific settings before the opening window;
                # do not initialize the session's signal/position lifecycle.
                try:
                    settings,_=manual.config_for(quote_scope)
                except (OSError,ValueError,TypeError,KeyError):
                    adopted_config_status="ADOPTED_CONFIG_UNAVAILABLE"
                else:
                    try:
                        manual.build(settings)
                        adopted_config_status="READY"
                    except (ValueError,TypeError,KeyError):
                        adopted_config_status="ADOPTED_CONFIG_INVALID"
            if open_now:
                current,reason=manual.prepare(state,quote_scope)
                adopted_config_status=reason or "READY"
                adopted=manual.unavailable(state,reason) if reason else current["report"]
                if current is not None and (book.last_receipt>current["at"] or
                        time.monotonic()-current.get("attempt",-1e9)>=INTERVAL):
                    current["at"]=book.last_receipt
                    current["attempt"]=time.monotonic()
                    # When context is unavailable still request already-held
                    # contracts; no new signal is introduced from stale rows.
                    choices=checked["qualified_all"]["unified"] if not latest["feed_blocked"] and not state.get("error") and now.hour*60+now.minute<900 else []
                    advancing=False
                    try:
                        try:
                            master,_,_=await client.get_strategy_instrument_catalog()
                        except HTTPException:
                            raise
                        except Exception:
                            # Catalog outage: continue protecting existing signal
                            # contracts using their exact retained identities.
                            master=None
                        if master is None:
                            choices=[]
                            selected_contracts={}
                            required=current["lane"].required_contracts()
                        else:
                            selected_contracts,required=manual.select_frame(choices,catalog,master,date.fromisoformat(day),config["segments"],current["lane"])
                        started=datetime.now(IST)
                        # Preserve held/pending contract requests before any new
                        # candidate; every qualified candidate is considered, not
                        # only the display top five. Respect the broker batch cap.
                        existing=set(current["lane"].required_contracts())
                        request_keys=sorted(existing)+sorted(set(required)-existing)
                        quotes={}
                        for offset in range(0,len(request_keys),500):
                            chunk=request_keys[offset:offset+500]
                            try:
                                batch=await paced_quote(client,quote_scope,chunk)
                                if not isinstance(batch,dict):
                                    break
                                quotes.update({k:batch[k] for k in chunk if k in batch})
                            except HTTPException:
                                raise
                            except Exception:
                                # Missing later batches stay missing; preserve
                                # successfully received protection observations.
                                break
                        receipt=datetime.now(IST)
                        if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
                            raise HTTPException(409,"ACCOUNT_CHANGED")
                        if universe.revision(universe.load_config(key))!=identity[3]:
                            raise HTTPException(409,"UNIVERSE_CHANGED_RELOAD")
                        if manual.config_for(quote_scope)[1]!=current["revision"]:
                            current["blocked"]=True
                            raise HTTPException(409,"ADOPTED_CONFIG_CHANGED")
                        rechecked=ticker_book.snapshot(user.user_id,ticker_state,receipt,market_open=session_phase(receipt,exchange="NSE")=="continuous")
                        latest_rows=book.rows(receipt)
                        latest_breadth=summarize_breadth(latest_rows,plan["references"])
                        if unresolved and len(plan["references"])/(len(plan["references"])+unresolved)<.80:
                            latest_breadth.update(candidate=None,reason="ECONOMIC_IDENTITY_COVERAGE_LOW",coverage=0)
                        latest_market=state["market"].update(latest_breadth,evaluation_at)
                        final=select_original(rechecked["rows"],latest_rows,plan,sectors,latest_market,
                              trackers=state["original_trackers"],at=evaluation_at)
                        if rechecked["feed_blocked"] or state.get("error") or receipt.hour*60+receipt.minute>=900 or session_phase(receipt,exchange="NSE")!="continuous":
                            final={**final,"unified":[],"qualified_all":{"unified":[],"sectoral":[]},"raw_watches":[]}
                        # Check selected contract still matches the later spot.
                        option_idx=index_master(master) if master is not None else {}
                        for r in final["qualified_all"]["unified"]:
                            c=selected_contracts.get(r["key"])
                            fresh_c=select_contract(catalog[r["key"]],r,option_idx,date.fromisoformat(day),config["segments"]) if c else None
                            if c and (not fresh_c or fresh_c["instrument_token"]!=c["instrument_token"] or fresh_c["key"]!=c["key"]):
                                selected_contracts[r["key"]]=None
                        observed=clock(state["last_context_receipt_at"]) if state.get("last_context_receipt_at") else started
                        if receipt.date().isoformat()!=day or not isinstance(quotes,dict):
                            raise ValueError("invalid option frame")
                        advancing=True
                        adopted=manual.evaluate_frame(current,choices,final,rechecked["rows"],selected_contracts,required,quotes,
                            observed,started,receipt,book,plan,ticker_state["book"].observed_outcomes())
                    except HTTPException:
                        raise
                    except Exception:
                        # Only an exception during state mutation is terminal:
                        # pre-frame broker/validation failures can be retried.
                        if advancing:
                            current["blocked"]=True
                        adopted=manual.unavailable(state,"ADOPTED_FRAME_UNAVAILABLE")
                        current["report"]=adopted
                # Store all emitted lifecycle events, not the UI's last 30.
                await flush_manual_history(state,quote_scope,day)
                if current is not None and adopted.get("received_at"):
                    try:
                        if not 0<=ms(datetime.now(IST))-ms(clock(adopted["received_at"]))<=30_000:
                            adopted={**adopted,"state":"STALE_INPUT"}
                    except (ValueError,TypeError):
                        adopted={**adopted,"state":"STALE_INPUT"}
                if not stepup_signals._account_matches(user.user_id,account_id,stamp,client):
                    raise HTTPException(409,"ACCOUNT_CHANGED")
                now=datetime.now(IST)
        result={"session_date":day,"market_open":open_now,"evaluated_at":now.isoformat(),
                "adopted_unified":adopted,
                "adopted_history_status":state.get("adopted_history_status","NOT_YET_RECORDED"),
                "runtime_source_commit":running_sha(),
                "observed_history_status":state.get("observed_history_status","NOT_YET_RECORDED"),
                "context_last_receipt_at":state.get("last_context_receipt_at"),
                "context_last_attempt_at":state.get("last_context_attempt_at"),
                "context_batch_span_seconds":state.get("context_batch_span_seconds"),
                "supervisor_last_cycle_at":state.get("supervisor_last_cycle_at"),"universe_fingerprint":universe_id,
                "mode":mode,"signal_source":source,"original_ticker":({k:v for k,v in original.items() if k!="rows"} if original is not None else None),"selected_count":len(selected),"scanner_count":len(plan["candidates"]),
                "reference_count":len(plan["references"]),"observed_listing_count":sum(r.get("data_eligible") is True for r in (final_rows if ticker_state is not None else rows).values()),
                "requested_listing_count":len(eligible),
                "fresh_count":market["fresh"],"buy_count":market["buy"],"sell_count":market["sell"],
                "watch_count":len(watches),"watches":watches,"market_breadth":market,
                "unified":unified,"sector_results":sector_results,"sector_mapping_coverage":sectors["coverage"] if doc else None,
                "classification_issue":classification_issue,"identity_quarantined":unresolved,
                "candidate_venues":plan["candidate_venues"],
                "identity_quality_counts":{q:sum(plan["identity_quality"].get(i)==q for i in plan["references"]) for q in ("VERIFIED_ISIN","PROVISIONAL_LINK","SINGLE_LISTING_UNVERIFIED")},
                "reason":state["error"] or (classification_issue if mode in ("sector","unified") else None),
                "research_only":True,"live_execution":False,"profitability_verified":False,
                "qualification":("Original StepUp Next ticker watches with independent market/sector qualification; read-only." if source=="original" else "Experimental rolling-breakout research watches; not executable option signals. No new entries after 15:00.")}
        # Passive diagnostics reuse the exact completed original evaluation.
        # Do not request quotes or expose instrument/account identifiers here.
        if source=="original":
            state["universe_evidence"]={
                "evaluated_at":qualification_observed_at,
                "catalog_count":len(catalog),
                "selected_count":len(selected),
                "scanner_count":len(plan["candidates"]),
                "reference_count":len(plan["references"]),
                "requested_listing_count":len(eligible),
                "identity_quarantined":unresolved,
                "classification_issue":classification_issue,
                "sector_mapping_coverage":result["sector_mapping_coverage"],
                "market_open":open_now,
                "observed_listing_count":result["observed_listing_count"] if open_now else None,
                "fresh_reference_count":result["fresh_count"] if open_now else None,
                "raw_watch_count":original["raw_watch_count"] if open_now else None,
                "unified_qualified_count":len(unified["qualified_all"]["unified"]) if open_now else None,
                "sectoral_qualified_count":len(unified["qualified_all"]["sectoral"]) if open_now else None,
                "feed_blocked":original["feed_blocked"],
                "unified_gate_reasons":dict(Counter(r["unified"]["reason"] for r in unified["audit"])),
                "sectoral_gate_reasons":dict(Counter(r["sectoral"]["reason"] for r in unified["audit"])),
                "adopted_state":adopted["state"] if adopted is not None else None,
                "adopted_config_status":adopted_config_status,
                "adopted_history_status":result["adopted_history_status"],
            }
        # Publish only completed, supervisor-owned Unified evaluations.
        # The read endpoint never enters the scanner lock or acquires a broker client.
        if source=="original" and mode=="unified" and not include_previews:
            state["read_snapshot"]=result
        return result


def read_unified_snapshot(user, account_id):
    """Return the last completed account-scoped evaluation, without scanning."""
    now=datetime.now(IST)
    day=now.date().isoformat()
    open_now=(session_phase(now,exchange="NSE")=="continuous")
    empty={"session_date":day,"market_open":open_now,"evaluated_at":None,
           "signal_source":"original","mode":"unified","watches":[],
           "original_ticker":None,"adopted_unified":None,"unified":None,
           "fresh_count":0,"reference_count":0,"classification_issue":None,
           "live_execution":False,"research_only":True,"profitability_verified":False}
    acct,reason=stepup_signals._connection_reason(user)
    if acct is None or str(acct.id)!=account_id or reason:
        return {**empty,"reason":reason or "ACCOUNT_CHANGED"}
    stamp=acct.last_login_at_ms
    if not stepup_signals._account_matches(user.user_id,account_id,stamp):
        return {**empty,"reason":"ACCOUNT_CHANGED"}
    if not open_now:
        return {**empty,"reason":"MARKET_CLOSED_USE_RECORDED_HISTORY"}
    key=universe.config_key(user.user_id,account_id)
    state=_states.get(key)
    if not state or state["identity"][:2]!=(day,stamp):
        return {**empty,"reason":"WAITING_FOR_BACKGROUND_SNAPSHOT"}
    snapshot=state.get("read_snapshot")
    if not snapshot or not snapshot.get("market_open"):
        return {**empty,"reason":"WAITING_FOR_BACKGROUND_SNAPSHOT"}
    try:
        age=ms(now)-ms(clock(snapshot["evaluated_at"]))
    except (ValueError,TypeError,KeyError,OverflowError):
        return {**empty,"reason":"BACKGROUND_SNAPSHOT_INVALID"}
    if not 0<=age<=20_000:
        return {**empty,"reason":"BACKGROUND_SNAPSHOT_STALE"}
    status=runtime_status(user,account_id)
    if not status["worker_enrolled"] or not status["ticker_connected"] or status["overflow"] or status.get("subscription_issue"):
        return {**empty,"reason":"BACKGROUND_TICKER_NOT_READY"}
    return snapshot


def runtime_status(user, account_id):
    """Observe the account-scoped worker without refreshing quotes or changing state."""
    from app.services.exchanges.kite import ticker_manager
    now=datetime.now(IST)
    day=now.date().isoformat()
    result={"schema":"stepup-next-runtime-evidence-v1","runtime_source_commit":running_sha(),
            "checked_at":now.isoformat(),"session_date":day,
            "market_phase":session_phase(now,exchange="NSE"),
            "account_ready":False,"worker_enrolled":False,"ticker_connected":False,
            "universe_evidence":None,"subscription_issue":None,"unsupported_candidates":None,
            "ticker_ingress_counts":None,
            "supervisor_last_cycle_at":None,"context_last_receipt_at":None,
            "context_batch_span_seconds":None,"observed_history_status":None,
            "expected_tokens":0,"opening_observed":0,"invalid_openings":0,
            "queue_depth":0,"overflow":False,"reason":None,
            "live_execution":False,"profitability_verified":False}
    acct,reason=stepup_signals._connection_reason(user)
    if acct is None or str(acct.id)!=account_id:
        return {**result,"reason":reason or "ACCOUNT_CHANGED"}
    if reason:
        return {**result,"reason":reason}
    stamp=acct.last_login_at_ms
    if not stepup_signals._account_matches(user.user_id,account_id,stamp):
        return {**result,"reason":"ACCOUNT_CHANGED"}
    result["account_ready"]=True
    state=_states.get(universe.config_key(user.user_id,account_id))
    collector=ticker_book._collectors.get(user.user_id)
    if (not state or state["identity"][:2]!=(day,stamp) or not collector
            or collector["account"]!=account_id or collector["stamp"]!=stamp
            or collector["identity"]!=state["identity"]):
        return {**result,"reason":"WORKER_NOT_ENROLLED"}
    book=collector["book"]
    status=ticker_manager.status(user.user_id)
    heartbeat=state.get("supervisor_last_cycle_at")
    result.update(worker_enrolled=True,supervisor_last_cycle_at=heartbeat,
        universe_evidence=state.get("universe_evidence"),
        subscription_issue=collector.get("subscription_issue"),
        unsupported_candidates=len(book.unsupported),
        ticker_ingress_counts=dict(collector.get("ingress_counts",{})),
        context_last_receipt_at=state.get("last_context_receipt_at"),
        context_batch_span_seconds=state.get("context_batch_span_seconds"),
        observed_history_status=state.get("observed_history_status","NOT_YET_RECORDED"),
        expected_tokens=len(book.token_to_key),
        opening_observed=sum(bool(b.symbols) for _,b in book.books.values()),
        invalid_openings=sum(len(b.invalid) for _,b in book.books.values()),
        queue_depth=len(collector["queue"]),overflow=book.overflow,
        ticker_connected=bool(collector["subscribed"] and status.get("connected") is True
                              and status.get("account_id")==account_id),
        reason=collector.get("subscription_issue") or state.get("error"))
    if not heartbeat and not result["reason"]:
        result["reason"]="HEADLESS_HEARTBEAT_UNAVAILABLE"
    return result


async def paced_quote(client, scope, keys):
    return await stepup_unified_quote_gate.quote(client,scope,keys)


def active_accounts(now):
    """Account enrollment has no network or order access."""
    from app.services import db
    from app.services.exchanges.kite import accounts
    active=set()
    if (db.is_available() and is_trading_day(now.date(),exchange="NSE")
            and special_session(now.date()) is None
            and 9*60<=now.hour*60+now.minute<15*60+30):
        for acct in accounts.live_accounts():
            uid,aid,stamp=acct.user_id,str(acct.id),acct.last_login_at_ms
            if stepup_signals._account_matches(uid,aid,stamp):
                active.add((uid,aid,stamp))
    return active


async def supervise():
    """Read-only pre-open enrollment and shared context refresh without a browser."""
    from types import SimpleNamespace
    async def scan_pass():
        active=set()
        try:
            now=datetime.now(IST)
            active=active_accounts(now)
            async with _lock:
                await ticker_book.prune(active)
                live_keys={universe.config_key(uid,aid) for uid,aid,_ in active}
                for key in list(_states):
                    if key not in live_keys:
                        if await retire_state(_states[key]):
                            _states.pop(key,None)
            for uid,aid,stamp in sorted(active):
                if not stepup_signals._account_matches(uid,aid,stamp):
                    continue
                try:
                    # Same shared book, interval and lock as authenticated UI requests.
                    # The background path does not request option previews.
                    result=await scan(SimpleNamespace(user_id=uid,view="real"),aid,
                               source="original",include_previews=False)
                    if not stepup_signals._account_matches(uid,aid,stamp):
                        continue
                    current=_states.get(universe.config_key(uid,aid))
                    if current and current["identity"][:2]==(result["session_date"],stamp):
                        current["supervisor_last_cycle_at"]=result["evaluated_at"]
                    # scan() now persists observations on both call paths.
                except asyncio.CancelledError:
                    raise
                except Exception as exc:
                    _log.warning("StepUp Next observation refresh failed: %s",type(exc).__name__)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _log.warning("StepUp Next supervision failed: %s",type(exc).__name__)
        return 5 if active else 15

    await scan_scheduler.periodic("stepup.context", scan_pass)


async def drain_supervise():
    """Drain passive tick ingress even while a REST context request is in flight."""
    async def scan_pass():
        try:
            ticker_book.drain_active(datetime.now(IST))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            _log.warning("StepUp Next ticker drain failed: %s",type(exc).__name__)
        return 1

    await scan_scheduler.periodic("stepup.drain", scan_pass)


async def stop():
    async with _lock:
        await ticker_book.prune(set())
        for key,state in list(_states.items()):
            if await retire_state(state):
                _states.pop(key,None)
            else:
                _log.error("StepUp modeled lifecycle archive unavailable during shutdown")
