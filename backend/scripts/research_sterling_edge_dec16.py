"""Sterling Edge: frozen first-session descriptive replay, not a trading runtime.

Uses recorded Unified quotes only. No broker, DB, scheduler, or order calls.
E0 = existing rolling breakout + near ATM + five-minute exit.
E1 = same entries where prior mid improved by at least the current spread.
E2 = E1 with sampled early underlying invalidation / 10% premium-loss exit.
Independent one-lot events, NOT an account-equity or portfolio backtest.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, time
from hashlib import sha256
import json
import math
import os
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

from app.services.strategy_universe import discover, selected_keys, validate_config
from app.services.stepup_market_breadth import scanner_plan
from app.services.stepup_dynamic_book import DynamicSnapshotBook
from app.services.stepup_unified_options import index_master, select_pair, preview
from app.services.snapback_costs_v2 import statutory_charges_v2, COST_SCHEDULE_VERSION_V2

IST = ZoneInfo("Asia/Kolkata")
DAY = "2026-12-16"
HOLD = 300
EXIT_GRACE = 60
BPS = (0, 25, 50)
SCHEMAS = {"stepup-unified-observations-v4", "stepup-unified-original-ticker-v1"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def clock(s):
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError("missing receipt timezone")
    return t.astimezone(IST)


def choose(root, day):
    candidates = []
    for p in root.rglob("manifest.json"):
        if day not in str(p.parent):
            continue
        m = read(p)
        if m.get("day") == day and m.get("schema") in SCHEMAS:
            if all((p.parent / x).is_file() for x in ("master.json", "frames.jsonl", "report.json")):
                if read(p.parent / "report.json").get("capture_completed") is True:
                    candidates.append(p.parent)
    if len(candidates) != 1:
        raise ValueError("expected exactly one completed capture; use --capture explicitly. Candidates: " + str(candidates))
    return candidates[0]


def charge(c, side, price):
    return statutory_charges_v2(exchange=c["exchange"], segment="OPTIONS", side=side,
                                price=price, quantity=c["lot_size"])["total"]


def trade_pnl(event, exit_quote, bps):
    c = event["contract"]
    entry = event["ask"] * (1 + bps / 10000)
    exit_ = exit_quote["bid"] * (1 - bps / 10000)
    gross = (exit_ - entry) * c["lot_size"]
    fees = charge(c, "BUY", entry) + charge(c, "SELL", exit_)
    return {"gross": gross, "fees": fees, "net": gross - fees,
            "cash": entry*c["lot_size"] + charge(c, "BUY", entry)}


def quote_depth(c, quotes, receipt):
    q = preview(c, quotes.get(c["key"]), receipt, slippage_bps=0)
    return q if q["status"] == "OBSERVED_DEPTH" else None


def confirmation(previous, current, at):
    if previous is None:
        return "UNKNOWN"
    t, mid = previous
    age = at - t
    if not 10 <= age <= 60:
        return "UNKNOWN"
    return "PASS" if (current["bid"] + current["ask"]) / 2 - mid >= current["ask"] - current["bid"] else "REJECT"


def metrics(events, field, bps):
    closed = [trade_pnl(e, e[field], bps) for e in events if e[field] is not None]
    nets = [x["net"] for x in closed]
    winners = [x for x in nets if x > 0]
    losers = [x for x in nets if x < 0]
    return {"entries": len(events), "closed": len(nets), "unresolved": len(events)-len(nets),
            "closed_net_pnl_inr": round(sum(nets), 2),
            "complete_net_pnl_inr": round(sum(nets), 2) if events and len(nets)==len(events) else None,
            "gross_pnl_inr": round(sum(x["gross"] for x in closed), 2),
            "fees_inr": round(sum(x["fees"] for x in closed), 2),
            "win_rate_pct": round(100*len(winners)/len(nets), 2) if nets else None,
            "mean_net_inr": round(mean(nets), 2) if nets else None,
            "avg_win_inr": round(mean(winners), 2) if winners else None,
            "avg_loss_inr": round(mean(losers), 2) if losers else None,
            "max_one_lot_cash_inr": round(max((trade_pnl(e, {"bid":e["ask"]}, bps)["cash"] for e in events), default=0), 2)}


def replay(root, day):
    paths = {n: root/n for n in ("manifest.json", "master.json", "frames.jsonl", "report.json")}
    hashes = {n:digest(p) for n,p in paths.items()}
    m, receipt = read(paths["manifest.json"]), read(paths["report.json"])
    if (m.get("schema") not in SCHEMAS or m.get("day") != day or m.get("live_execution") is not False
            or receipt.get("capture_completed") is not True
            or m.get("master_sha256") != hashes["master.json"]
            or receipt.get("manifest_sha256") != hashes["manifest.json"]
            or receipt.get("frames_sha256") != hashes["frames.jsonl"]):
        raise ValueError("capture provenance / completion / digest mismatch")
    master = read(paths["master.json"])
    catalog = discover(master, [], date.fromisoformat(day))
    config = validate_config(m["config"])
    plan = scanner_plan(catalog, selected_keys(catalog, config), segments=config["segments"])
    keys = sorted(set(plan["candidates"].values()))
    if not keys:
        raise ValueError("no eligible captured universe")
    master_index = index_master(master)
    contract_map = {}
    for r in master:
        if r.get("instrument_type") not in ("CE","PE") or r.get("exchange") not in ("NFO","BFO"):
            continue
        if type(r.get("lot_size")) is not int or r["lot_size"] <= 0:
            continue
        if type(r.get("instrument_token")) is not int:
            continue
        k = r["exchange"] + ":" + r["tradingsymbol"]
        contract_map[k] = {"key":k, "exchange":r["exchange"], "side":r["instrument_type"],
                           "lot_size":r["lot_size"], "instrument_token":r["instrument_token"]}
    book = DynamicSnapshotBook(day, keys)
    counts, seen, prev, active, events = Counter(), set(), {}, {}, []
    observed_keys = set()
    prior_end = clock(m["master_received"])
    first = last = None
    with paths["frames.jsonl"].open(encoding="utf-8") as f:
        for i,line in enumerate(f,1):
            if not line.endswith("\n"):
                raise ValueError("truncated capture")
            r = json.loads(line)
            us, ut, os_, ot = [clock(r[k]) for k in ("underlying_started","underlying_received","option_started","option_received")]
            if (r["sequence"] != i or not prior_end <= us <= ut <= os_ <= ot
                    or ot.date().isoformat() != day or ut.date().isoformat() != day
                    or r["underlying_usable"] is not ((ut-us).total_seconds()<=10)):
                raise ValueError("invalid frame chronology/sequence")
            prior_end = ot
            first = first or ut
            last = ot
            counts["frames"] += 1
            at = ot.timestamp()
            requested = r["requested_options"]
            if not isinstance(requested,list) or len(requested)!=len(set(requested)):
                raise ValueError("ambiguous option request")
            quotes = {k:v for k,v in r["options"].items() if k in requested}
            counts["requested_option_quotes"] += len(requested)
            counts["returned_option_quotes"] += len(quotes)
            u = {k:v for k,v in r["underlyings"].items() if r["underlying_usable"] and k in keys
                 and isinstance(v,dict) and v.get("instrument_token")==catalog[k]["instrument_token"]}
            book.observe(u, ut)
            pre, current = book.rows(ut), book.rows(ot)
            observed_keys.update(k for k,v in pre.items() if v["data_eligible"])
            counts["fresh_underlying_frames"] += sum(x["data_eligible"] for x in pre.values())
            depths = {}
            for k in quotes:
                if k in contract_map:
                    d = quote_depth(contract_map[k],quotes,ot)
                    if d:
                        depths[k] = d
            counts["valid_option_depth_frames"] += len(depths)
            # Positions can use only their original contract; never substitute a new ATM.
            for k,e in list(active.items()):
                age = at-e["at"]
                d = depths.get(e["contract"]["key"])
                if not d:
                    counts["missing_held_quote_frames"] += 1
                urow = current[k]
                if e["early_due"] is None:
                    invalid = urow["data_eligible"] and e["sign"]*(urow["ltp"]-e["stop"])<=0
                    premium_loss = d is not None and d["bid"]<=e["ask"]*.90
                    if invalid or premium_loss:
                        e["early_due"] = at
                        e["early_reason"] = "UNDERLYING_INVALIDATION" if invalid else "PREMIUM_LOSS"
                due = min(e["at"]+HOLD, e["early_due"] if e["early_due"] is not None else math.inf)
                for field,deadline in (("fixed_exit",e["at"]+HOLD),("early_exit",due)):
                    if e[field] is None and deadline<=at<=deadline+EXIT_GRACE and d and ot.time()<time(15,30):
                        e[field] = {"bid":d["bid"],"received":ot.isoformat(),"holding_s":age}
                if age>HOLD+EXIT_GRACE or (e["fixed_exit"] and e["early_exit"]):
                    del active[k]
            # Decision uses only underlying information available at request,
            # and rechecks freshness/identity at the option receipt.
            for k in keys:
                x,y = pre[k],current[k]
                if x["status"]!="WATCH" or not y["data_eligible"] or y["status"]!="WATCH":
                    continue
                identity = (k,x["transitions"],x["trigger_time"])
                if identity in seen or x["direction"]!=y["direction"] or x["transitions"]!=y["transitions"]:
                    continue
                seen.add(identity)
                counts["unique_breakout_signals"] += 1
                if k in active:
                    counts["skipped_overlap"] += 1
                    continue
                if ot.time()>=time(15,0):
                    counts["skipped_late"] += 1
                    continue
                side = "CE" if x["direction"]=="BUY" else "PE"
                pair = select_pair(catalog[k],x["ltp"],master_index,date.fromisoformat(day),config["segments"])
                c = pair.get(side)
                if not c or c["key"] not in requested:
                    counts["unrecorded_candidate_contract"] += 1
                    continue
                d = depths.get(c["key"])
                if not d or contract_map[c["key"]]["instrument_token"]!=c["instrument_token"]:
                    counts["missing_or_invalid_candidate_depth"] += 1
                    continue
                if d["spread_fraction"]>.05:
                    counts["skipped_wide_spread"] += 1
                    continue
                cf = confirmation(prev.get(c["key"]),d,at)
                counts["confirmation_"+cf.lower()] += 1
                e = {"symbol":k,"side":side,"contract":c,"entry_time":ot.isoformat(),"at":at,
                     "ask":d["ask"],"bid":d["bid"],"stop":x["stop"],"sign":1 if side=="CE" else -1,
                     "confirmation":cf,"fixed_exit":None,"early_exit":None,"early_due":None,"early_reason":"TIME"}
                events.append(e)
                active[k] = e
            for k,d in depths.items():
                prev[k] = (at,(d["bid"]+d["ask"])/2)
    if not counts["frames"] or receipt.get("frames") != counts["frames"]:
        raise ValueError("frame count mismatch")
    if any(digest(p)!=hashes[n] for n,p in paths.items()):
        raise ValueError("capture changed during replay")
    eligible = [e for e in events if e["confirmation"]=="PASS"]
    common = [e for e in eligible if e["fixed_exit"] and e["early_exit"]]
    scenarios = {}
    for bps in BPS:
        scenarios[str(bps)] = {"E0_breakout":metrics(events,"fixed_exit",bps),
          "E1_confirmed":metrics(eligible,"fixed_exit",bps), "E2_early_exit":metrics(eligible,"early_exit",bps),
          "matched_E1_E2_closed":len(common),
          "matched_E2_minus_E1_inr":round(sum(trade_pnl(e,e["early_exit"],bps)["net"]-trade_pnl(e,e["fixed_exit"],bps)["net"] for e in common),2) if common else None}
    issues = []
    if first.time()>time(9,16) or last.time()<time(15,20):
        issues.append("PARTIAL_SESSION_WINDOW")
    if counts["unrecorded_candidate_contract"] or counts["missing_or_invalid_candidate_depth"]:
        issues.append("MISSING_ENTRY_EVIDENCE")
    if counts["confirmation_unknown"]:
        issues.append("CONFIRMATION_HISTORY_UNAVAILABLE")
    if any(e["fixed_exit"] is None or e["early_exit"] is None for e in events):
        issues.append("UNRESOLVED_EXIT_EVIDENCE")
    if counts["missing_held_quote_frames"]:
        issues.append("HELD_CONTRACT_QUOTE_GAPS")
    if not events:
        issues.append("NO_EXECUTABLE_ENTRIES")
    return {"schema":"sterling-edge-dec16-exploratory-v1","day":day,"source_commit":m["source_commit"],
            "hashes":hashes,"first_receipt":first.isoformat(),"last_receipt":last.isoformat(),
            "universe":len(keys),"observed_universe":len(observed_keys),"counts":dict(counts),
            "cost_schedule":COST_SCHEDULE_VERSION_V2,"coverage_issues":issues,
            "scenarios_slippage_bps_per_side":scenarios,
            "side_counts":dict(Counter(e["side"] for e in events)),
            "early_exit_reasons":dict(Counter(e["early_reason"] for e in eligible if e["early_exit"])),
            "qualification":"Independent one-lot sampled event replay, not capital-constrained portfolio returns. Same-day exploratory, not OOS. No full-chain or Greek/IV claims.",
            "profitability_verified":False,"promotion_eligible":False,"live_execution":False}


def main():
    if os.environ.get("STERLING_LIVE_EXECUTION")!="0":
        raise SystemExit("STERLING_LIVE_EXECUTION=0 required")
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--capture",type=Path)
    g.add_argument("--discover",type=Path)
    p.add_argument("--day",default=DAY)
    p.add_argument("--output",type=Path,required=True)
    a = p.parse_args()
    root = a.capture or choose(a.discover,a.day)
    result = replay(root,a.day)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))


if __name__=="__main__":
    main()
