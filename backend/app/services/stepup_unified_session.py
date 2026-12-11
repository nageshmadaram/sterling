"""Shared causal session driver for six Unified paper comparison policies.

Call observe_underlyings with actual broker snapshots. Capture the contract
keys returned by option_request, including previously held/pending contracts,
then call receive_options. A collector/replay must preserve both clocks.
"""
from datetime import date, time
from app.services.stepup_dynamic_book import DynamicSnapshotBook, ms
from app.services.stepup_market_breadth import scanner_plan, sector_plan, summarize_breadth, Regime, sector_watches
from app.services.stepup_unified import evaluate, POLICIES
from app.services.stepup_unified_options import select_pair, index_master, preview
from app.services.stepup_unified_paper import PaperLane
from app.services.stepup_unified_correlation import aligned_correlation


class UnifiedPaperSession:
    def __init__(self, day, catalog, master, selected, segments, limits, *, slippage_scenarios=None, **friction):
        self.day=date.fromisoformat(day)
        self.catalog,self.master,self.segments=catalog,index_master(master),segments
        self.plan=scanner_plan(catalog,selected,segments=segments)
        self.sectors=sector_plan(catalog,self.plan)
        self.book=DynamicSnapshotBook(day,self.plan["scan_keys"])
        self.market=Regime()
        self.sector_regimes={}
        self.trackers={}
        self.limits=limits
        self.correlation_keys={**self.plan['candidates'],**self.plan['references']}
        if slippage_scenarios is None:
            self.lanes={p:PaperLane(p,limits,**friction) for p in POLICIES}
        else:
            if "slippage_bps" in friction or not isinstance(slippage_scenarios,list) or not slippage_scenarios:
                raise ValueError("specify either one slippage rate or explicit scenarios")
            if any(type(v) not in (int,float) or not 0<=v<=100 for v in slippage_scenarios) or len(set(slippage_scenarios))!=len(slippage_scenarios):
                raise ValueError("invalid or duplicate slippage scenarios")
            self.lanes={f"{p}@{bps:g}bps":PaperLane(p,limits,slippage_bps=bps,**friction)
                        for bps in sorted(slippage_scenarios) for p in POLICIES}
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

    def observe_underlyings(self, quotes, receipt):
        if self.finished or self.pending_frame is not None:
            raise ValueError("previous frame incomplete or session finalized")
        if receipt.tzinfo is None or receipt.date()!=self.day or ms(receipt)<=self.last_option_receipt:
            raise ValueError("invalid underlying receipt")
        if not time(9,15)<=receipt.time()<time(15,30):
            raise ValueError("outside regular equity session")
        filtered={k:v for k,v in quotes.items() if k in self.catalog and isinstance(v,dict)
                  and v.get("instrument_token")==self.catalog[k]["instrument_token"]}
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
        evaluated=evaluate(rows,self.plan,self.sectors,market,sectors,trackers=self.trackers,at=ms(receipt),top_n=None)
        selected={}
        required={}
        def add(c):
            k=c["key"]
            if k in required and required[k]["instrument_token"]!=c["instrument_token"]:
                raise ValueError("contract key identity conflict")
            required[k]=c
        # Policy-independent baseline: both sides for each fresh candidate.
        # The policy lanes may request additional held/pending contracts.
        self.candidate_observations+=len(self.plan["candidates"])
        for identity,key in sorted(self.plan["candidates"].items()):
            row=rows.get(key,{})
            if not row.get("data_eligible"):
                continue
            self.fresh_candidate_observations+=1
            pair=select_pair(self.catalog[key],row.get("ltp"),self.master,self.day,self.segments)
            self.paired_candidate_observations+=int(set(pair)=={"CE","PE"})
            for contract in pair.values():
                add(contract)
            side="CE" if row.get("direction")=="BUY" else "PE" if row.get("direction")=="SELL" else None
            if side in pair:
                selected[key]=pair[side]
        for lane in self.lanes.values():
            for c in lane.required_contracts().values():
                add(c)
        self.pending_frame=(receipt,rows,evaluated,selected,required)
        return sorted(required)

    def receive_options(self, quotes, started, receipt):
        if self.pending_frame is None or self.finished:
            raise ValueError("missing underlying frame")
        if started.tzinfo is None or receipt.tzinfo is None:
            raise ValueError("explicit option receipt clocks required")
        observed,rows,evaluated,selected,required=self.pending_frame
        if not (observed<=started<=receipt and receipt.date()==started.date()==self.day
                and ms(started)>self.last_option_receipt):
            raise ValueError("noncausal option frame")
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
        checked=evaluate(current,self.plan,self.sectors,market,sectors,trackers=self.trackers,at=ms(observed),top_n=None)
        # Receipt checks are veto-only. A newly admitted candidate cannot
        # exploit a quote that was requested before it qualified.
        by_key={r["symbol"]:r for r in checked["raw_watches"]}
        admitted=[]
        for r in evaluated["raw_watches"]:
            latest=by_key.get(r["symbol"])
            if not latest or latest["transitions"]!=r["transitions"]:
                continue
            decisions={p:{"qualified":r["decisions"][p]["qualified"] and latest["decisions"][p]["qualified"],
                          "reason":latest["decisions"][p]["reason"]} for p in POLICIES}
            admitted.append({**latest,"decisions":decisions})
        kept={r["symbol"]:r for r in admitted}
        checked["raw_watches"]=admitted
        checked["lanes"]={p:[kept[r["symbol"]] for r in evaluated["lanes"][p]
                             if r["symbol"] in kept and kept[r["symbol"]]["decisions"][p]["qualified"]]
                          for p in POLICIES}
        cache={}
        def correlation(a,b):
            pair=tuple(sorted((a,b)))
            if pair not in cache:
                cache[pair]=aligned_correlation(self.book,self.correlation_keys.get(a),
                    self.correlation_keys.get(b),ms(receipt),self.limits.min_paired_returns)
            return cache[pair]
        for lane in self.lanes.values():
            lane.step(current,checked,selected,quotes,observed,started,receipt,correlation=correlation)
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
                "live_execution":False,"promotion_eligible":False,
                "qualification":"Common observed inputs; paper-only research; missing depth is never fabricated."}
