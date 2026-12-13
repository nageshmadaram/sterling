"""Shared causal session driver for six Unified paper comparison policies.

Call observe_underlyings with actual broker snapshots. Capture the contract
keys returned by option_request, including previously held/pending contracts,
then call receive_options. A collector/replay must preserve both clocks.
"""
from datetime import date, time
from app.services.stepup_dynamic_book import DynamicSnapshotBook, ms
from app.services.strategy_universe import token_of
from app.services.stepup_market_breadth import scanner_plan, sector_plan, summarize_breadth, Regime, sector_watches
from app.services.stepup_unified import evaluate, POLICIES
from app.services.stepup_unified_options import select_pair, index_master, preview, select_contract, same_contract, add_required_contract
from app.services.stepup_unified_paper import PaperLane, validate_entry_controls, validate_target_extension_controls
from app.services.stepup_adaptive import validate_trailing_controls
from app.services.stepup_unified_correlation import aligned_correlation
from app.services.stepup_next_dynamic_ticker import DynamicNextTickerBook, observe_record
from app.services.stepup_next_qualification import select_original


def revalidate_unified_rank(decision, key, eligible_keys):
    """Do not retain an entry outside the Unified top five at either boundary."""
    if decision["qualified"] and key not in eligible_keys:
        return {"qualified":False,"reason":"UNIFIED_RANK_CHANGED"}
    return decision


def prospective_friction(friction, controls, signal_source):
    """Only predeclared entry/trailing/extension changes are permitted."""
    if "target_extension_controls" in friction:
        raise ValueError("target extension requires a prospective challenger, not baseline friction")
    if controls is None:
        return None
    if signal_source!="original":
        raise ValueError("prospective challenger requires original ticker source")
    allowed={"entry_controls","trailing_controls","target_extension_controls"}
    if not isinstance(controls,dict) or not controls or not set(controls)<=allowed:
        raise ValueError("explicit prospective challenger controls required")
    result={**friction,**controls}
    baseline=(validate_entry_controls(friction.get("entry_controls")),
              validate_trailing_controls(friction.get("trailing_controls")),None)
    challenger=(validate_entry_controls(result.get("entry_controls")),
                validate_trailing_controls(result.get("trailing_controls")),
                validate_target_extension_controls(result.get("target_extension_controls")))
    if challenger==baseline:
        raise ValueError("prospective controls must differ from baseline")
    return result


