"""Account-isolated, read-only summary of operator-published Unified research."""
import asyncio
from datetime import date, datetime, time
import json
from math import isclose
import os
import re
import stat
from zoneinfo import ZoneInfo
from app.core.state_paths import state_path
from app.services import stepup_signals, stepup_tape
from app.services.stepup_unified import POLICIES
from app.services.stepup_unified_portfolio import number
from app.services.stepup_unified_coverage import validate_coverage, issues_for_coverage

IST=ZoneInfo("Asia/Kolkata")
MAX_BYTES=1024*1024
COUNTS=("closed_trades","unresolved_positions","mark_frames","missing_mark_frames","peak_positions")
METRICS=("net_closed_pnl","complete_net_pnl","net_expectancy","profit_factor","win_rate",
         "closed_trade_drawdown","observed_mark_drawdown","complete_mark_drawdown","peak_cash_committed","modeled_charges")


def validate_policy_reconciliation(row,frames,issues):
    """Reject internally contradictory paper performance summaries."""
    closed=row["closed_trades"]
    net=row["net_closed_pnl"]
    charges=row["modeled_charges"]
    if not number(net) or not number(charges) or charges<0:
        raise ValueError("invalid closed P&L or charges")
    if row["mark_frames"]+row["missing_mark_frames"]!=frames:
        raise ValueError("mark frames do not reconcile")
    if closed:
        if not number(row["net_expectancy"]) or not isclose(row["net_expectancy"],net/closed,rel_tol=1e-9,abs_tol=1e-8):
            raise ValueError("net expectancy does not reconcile")
        if not number(row["win_rate"]):
            raise ValueError("missing trade win rate")
    elif net!=0 or charges!=0 or any(row[k] is not None for k in ("net_expectancy","win_rate","profit_factor")):
        raise ValueError("zero trades cannot establish performance")
    if row["unresolved_positions"]:
        if row["complete_net_pnl"] is not None or "UNRESOLVED_PAPER_POSITIONS" not in issues:
            raise ValueError("unresolved position mislabeled")
    elif row["complete_net_pnl"]!=net:
        raise ValueError("complete net P&L does not reconcile")
    if row["missing_mark_frames"]:
        if row["complete_mark_drawdown"] is not None or "MISSING_LIQUIDATION_MARKS" not in issues:
            raise ValueError("missing marks mislabeled")
    elif row["complete_mark_drawdown"]!=row["observed_mark_drawdown"]:
        raise ValueError("complete mark drawdown does not reconcile")


