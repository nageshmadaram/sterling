"""Matched, causal common-universe PHP versus Unified sampled paper experiment.

Both sides use the same original capture, contract selection, capital, top-five
remaining reward/risk ranking, quote clock, portfolio limits, spread, slippage,
fees and sampled stop/target execution. This is a distinct controlled model,
not reproduction of PHP source or of the original ticker exit engine.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date, time
import hashlib
import json
import os
from pathlib import Path
from math import isfinite

from app.services.stepup_unified_paper import PaperLane
from app.services.stepup_unified_correlation import aligned_correlation
from app.services.stepup_dynamic_book import ms
from app.services.strategy_universe import positive
from app.services.stepup_unified_coverage import issues_for_coverage
from scripts.capture_stepup_reference import SYMBOLS
from scripts.capture_stepup_unified_php import guard, RESERVE, MAX_BYTES
from scripts.stepup_research_storage import validate as validate_storage
from scripts.compare_stepup_unified_php_observations import ALIASES, stamp, read_bounded
from scripts.evaluate_stepup_standalone import ReferenceBook
from scripts.run_stepup_unified_research import ORIGINAL_VERSION, read, digest, reproduce, source_commit


def common_keys(session):
    matches=defaultdict(list)
    for identity,key in session.plan["candidates"].items():
        item=session.catalog[key]
        symbol=ALIASES.get(item["symbol"],item["symbol"])
        if symbol in SYMBOLS and key.startswith("BSE:" if symbol=="SENSEX" else "NSE:"):
            matches[symbol].append((key,identity))
    return {items[0][0]:(symbol,items[0][1]) for symbol,items in matches.items() if len(items)==1}


def geometry(row):
    side=row.get("direction")
    if side not in ("BUY","SELL"):
        return False
    px,entry,stop,target=(row.get(k) for k in ("ltp","entry","stop","target"))
    if not all(positive(x) for x in (px,entry,stop,target)):
        return False
    sign=1 if side=="BUY" else -1
    return all(x>0 for x in (sign*(px-stop),sign*(target-px),sign*(entry-stop),sign*(target-entry)))


def rank(rows):
    return sorted(rows,key=lambda r:(-r["reward_risk"],r["economic_id"]))[:5]


def receipt_veto(before,after):
    current={r["key"]:r for r in after}
    result=[]
    for r in before:
        latest=current.get(r["key"])
        if (latest and latest["transitions"]==r["transitions"] and latest["direction"]==r["direction"]):
            result.append(latest)
    return result


class Matched:
    def __init__(self,manifest,reference,summary):
        self.manifest=manifest
        self.settings=manifest["settings"]
        friction=self.settings["friction"]
        if any(friction.get(k) is not None for k in ("premium_entry_filter","premium_trailing","target_extension")):
            raise ValueError("common sampled comparison requires unmodified baseline overlays disabled")
        self.reference=ReferenceBook(date.fromisoformat(manifest["day"]))
        self.snapshots=reference
        self.summary=summary
        self.times=[stamp(r["response_received"]) for r in reference]
        if any(t.date()!=self.reference.day for t in self.times) or self.times!=sorted(self.times):
            raise ValueError("PHP observation chronology/day mismatch")
        if (summary.get("research_only") is not True or summary.get("live_execution") is not False
                or len(reference)!=summary["snapshots"]
                or sum(r.get("complete") is True for r in reference)!=summary["complete_snapshots"]):
            raise ValueError("PHP reference receipt mismatch")
        self.cursor=0
        self.last=None
        self.common=None
        self.lanes={}
        self.counts=Counter()
        self.missing=Counter()
        self.side_counts=Counter()
        self.pre=None

    def advance(self,at):
        while self.cursor<len(self.snapshots) and self.times[self.cursor]<=at:
            r=self.snapshots[self.cursor]
            self.last=self.times[self.cursor]
            if r.get("complete") is True:
                self.reference.observe(r)
            else:
                self.reference.latest.clear()
            self.cursor+=1
        return bool(self.cursor and self.last is not None
                    and self.snapshots[self.cursor-1].get("complete") is True
                    and 0<=(at-self.last).total_seconds()<=30)

    def make_lanes(self,session):
        self.common=common_keys(session)
        if not self.common:
            raise ValueError("no unambiguous common PHP instrument identities")
        for name,lane in session.lanes.items():
            if lane.policy!="unified":
                continue
            for policy in ("unified","php"):
                self.lanes[(policy,name)]=PaperLane("unified",session.limits,
                    slippage_bps=lane.slippage_bps,premium_risk_fraction=lane.risk_fraction,
                    max_spread_fraction=lane.max_spread)
        if not self.lanes:
            raise ValueError("missing frozen Unified execution settings")
        self.sectors={identity:name for name,refs in session.sectors["references"].items() for identity in refs}

    def candidate_rows(self,signals,evaluated,keys,at):
        underlying={self.common[k][0]:signals[k] for k in keys}
        refs=self.reference.rows(underlying,at)
        php=[]
        unified=[]
        for k in keys:
            sym,identity=self.common[k]
            r=refs[sym]
            if r.get("data_eligible") is True and geometry(r):
                php.append({**r,"symbol":k,"key":k,"economic_id":identity,
                            "sector":self.sectors.get(identity)})
        for r in evaluated["qualified_all"]["unified"]:
            if r["key"] in keys and geometry(r) and r.get("data_eligible") is True:
                unified.append(r)
        return {"php":rank(php),"unified":rank(unified)}

    def prepare(self,session,at,signals,evaluated,pairs):
        if self.common is None:
            self.make_lanes(session)
        source_ready=self.advance(at)
        keys={k for k in self.common if self.common[k][0] in self.reference.baseline
              and signals.get(k,{}).get("data_eligible") is True
              and set(pairs.get(k,{}))=={"CE","PE"}}
        self.counts["frames"]+=1
        self.counts["common_candidate_frames"]+=len(self.common)
        self.counts["shared_fresh_pair_frames"]+=len(keys)
        self.counts["php_fresh_frames"]+=int(source_ready)
        self.pre=(pairs,keys,self.candidate_rows(signals,evaluated,keys,at) if source_ready else {"php":[],"unified":[]})

    def receive(self,session,observed,started,receipt,signals,checked,quotes,required):
        if self.pre is None:
            raise ValueError("comparison request missing")
        pairs,prekeys,before=self.pre
        self.pre=None
        ready=self.advance(receipt)
        keys={k for k in prekeys if signals.get(k,{}).get("data_eligible") is True}
        # Gate both policies on a common observable window; an incomplete PHP
        # frame is not evidence that PHP emitted no signal.
        self.counts["shared_receipt_eligible_frames"]+=len(keys) if ready else 0
        # Recheck membership across all qualifying rows, not a new ranking.
        # rank() is applied only at request start. Receipt is veto-only.
        after={"php":[],"unified":[]}
        if ready:
            refs=self.reference.rows({self.common[k][0]:signals[k] for k in keys},receipt)
            for k in keys:
                sym,identity=self.common[k]
                r=refs[sym]
                if r.get("data_eligible") is True and geometry(r):
                    after["php"].append({**r,"symbol":k,"key":k,"economic_id":identity,
                                         "sector":self.sectors.get(identity)})
            after["unified"]=[r for r in checked["qualified_all"]["unified"]
                              if r["key"] in keys and r.get("data_eligible") is True and geometry(r)]
        cache={}
        def correlation(a,b):
            key=tuple(sorted((a,b)))
            if key not in cache:
                cache[key]=aligned_correlation(session.book,session.correlation_keys.get(a),
                    session.correlation_keys.get(b),ms(receipt),session.limits.min_paired_returns)
            return cache[key]
        for policy in ("php","unified"):
            valid=receipt_veto(before[policy],after[policy])
            valid=[r for r in valid if self.common[r["key"]][0] in self.reference.baseline]
            contracts={}
            rows={k:dict(signals[k]) for k in self.common if k in signals}
            admitted=[]
            for r in valid:
                key=r["key"]
                side="CE" if r["direction"]=="BUY" else "PE"
                c=pairs[key][side]
                # Do not invent a quote for a selected contract; require
                # identical contract identity in the actual original request.
                if c["key"] not in required or required[c["key"]]["instrument_token"]!=c["instrument_token"]:
                    self.counts[policy+"_unrecorded_candidate_contracts"]+=1
                    continue
                contracts[key]=c
                rows[key]={**rows[key],**r}
                admitted.append({**r,"decisions":{"unified":{"qualified":True,"reason":"MATCHED_OBSERVED"}}})
                self.side_counts[policy+"_"+side]+=1
            self.counts[policy+"_qualified_frame_observations"]+=len(admitted)
            evaluation={"raw_watches":admitted,"lanes":{"unified":admitted}}
            for (p,name),lane in self.lanes.items():
                if p!=policy:
                    continue
                for key in lane.required_contracts():
                    if key not in required:
                        self.missing[(policy,name)]+=1
                # Same sampled underlying protection for both. No use of
                # original ticker stop outcome in only one comparator.
                lane.step(rows,evaluation,contracts,quotes,observed,started,receipt,correlation=correlation)

    def finish(self,original):
        if self.common is None or self.pre is not None:
            raise ValueError("incomplete matched replay")
        # Account for any remaining PHP rows for full-day coverage; they
        # cannot enter a position after the final original capture frame.
        if self.times:
            self.advance(self.times[-1])
        issues=issues_for_coverage(original)
        if self.summary["reason"]!="SCHEDULED_END" or self.summary["complete_snapshots"]!=self.summary["snapshots"]:
            issues.append("PHP_REFERENCE_PARTIAL")
        if set(self.reference.baseline)!=set(SYMBOLS):
            issues.append("PHP_PREOPEN_BASELINE_INCOMPLETE")
        if len(self.common)!=len(SYMBOLS):
            issues.append("PHP_COMMON_UNIVERSE_PARTIAL")
        if self.counts["php_fresh_frames"]!=self.counts["frames"]:
            issues.append("PHP_REFERENCE_FRAME_COVERAGE_PARTIAL")
        if not self.counts["shared_receipt_eligible_frames"]:
            issues.append("NO_SHARED_ELIGIBLE_FRAMES")
        if self.counts["shared_receipt_eligible_frames"]!=self.counts["common_candidate_frames"]:
            issues.append("SHARED_CANDIDATE_FRAME_COVERAGE_PARTIAL")
        if stamp(original["first_receipt"]).time()>time(9,16) or stamp(original["last_receipt"]).time()<time(15,20):
            issues.append("ORIGINAL_SESSION_WINDOW_PARTIAL")
        if any(self.missing.values()):
            issues.append("ALTERNATE_HELD_OR_PENDING_CONTRACT_UNRECORDED")
        if any(self.counts[p+"_unrecorded_candidate_contracts"] for p in ("php","unified")):
            issues.append("CANDIDATE_CONTRACT_UNRECORDED")
        if original["missing_required_option_quotes"]:
            issues.append("ORIGINAL_OPTION_QUOTES_MISSING")
        results={}
        for (policy,name),lane in self.lanes.items():
            r=lane.finish()
            results.setdefault(name,{})[policy]={
                k:v for k,v in r.items() if k not in ("trades","events")}
            results[name][policy]["unrecorded_held_pending_observations"]=self.missing[(policy,name)]
        for name,lanes in results.items():
            u,p=lanes["unified"],lanes["php"]
            lane_issues=list(issues)
            if u["unresolved_positions"] or p["unresolved_positions"] or u["missing_mark_frames"] or p["missing_mark_frames"]:
                lane_issues.append("INCOMPLETE_POSITION_OR_MARK_EVIDENCE")
            if not u["closed_trades"] or not p["closed_trades"]:
                lane_issues.append("NO_CLOSED_TRADES_IN_ONE_OR_BOTH_LANES")
            lanes["coverage_issues"]=sorted(set(lane_issues))
            lanes["closed_net_delta_descriptive"]=u["net_closed_pnl"]-p["net_closed_pnl"]
            lanes["complete_net_delta"]=None if lane_issues else u["complete_net_pnl"]-p["complete_net_pnl"]
        return {"schema":"stepup-unified-php-common-paper-v1","session_date":self.manifest["day"],
                "source_commit":self.manifest["source_commit"],"common_symbols":sorted(v[0] for v in self.common.values()),
                "php_reference_universe":len(SYMBOLS),"counts":dict(self.counts),"side_frame_counts":dict(self.side_counts),
                "settings":self.settings,"coverage_issues":sorted(set(issues)),"lanes":results,
                "profitability_verified":False,"promotion_eligible":False,"live_execution":False,
                "qualification":"Descriptive common-universe top-five sampled paper model. Identical execution and costs; PHP transitions versus Unified qualifications. Not actual fills, original ticker-exit parity or out-of-sample profitability."}


def main():
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("STERLING_LIVE_EXECUTION=0 required")
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--capture",type=Path,required=True)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--minimum-free-bytes",type=int,required=True)
    a=p.parse_args()
    if a.minimum_free_bytes<RESERVE:
        raise ValueError("card reserve required")
    for path in (a.capture,a.reference):
        validate_storage(path, exists=True)
    guard(a.output,a.minimum_free_bytes)
    manifest=read(a.capture/"manifest.json")
    original=read(a.capture/"report.json")
    if manifest["schema"]!=ORIGINAL_VERSION or manifest["source_commit"]!=source_commit() or original.get("capture_completed") is not True:
        raise ValueError("completed original pinned capture required")
    raw=read_bounded(a.reference/"snapshots.jsonl",MAX_BYTES)
    summary_raw=read_bounded(a.reference/"summary.json",65536)
    if raw and not raw.endswith(b"\n"):
        raise ValueError("incomplete PHP observation line")
    comparison=Matched(manifest,[json.loads(line) for line in raw.splitlines()],json.loads(summary_raw))
    replay=reproduce(a.capture,completed=True,comparison=comparison)
    if replay!=original or read(a.capture/"report.json")!=original:
        raise ValueError("frozen original report not exactly reproduced")
    result=comparison.finish(original)
    result.update(original_report_sha256=digest(a.capture/"report.json"),
                  manifest_sha256=original["manifest_sha256"],frames_sha256=original["frames_sha256"],
                  reference_sha256=hashlib.sha256(raw).hexdigest(),
                  reference_summary_sha256=hashlib.sha256(summary_raw).hexdigest())
    if (digest(a.reference/"snapshots.jsonl")!=result["reference_sha256"]
            or digest(a.reference/"summary.json")!=result["reference_summary_sha256"]):
        raise ValueError("PHP reference changed during replay")
    guard(a.output,a.minimum_free_bytes)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,sort_keys=True,allow_nan=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    print("UNIFIED_PHP_COMMON_PAPER=COMPLETE PROFITABILITY_VERIFIED=FALSE",flush=True)


if __name__=="__main__":
    main()
