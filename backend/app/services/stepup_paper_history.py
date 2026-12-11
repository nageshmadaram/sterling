"""Local operator-published historical paper results; never actionable."""
import asyncio
from datetime import date,datetime,time
import json,os,re,stat
from math import isfinite
from zoneinfo import ZoneInfo
from app.core.state_paths import state_path
from app.services import stepup_signals,stepup_tape

IST=ZoneInfo("Asia/Kolkata")
PRIMARY="exhaustion_initial_quote_v1"
MAX_BYTES=2*1024*1024


def validate_report(doc,day,scope):
    if (doc.get("schema")!=1 or doc.get("session_date")!=day or doc.get("account_scope")!=scope
            or doc.get("policy")!=PRIMARY or doc.get("research_only") is not True
            or doc.get("actionable") is not False or doc.get("live_execution") is not False
            or doc.get("profitability_verified") is not False
            or doc.get("slippage_bps_per_side")!=25
            or not isinstance(doc.get("capture_issues"),list)
            or not all(isinstance(x,str) for x in doc["capture_issues"])
            or not re.fullmatch(r"[0-9a-f]{40}",doc.get("source_commit") or "")
            or not isinstance(doc.get("cards"),list) or len(doc["cards"])>2000):
        raise ValueError("invalid paper artifact")
    for c in doc["cards"]:
        if not isinstance(c,dict):
            raise ValueError("invalid paper card object")
        if (c.get("actionable") is not False or c.get("actual_fill") is not False
                or c.get("option_target") is not None or c.get("option_stop_price") is not None
                or c.get("status") not in ("PAPER_CLOSED","PAPER_UNRESOLVED")
                or c.get("side") not in ("CE","PE") or type(c.get("quantity")) is not int or c["quantity"]<=0):
            raise ValueError("invalid paper card")
        for k in ("strike","entry_premium_proxy","entry_fee","underlying_entry","underlying_stop","underlying_target","modeled_premium_risk_inr"):
            v=c.get(k)
            if type(v) not in (int,float) or not isfinite(v) or v<0 or (k!="entry_fee" and v==0):
                raise ValueError("invalid paper economics")
        dt=datetime.fromisoformat(c["entry_at"])
        if dt.tzinfo is None or dt.astimezone(IST).date().isoformat()!=day:
            raise ValueError("invalid paper entry date")
        for key in ("symbol","contract","expiry"):
            if not isinstance(c.get(key),str) or not c[key] or len(c[key])>128:
                raise ValueError("invalid paper contract identity")
        if date.fromisoformat(c["expiry"]).isoformat()!=c["expiry"] or c["expiry"]<day:
            raise ValueError("invalid paper expiry")
        if c["status"]=="PAPER_CLOSED":
            if (any(type(c.get(k)) not in (int,float) or not isfinite(c[k]) for k in ("net_pnl","exit_premium_proxy","transaction_charges"))
                    or c["exit_premium_proxy"]<=0 or c["transaction_charges"]<0):
                raise ValueError("invalid closed card")
            exit_at=datetime.fromisoformat(c["exit_at"])
            if (exit_at.tzinfo is None or exit_at.astimezone(IST).date().isoformat()!=day
                    or exit_at<dt):
                raise ValueError("invalid paper exit chronology")
        elif any(c.get(k) is not None for k in ("exit_at","exit_premium_proxy","net_pnl","transaction_charges")):
            raise ValueError("unresolved card cannot report realized economics")
    return doc


def load_report(day,scope):
    if date.fromisoformat(day).isoformat()!=day or not re.fullmatch(r"[0-9a-f]{24}",scope):
        raise ValueError("invalid report identity")
    fd=os.open(state_path("data"),os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for component in ("stepup-paper",scope):
            nxt=os.open(component,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd)
            fd=nxt
        child=os.open(day+".json",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(child,"rb") as fh:
            st=os.fstat(fh.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size>MAX_BYTES:
                raise ValueError("invalid report file")
            raw=fh.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:
                raise ValueError("report too large")
        def reject_nonfinite(value):
            raise ValueError("nonfinite JSON value")
        doc=json.loads(raw,parse_constant=reject_nonfinite)
    finally:
        os.close(fd)
    return validate_report(doc,day,scope)


async def get_history(user,day,account_id):
    empty={"session_date":day,"reason":None,"report":None,"live_execution":False,"actionable":False}
    acct,reason=stepup_signals._connection_reason(user)
    if acct is None or str(acct.id)!=account_id:
        return {**empty,"reason":reason or "ACCOUNT_CHANGED"}
    try:
        d=date.fromisoformat(day)
        now=datetime.now(IST)
        if d.isoformat()!=day or d>now.date() or (d==now.date() and now.time()<time(15,30)):
            return {**empty,"reason":"COMPLETED_SESSION_REQUIRED"}
        scope=stepup_tape.scope_digest(user.user_id,str(acct.id))
        doc=await asyncio.to_thread(load_report,day,scope)
    except FileNotFoundError:
        return {**empty,"reason":"PAPER_REPORT_NOT_PUBLISHED"}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):
        return {**empty,"reason":"PAPER_REPORT_UNAVAILABLE"}
    current,_=stepup_signals._connection_reason(user)
    if current is None or str(current.id)!=account_id:
        return {**empty,"reason":"ACCOUNT_CHANGED"}
    return {**empty,"report":{k:v for k,v in doc.items() if k!="account_scope"}}