def validate_summary(doc,day,scope):
    if (not isinstance(doc,dict) or doc.get("schema")!="stepup-unified-summary-v2"
            or doc.get("day")!=day or doc.get("account_scope")!=scope
            or doc.get("live_execution") is not False or doc.get("promotion_eligible") is not False
            or doc.get("research_only") is not True or doc.get("actionable") is not False
            or not isinstance(doc.get("capture_issues"),list)
            or any(not isinstance(v,str) for v in doc["capture_issues"])
            or not re.fullmatch(r"[0-9a-f]{40}",doc.get("source_commit") or "")
            or not re.fullmatch(r"[0-9a-f]{64}",doc.get("frames_sha256") or "")):
        raise ValueError("invalid Unified artifact identity")
    for k in ("frames","requested_option_quotes","missing_required_option_quotes"):
        if type(doc.get(k)) is not int or doc[k]<0:
            raise ValueError("invalid coverage")
    if doc["frames"]==0:
        raise ValueError("empty report")
    validate_coverage(doc.get("coverage"),doc["frames"],doc["requested_option_quotes"],doc["missing_required_option_quotes"])
    source=doc.get("signal_source","experimental")
    if source not in ("original","experimental"):
        raise ValueError("invalid signal source")
    policies=POLICIES+("sectoral",) if source=="original" else POLICIES
    if source=="original":
        for k in ("ticker_supported","ticker_seeded","ticker_observations","ticker_rejected","ticker_blocked_frames"):
            if type(doc.get(k)) is not int or doc[k]<0:
                raise ValueError("invalid ticker coverage")
        if (doc["ticker_seeded"]>doc["ticker_supported"] or
                doc["ticker_rejected"]>doc["ticker_observations"] or
                doc["ticker_blocked_frames"]>doc["frames"] or
                not isinstance(doc.get("ticker_unsupported"),dict)):
            raise ValueError("inconsistent ticker coverage")
        # Older immutable reports did not record path invalidations. Accept
        # those as legacy evidence, not as evidence of zero invalidations.
        fields={"ticker_invalid_seeded","ticker_invalid_paths"}
        if fields & doc.keys():
            invalid=doc.get("ticker_invalid_paths")
            count=doc.get("ticker_invalid_seeded")
            if (not isinstance(invalid,dict) or type(count) is not int
                    or not 0<=count<=doc["ticker_seeded"]
                    or not count<=len(invalid)<=doc["ticker_supported"]
                    or len(invalid)-count>doc["ticker_supported"]-doc["ticker_seeded"]
                    or any(not isinstance(k,str) or not k or
                           not isinstance(v,str) or not v for k,v in invalid.items())):
                raise ValueError("inconsistent original ticker path coverage")
    if not set(issues_for_coverage(doc))<=set(doc["capture_issues"]):
        raise ValueError("missing coverage warnings")
    if not isinstance(doc.get("policies"),dict) or not doc["policies"] or len(doc["policies"])>707:
        raise ValueError("invalid policy set")
    grouped={}
    for name,row in doc["policies"].items():
        p,sep,suffix=name.partition("@")
        if p not in policies or not isinstance(row,dict):
            raise ValueError("invalid policy identity")
        bps=row.get("slippage_bps")
        if not number(bps) or not 0<=bps<=100 or (sep and suffix!=f"{bps:g}bps"):
            raise ValueError("invalid scenario identity")
        if p in grouped.setdefault(bps,set()):
            raise ValueError("duplicate comparison lane")
        grouped[bps].add(p)
        for k in COUNTS:
            if type(row.get(k)) is not int or row[k]<0:
                raise ValueError("invalid count")
        for k in METRICS:
            if k not in row or (row[k] is not None and not number(row[k])):
                raise ValueError("invalid metric")
        if row["win_rate"] is not None and not 0<=row["win_rate"]<=1:
            raise ValueError("invalid win rate")
        validate_policy_reconciliation(row,doc["frames"],doc["capture_issues"])
    if any(v!=set(policies) for v in grouped.values()):
        raise ValueError("incomplete comparison lanes")
    return doc


def load(day,scope):
    if date.fromisoformat(day).isoformat()!=day or not re.fullmatch(r"[0-9a-f]{24}",scope):
        raise ValueError("invalid report identity")
    fd=os.open(state_path("data"),os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in ("stepup-unified",scope):
            nxt=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd)
            fd=nxt
        child=os.open(day+".json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(child,"rb") as f:
            st=os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size>MAX_BYTES:
                raise ValueError("invalid report file")
            data=f.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES:
            raise ValueError("report too large")
        return validate_summary(json.loads(data),day,scope)
    finally:
        os.close(fd)


async def get_history(user,day,account_id):
    empty={"session_date":day,"report":None,"reason":None,"live_execution":False,"actionable":False}
    acct,reason=stepup_signals._connection_reason(user)
    if acct is None or str(acct.id)!=account_id:
        return {**empty,"reason":reason or "ACCOUNT_CHANGED"}
    try:
        d=date.fromisoformat(day)
        now=datetime.now(IST)
        if d.isoformat()!=day or d>now.date() or (d==now.date() and now.time()<time(15,30)):
            return {**empty,"reason":"COMPLETED_SESSION_REQUIRED"}
        scope=stepup_tape.scope_digest(user.user_id,str(acct.id))
        doc=await asyncio.to_thread(load,day,scope)
    except FileNotFoundError:
        return {**empty,"reason":"UNIFIED_REPORT_NOT_PUBLISHED"}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {**empty,"reason":"UNIFIED_REPORT_UNAVAILABLE"}
    current,_=stepup_signals._connection_reason(user)
    if current is None or str(current.id)!=account_id:
        return {**empty,"reason":"ACCOUNT_CHANGED"}
    return {**empty,"report":{k:v for k,v in doc.items() if k!="account_scope"}}
