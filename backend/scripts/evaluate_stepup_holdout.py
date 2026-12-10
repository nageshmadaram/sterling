"""Fixed-session prospective evaluation of the frozen primary versus PHP.

A local protocol digest detects accidental modifications; it does not attest
when the protocol was created or that captures are independently authentic.
All planned dates must be accounted for. No strategy choice from test data,
no dropping losing/zero-trade/missing days, no compounding assumption.
"""
import argparse
from datetime import date,datetime
import hashlib,json,re
from math import isfinite,comb
from pathlib import Path
from statistics import mean,median
from zoneinfo import ZoneInfo
from scripts.compare_stepup_unified_results import LEAD,BPS,require
from scripts.stepup_next_reference_comparator import NAME

MIN_SESSIONS=20
CAPITAL=20000
IST=ZoneInfo("Asia/Kolkata")


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()


def freeze(days,commit,now):
    dates=[date.fromisoformat(d) for d in days]
    require(len(dates)>=MIN_SESSIONS and dates==sorted(set(dates)),"at least 20 distinct sorted planned dates")
    require(now.tzinfo is not None and dates[0]>now.astimezone(IST).date(),"planned sessions must be future dates")
    require(re.fullmatch(r"[0-9a-f]{40}",commit) is not None,"full frozen commit SHA required")
    body={"schema":1,"frozen_at":now.astimezone(IST).isoformat(),"source_commit":commit,
          "days":days,"capital":CAPITAL,"bps":list(BPS),"primary":LEAD,"benchmark":NAME,
          "qualification":"Locally declared protocol; timestamp not independently attested."}
    return {"protocol":body,"sha256":fingerprint(body)}


def validate(doc):
    p=doc["protocol"]
    require(doc["sha256"]==fingerprint(p),"modified protocol")
    require(p==freeze(p["days"],p["source_commit"],datetime.fromisoformat(p["frozen_at"]))["protocol"],
            "unexpected protocol fields or parameters")
    return p


def closed_net(p):
    if p["unresolved_positions"]!=0:
        raise ValueError("unresolved position")
    net=p["complete_net_pnl"]
    if p["closed_trades"]==0 and net is None and p["net_closed_pnl"]==0:
        return 0.0
    require(type(net) in (int,float) and isfinite(net) and net==p["net_closed_pnl"],"invalid complete session net")
    return net


def metrics(daily):
    deltas=[r["delta"] for r in daily]
    wins=sum(d>0 for d in deltas)
    losses=sum(d<0 for d in deltas)
    n=wins+losses
    sign_p=min(1.,2*sum(comb(n,k) for k in range(min(wins,losses)+1))/2**n) if n else None
    equity=peak=drawdown=0.
    for r in daily:
        equity+=r["next"]
        peak=max(peak,equity)
        drawdown=max(drawdown,peak-equity)
    return {"sessions":len(daily),"next_net":round(sum(r["next"] for r in daily),2),
            "php_net":round(sum(r["php"] for r in daily),2),"net_delta":round(sum(deltas),2),
            "mean_daily_delta":round(mean(deltas),2),"median_daily_delta":round(median(deltas),2),
            "outperformance_days":wins,"underperformance_days":losses,"tie_days":len(daily)-n,
            "next_session_close_drawdown":round(drawdown,2),
            "descriptive_sign_test_p":sign_p,
            "sign_test_assumption":"Independent daily signs under null; serial dependence may invalidate inference."}


def evaluate(protocol,reports):
    p=validate(protocol)
    days=p["days"]
    require(set(reports)<=set(days),"unplanned session supplied")
    issues=[]
    daily={str(b):[] for b in BPS}
    fingerprints=set()
    scope=None
    for day in days:
        d=reports.get(day)
        if d is None:
            issues.append({"day":day,"reason":"MISSING_SESSION"})
            continue
        try:
            m=d["manifest"]
            require(m["day"]==day and m["source_commit"]==p["source_commit"] and m["capital_per_policy"]==p["capital"],"frozen manifest mismatch")
            require(m["input_mode"]=="PAIRED_BENCHMARK_ISOLATED" and m["account_scope_status"]=="MATCHED_CAPTURE_METADATA_AND_TAPE_FILENAME" and bool(m["account_scope"]),"account or benchmark scope unavailable")
            require(scope is None or scope==m["account_scope"],"account scope changed")
            require(d["live_execution"] is False and d["promotion_eligible"] is False and d["php_comparison_qualified"] is True and not d["capture_issues"],"session coverage or integrity failed")
            fp=fingerprint(m["input_sha256"])
            require(fp not in fingerprints,"duplicate market evidence")
            require(set(d["scenarios"])==set(map(str,BPS)),"missing cost scenario")
            day_rows={}
            for b in BPS:
                policies=d["scenarios"][str(b)]["policies"]
                a,c=closed_net(policies[LEAD]),closed_net(policies[NAME])
                day_rows[str(b)]={"day":day,"next":a,"php":c,"delta":round(a-c,2)}
            scope=m["account_scope"]
            fingerprints.add(fp)
            for b,row in day_rows.items():
                daily[b].append(row)
        except (ValueError,KeyError,TypeError) as exc:
            issues.append({"day":day,"reason":str(exc)})
    complete=not issues and all(len(v)==len(days) for v in daily.values())
    return {"protocol_sha256":protocol["sha256"],"planned_sessions":len(days),
            "qualified_sessions":len(daily[str(BPS[0])]),"issues":issues,
            "daily":daily,"fixed_sample_metrics":{b:metrics(rows) for b,rows in daily.items()} if complete else None,
            "status":"FIXED_SAMPLE_COMPLETE_RESEARCH_ONLY" if complete else "INCOMPLETE_FIXED_SAMPLE",
            "promotion_eligible":False,"live_execution":False,
            "qualification":"No compounding, actual fills, external timestamp attestation or authorization. Session-close drawdown omits intraday losses."}


def write_new(path,value):
    with path.open("x",encoding="utf-8") as fh:
        json.dump(value,fh,indent=2,allow_nan=False)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="command",required=True)
    fr=sub.add_parser("freeze")
    fr.add_argument("--days",nargs="+",required=True)
    fr.add_argument("--commit",required=True)
    fr.add_argument("--output",type=Path,required=True)
    ev=sub.add_parser("evaluate")
    ev.add_argument("--protocol",type=Path,required=True)
    ev.add_argument("--reports",type=Path,required=True,help="Directory with YYYY-MM-DD/unified-results.json")
    ev.add_argument("--output",type=Path,required=True)
    a=ap.parse_args()
    if a.command=="freeze":
        write_new(a.output,freeze(a.days,a.commit,datetime.now(IST)))
    else:
        doc=json.loads(a.protocol.read_text())
        p=validate(doc)
        reports={}
        for day in p["days"]:
            path=a.reports/day/"unified-results.json"
            if path.is_file():
                reports[day]=json.loads(path.read_text())
        write_new(a.output,evaluate(doc,reports))


if __name__=="__main__":
    main()