class UnifiedPaperSession:
    def __init__(self, day, catalog, master, selected, segments, limits, *, slippage_scenarios=None, signal_source="experimental", prospective_challenger=None, **friction):
        self.day=date.fromisoformat(day)
        self.catalog,self.master,self.segments=catalog,index_master(master),segments
        self.plan=scanner_plan(catalog,selected,segments=segments)
        self.sectors=sector_plan(catalog,self.plan)
        self.book=DynamicSnapshotBook(day,self.plan["scan_keys"])
        if signal_source not in ("experimental","original"):
            raise ValueError("invalid signal source")
        if signal_source!="original" and "max_signal_age_ms" in (friction.get("entry_controls") or {}):
            raise ValueError("original ticker required for signal age control")
        self.signal_source=signal_source
        self.original=DynamicNextTickerBook(day,catalog,self.plan) if signal_source=="original" else None
        self.policies=POLICIES+("sectoral",) if self.original is not None else POLICIES
        self.last_ticker_receipt=-1
        self.last_ticker_boundary=-1
        self.ticker_observations=0
        self.ticker_rejected=0
        self.ticker_blocked_frames=0
        self.ticker_connected=False
        self.market=Regime()
        self.sector_regimes={}
        self.trackers={}
        self.limits=limits
        self.correlation_keys={**self.plan['candidates'],**self.plan['references']}
        trial=prospective_friction(friction,prospective_challenger,signal_source)
        if slippage_scenarios is None:
            self.lanes={p:PaperLane(p,limits,**friction) for p in self.policies}
        else:
            if "slippage_bps" in friction or not isinstance(slippage_scenarios,list) or not slippage_scenarios:
                raise ValueError("specify either one slippage rate or explicit scenarios")
            if any(type(v) not in (int,float) or not 0<=v<=100 for v in slippage_scenarios) or len(set(slippage_scenarios))!=len(slippage_scenarios):
                raise ValueError("invalid or duplicate slippage scenarios")
            self.lanes={f"{p}@{bps:g}bps":PaperLane(p,limits,slippage_bps=bps,**friction)
                        for bps in sorted(slippage_scenarios) for p in self.policies}
        self.challenger_lanes={}
        self.challenger_controls=None
        if trial is not None:
            self.challenger_controls={k:dict(v) if v is not None else None
                                      for k,v in prospective_challenger.items()}
            self.challenger_lanes={name:PaperLane("unified",limits,
                **{**trial,"slippage_bps":lane.slippage_bps})
                for name,lane in self.lanes.items() if lane.policy=="unified"}
        self.pending_frame=None
        self.last_option_receipt=-1
        self.finished=False
        self.frames=0
        self.missing_option_keys=0
        self.requested_option_keys=0
        self.candidate_observations=0
        self.fresh_candidate_observations=0
        self.paired_candidate_observations=0
        self.invalid_option_depth=0
        self.reference_observations=0
        self.ready_reference_observations=0
        self.reference_coverage_low_frames=0
        self.option_side_counts={s:{'requested':0,'missing':0,'invalid_depth':0} for s in ('CE','PE')}
        self.first_receipt=None
        self.last_receipt=None

    def _consume_ticks(self, events, receipt, connected):
        if self.original is None:
            if events is not None or connected is not None:
                raise ValueError("ticker events supplied to snapshot-only session")
            return
        if not isinstance(events,list) or type(connected) is not bool:
            raise ValueError("explicit ticker evidence required")
        boundary=ms(receipt)
        if boundary<self.last_ticker_boundary:
            raise ValueError("noncausal ticker batch boundary")
        # Validate the entire envelope before mutating the original ladder.
        # Equal milliseconds are permitted at adjacent boundaries because
        # the recorder's receipt clocks have millisecond resolution.
        prior=max(self.last_ticker_receipt,self.last_ticker_boundary)
        for event in events:
            if not isinstance(event,dict) or set(event)!={"token","received_ms","tick","opening"}:
                raise ValueError("invalid recorded ticker event")
            token, received=event["token"],event["received_ms"]
            if (type(token) is not int or token not in self.original.token_to_key or
                    type(received) is not int or not prior<=received<=boundary
                    or not isinstance(event["tick"],dict)):
                raise ValueError("noncausal or foreign ticker event")
            prior=received
        self.last_ticker_boundary=boundary
        self.ticker_connected=connected
        if not connected:
            # An interrupted batch has no provable contiguous path. Do not
            # settle a stop/target from an observation after an unknown gap.
            self.original.invalidate_seeded("Ticker continuity unavailable in recorded frame",boundary)
        for event in events:
            token, received=event["token"],event["received_ms"]
            self.last_ticker_receipt=received
            self.ticker_observations+=1
            if not connected:
                continue
            try:
                observe_record(self.original,token,event["tick"],event["opening"],received)
            except (ValueError,TypeError,KeyError,OverflowError):
                self.ticker_rejected+=1
                self.original.invalidate_listing(token,"Invalid ticker observation; observed ladder path uncertain",received)

    def _evaluation(self, rows, market, sectors, receipt, *, at):
        if self.original is None:
            return rows,evaluate(rows,self.plan,self.sectors,market,sectors,
                                 trackers=self.trackers,at=at,top_n=None)
        tick=self.original.snapshot(receipt,market_open=time(9,15)<=receipt.time()<time(15,30),
                                    feed_blocked=not self.ticker_connected)
        signals=tick["rows"]
        result=select_original(signals,rows,self.plan,self.sectors,market,trackers=self.trackers,at=at)
        result["lanes"]["unified"]=result["unified"]
        result["lanes"]["market"]=result["lanes"]["market"][:5]
        result["lanes"]["sectoral"]=result["sectoral"]
        sector_keys={r["key"] for r in result["sectoral"]}
        for row in result["raw_watches"]:
            row["decisions"]["sectoral"]={"qualified":row["key"] in sector_keys,"reason":"SECTORAL_TOP_TWO"}
        for policy in ("market","unified"):
            keys={r["key"] for r in result["lanes"][policy]}
            for row in result["raw_watches"]:
                if row["key"] not in keys:
                    row["decisions"][policy]={"qualified":False,"reason":"MODE_RANK_LIMIT"}
        return signals,result

    def observe_underlyings(self, quotes, receipt, *, ticker_events=None, ticker_connected=None):
        if self.finished or self.pending_frame is not None:
            raise ValueError("previous frame incomplete or session finalized")
        if receipt.tzinfo is None or receipt.date()!=self.day or ms(receipt)<=self.last_option_receipt:
            raise ValueError("invalid underlying receipt")
        if not time(9,15)<=receipt.time()<time(15,30):
            raise ValueError("outside regular equity session")
        filtered={k:v for k,v in quotes.items() if k in self.catalog and isinstance(v,dict)
                  and token_of(v) is not None and token_of(v)==token_of(self.catalog[k])}
        self._consume_ticks(ticker_events,receipt,ticker_connected)
        self.book.observe(filtered,receipt)
        rows=self.book.rows(receipt)
        breadth=summarize_breadth(rows,self.plan["references"])
        unresolved=len(self.plan["quarantine"])
        if unresolved and len(self.plan["references"])/(len(self.plan["references"])+unresolved)<.80:
            breadth.update(candidate=None,coverage=0,reason="ECONOMIC_IDENTITY_COVERAGE_LOW")
        self.reference_observations+=breadth['expected']
        self.ready_reference_observations+=breadth['fresh']
        self.reference_coverage_low_frames+=int((breadth['coverage'] or 0)<.80)
        market=self.market.update(breadth,ms(receipt))
        sectors=sector_watches(rows,self.sectors,market,self.sector_regimes,ms(receipt))
        signal_rows,evaluated=self._evaluation(rows,market,sectors,receipt,at=ms(receipt))
        selected={}
        required={}
        def add(c):
            add_required_contract(required,c)
        # Policy-independent baseline: both sides for each fresh candidate.
        # The policy lanes may request additional held/pending contracts.
        self.candidate_observations+=len(self.plan["candidates"])
        for identity,key in sorted(self.plan["candidates"].items()):
            row=rows.get(key,{})
            signal=signal_rows.get(key,{})
            original_ready=self.original is not None and signal.get("data_eligible") is True
            if not row.get("data_eligible") and not original_ready:
                continue
            self.fresh_candidate_observations+=1
            # Every lane uses the same pair, selected from the original ticker
            # spot when eligible. A missing context quote must not silently
            # disable the independent stock-only control.
            spot=signal.get("ltp") if original_ready else row.get("ltp")
            pair=select_pair(self.catalog[key],spot,self.master,self.day,self.segments)
            self.paired_candidate_observations+=int(set(pair)=={"CE","PE"})
            for contract in pair.values():
                add(contract)
            side="CE" if signal.get("direction")=="BUY" else "PE" if signal.get("direction")=="SELL" else None
            if side in pair:
                selected[key]=pair[side]
        # Original stop/target outcomes observed before the next option
        # request can trigger an earlier causal exit intent. Held contracts
        # remain required even when an exit has been queued.
        original_outcomes=self.original.observed_outcomes() if self.original is not None else None
        for lane in (*self.lanes.values(),*self.challenger_lanes.values()):
            lane.prepare_exits(signal_rows,receipt,original_outcomes=original_outcomes)
            for c in lane.required_contracts().values():
                add(c)
        self.pending_frame=(receipt,rows,evaluated,selected,required)
        return sorted(required)

    def receive_options(self, quotes, started, receipt, *, ticker_events=None, ticker_connected=None):
        if self.pending_frame is None or self.finished:
            raise ValueError("missing underlying frame")
        if started.tzinfo is None or receipt.tzinfo is None:
            raise ValueError("explicit option receipt clocks required")
        observed,rows,evaluated,selected,required=self.pending_frame
        if not (observed<=started<=receipt and receipt.date()==started.date()==self.day
                and ms(started)>self.last_option_receipt):
            raise ValueError("noncausal option frame")
        underlying_connected=self.ticker_connected
        self._consume_ticks(ticker_events,receipt,ticker_connected)
        # A frame spans both boundaries. Recovery before the option receipt
        # does not erase an interruption observed at the underlying receipt.
        self.ticker_blocked_frames+=int(self.original is not None and
            not (underlying_connected and self.ticker_connected))
        self.requested_option_keys+=len(required)
        for k,contract in sorted(required.items()):
            coverage=self.option_side_counts[contract["side"]]
            coverage["requested"]+=1
            quote=quotes.get(k)
            if not isinstance(quote,dict):
                self.missing_option_keys+=1
                coverage["missing"]+=1
            elif preview(contract,quote,receipt)["status"]!="OBSERVED_DEPTH":
                self.invalid_option_depth+=1
                coverage["invalid_depth"]+=1
        # Recheck age and geometry at the later receipt. Do not advance
        # persistence clocks merely because an option request completed.
        current=self.book.rows(receipt)
        breadth=summarize_breadth(current,self.plan["references"])
        unresolved=len(self.plan["quarantine"])
        if unresolved and len(self.plan["references"])/(len(self.plan["references"])+unresolved)<.80:
            breadth.update(candidate=None,coverage=0,reason="ECONOMIC_IDENTITY_COVERAGE_LOW")
        market=self.market.update(breadth,ms(observed))
        sectors=sector_watches(current,self.sectors,market,self.sector_regimes,ms(observed))
        execution_rows,checked=self._evaluation(current,market,sectors,receipt,at=ms(observed))
        # Receipt checks are veto-only. A newly admitted candidate cannot
        # exploit a quote that was requested before it qualified.
        by_key={r["symbol"]:r for r in checked["raw_watches"]}
        latest_unified_keys={r["symbol"] for r in checked["lanes"]["unified"]}
        eligible_unified_keys=latest_unified_keys & {r["symbol"] for r in evaluated["lanes"]["unified"]}
        admitted=[]
        for r in evaluated["raw_watches"]:
            latest=by_key.get(r["symbol"])
            if not latest or latest["transitions"]!=r["transitions"] or latest["direction"]!=r["direction"]:
                continue
            decisions={p:{"qualified":r["decisions"][p]["qualified"] and latest["decisions"][p]["qualified"],
                          "reason":latest["decisions"][p]["reason"]} for p in self.policies}
            if self.original is not None:
                decisions["unified"]=revalidate_unified_rank(decisions["unified"],r["symbol"],eligible_unified_keys)
            admitted.append({**latest,"decisions":decisions})
        kept={r["symbol"]:r for r in admitted}
        checked["raw_watches"]=admitted
        checked["lanes"]={p:[kept[r["symbol"]] for r in evaluated["lanes"][p]
                             if r["symbol"] in kept and kept[r["symbol"]]["decisions"][p]["qualified"]]
                          for p in self.policies}
        # Recheck the actual selected contract against receipt-time signal
        # geometry. Only retain the previously requested contract; never
        # introduce a new strike or expiry on this response.
        current_selected={}
        for key,contract in selected.items():
            row=kept.get(key)
            if row is None:
                continue
            candidate=select_contract(self.catalog[key],row,self.master,self.day,self.segments)
            if same_contract(contract,candidate):
                current_selected[key]=contract
        cache={}
        def correlation(a,b):
            pair=tuple(sorted((a,b)))
            if pair not in cache:
                cache[pair]=aligned_correlation(self.book,self.correlation_keys.get(a),
                    self.correlation_keys.get(b),ms(receipt),self.limits.min_paired_returns)
            return cache[pair]
        original_outcomes=self.original.observed_outcomes() if self.original is not None else None
        for lane in (*self.lanes.values(),*self.challenger_lanes.values()):
            lane.step(execution_rows,checked,current_selected,quotes,observed,started,receipt,correlation=correlation,
                      original_outcomes=original_outcomes)
        self.pending_frame=None
        self.last_option_receipt=ms(receipt)
        self.frames+=1
        if self.first_receipt is None:
            self.first_receipt=observed.isoformat()
        self.last_receipt=receipt.isoformat()

    def finish(self):
        if self.pending_frame is not None or self.finished or not self.frames:
            raise ValueError("cannot finalize missing or incomplete session")
        self.finished=True
        return {"day":self.day.isoformat(),"frames":self.frames,
                **({"signal_source":"original","underlying_exit_model":"original_observed_stop_target_v1",
                    "option_risk_model":"common_premium_and_portfolio_overlay",
                    "ticker_observations":self.ticker_observations,
                    "ticker_rejected":self.ticker_rejected,"ticker_blocked_frames":self.ticker_blocked_frames,
                    **self.original.path_coverage(),
                    "ticker_unsupported":dict(self.original.unsupported)} if self.original is not None else {}),
                "missing_required_option_quotes":self.missing_option_keys,
                "requested_option_quotes":self.requested_option_keys,
                "coverage":{"candidate_observations":self.candidate_observations,
                    "fresh_candidate_observations":self.fresh_candidate_observations,
                    "paired_candidate_observations":self.paired_candidate_observations,
                    "reference_observations":self.reference_observations,
                    "ready_reference_observations":self.ready_reference_observations,
                    "reference_coverage_low_frames":self.reference_coverage_low_frames,
                    "invalid_option_depth":self.invalid_option_depth,
                    "option_sides":self.option_side_counts,
                    "sector_mapping_coverage":self.sectors["coverage"],
                    "identity_quarantined":len(self.plan["quarantine"])},
                "first_receipt":self.first_receipt,"last_receipt":self.last_receipt,
                "underlying_audit":dict(self.book.audit),
                "policies":{name:lane.finish() for name,lane in self.lanes.items()},
                **({"prospective_challenger":{"controls":self.challenger_controls,
                    "policies":{name:lane.finish() for name,lane in self.challenger_lanes.items()},
                    "research_only":True,"profitability_verified":False,"promotion_eligible":False}}
                    if self.challenger_lanes else {}),
                "live_execution":False,"promotion_eligible":False,
                "qualification":"Common observed inputs; paper-only research; missing depth is never fabricated."}
