"""Bounded transient foreground PCR monitor; no saved quote history or orders.

Uses the same account-bound broker reader and durable REST acquisition lease
as manual captures. Retains at most three observations per enrolled scope in process memory.
No entitlement inference, automatic restart, or market-wide coverage claim.
"""
from dataclasses import dataclass, field
from threading import RLock
import secrets
import time
import json

from app.engines.pcr.continuation import context
from app.engines.pcr.continuation_selection import select
from app.engines.pcr.strike_comparison import validate, compare
from app.engines.pcr import intraday_research
from app.engines.pcr.sampled_replay import ReplayError
from app.services import research_workspace as store

MAX_SESSIONS=4
MAX_CYCLES=6
TTL_MS=300000
MIN_INTERVAL_MS=30000
MAX_PAYLOAD=500000

@dataclass
class Session:
    owner: str
    account: str
    key: tuple
    deadline: int
    last_start: int
    frames: list = field(default_factory=list)
    scope_frames: dict = field(default_factory=dict)
    scope_receipts: dict = field(default_factory=dict)
    lifecycle: dict | None = None
    cycles: int = 0
    busy: bool = True

_lock=RLock()
_sessions={}


def begin(owner,account,key,identity=None):
    now=time.monotonic_ns()//1000000
    with _lock:
        for k,v in list(_sessions.items()):
            if now>=v.deadline and not v.busy:
                del _sessions[k]
        if identity is None:
            if len(_sessions)>=MAX_SESSIONS or any(s.owner==owner for s in _sessions.values()):
                raise store.ResearchError("Previous foreground monitor active; stop it or allow expiry")
            identity=secrets.token_hex(16)
            s=Session(owner,account,key,now+TTL_MS,now)
            _sessions[identity]=s
        else:
            s=_sessions.get(identity)
            if s is None or (s.owner,s.account,s.key)!=(owner,account,key):
                raise store.ResearchError("Monitor unavailable or settings changed; start a new session")
            if s.busy or now>=s.deadline or s.cycles>=MAX_CYCLES or now-s.last_start<MIN_INTERVAL_MS:
                raise store.ResearchError("Monitor busy, expired or outside acquisition interval")
            s.busy=True
            s.last_start=now
        return identity,s


def close(owner,account,identity):
    with _lock:
        s=_sessions.get(identity)
        if s is not None and (s.owner,s.account)==(owner,account):
            del _sessions[identity]


def finish(identity,s,frame,scope=None,receipt=None,lifecycle=None,terminal=False):
    with _lock:
        if _sessions.get(identity) is not s or time.monotonic_ns()//1000000>=s.deadline:
            _sessions.pop(identity,None)
            raise store.ResearchError("Foreground monitor stopped or expired")
        if scope is None:
            s.frames=(s.frames+[frame])[-3:]
        else:
            s.scope_frames[scope]=(s.scope_frames.get(scope,[])+[frame])[-3:]
            s.scope_receipts[scope]=(s.scope_receipts.get(scope,[])+[receipt])[-3:]
        s.lifecycle=lifecycle
        s.cycles+=1
        s.busy=False
        remaining=0 if terminal else MAX_CYCLES-s.cycles
        if not remaining:
            del _sessions[identity]
        return remaining


def check_frame(frame,receipt,scope,expiry,now,session_allowed):
    if (not isinstance(frame,dict) or len(json.dumps(frame,allow_nan=False).encode())>MAX_PAYLOAD
            or (frame.get("underlying"),frame.get("exchange"))!=scope or receipt is None):
        raise ReplayError("Broker observation or availability evidence unavailable")
    c=context(frame,expiry,session_allowed)
    stamps=[c["spot_time"],*(v["stamp"] for r in c["rows"].values() for v in r.values())]
    if (not all(0<=now-t<=30000 for t in stamps)
            or not max(stamps)<=receipt.ready_ms<=now or now-receipt.ready_ms>30000):
        raise ReplayError("Fresh source and server availability evidence required")
    return c


def evaluate(frames,curve,*,expiry,rules,now,min_spot_bps,min_imbalance,session_allowed,forward_method="futures",mode="continuation",market_context=None,context_rules=None):
    validate(rules,expiry)
    out={"status":"wait","reason":"Collecting three fresh observations","card":None,"decision":None}
    if len(frames)<3:
        return out
    try:
        if mode=="continuation":
            d=select(frames,curve,expiry=expiry,rules=rules,min_spot_bps=min_spot_bps,
                     min_imbalance=min_imbalance,session_allowed=session_allowed,forward_method=forward_method)
            out.update(status=d["status"],reason=d["reason"],decision=d["atm_baseline"])
            if d["status"]!="candidate":
                return out
            comp=d["comparison"]
            side=d["atm_baseline"]["side"]
            k=d["selected_strike"]
        else:
            if mode not in ("context_continuation","breakout","reversal"):
                raise ReplayError("Unsupported current contextual hypothesis")
            d=intraday_research.discover(frames,mode="continuation" if mode=="context_continuation" else mode,
                expiry=expiry,rules=context_rules,market_context=market_context,session_allowed=session_allowed)
            out.update(status=d["status"],reason=d["reason"],decision=d)
            if d["status"]!="candidate":
                return out
            # Preserve fixed-ATM context hypothesis. Apply existing explicit
            # strike economics to that contract, without changing the hypothesis.
            side,k=d["side"],d["strike"]
            comp=compare(frames[-1],curve,expiry=expiry,mode=side,rules=rules,
                         session_allowed=session_allowed,forward_method=forward_method)
            if not any(x["strike"]==k and x["status"]=="candidate" for x in comp["rows"]):
                raise ReplayError("Contextual ATM candidate failed economic gates")
        stamp=comp["decision_source_ms"]
        if not 0<=now-stamp<=30000 or any(not 0<=now-t<=30000 for t in comp["aligned_context"]["source_times_ms"]):
            raise ReplayError("Aligned quotes expired during evaluation")
        item=next(x for x in comp["rows"] if x["strike"]==k)
        leg=item["legs"][0]
        f=frames[-1]
        row=next(r for e in f["expiries"] if e["expiry"]==expiry for r in e["rows"] if r["strike"]==k)
        out["card"]={"underlying":f["underlying"],"exchange":f["exchange"],"expiry":expiry,"strike":k,
                     "side":side,"symbol":leg["symbol"],"signal_ms":stamp,"quote_ms":row[side+"_asof_ms"],
                     "spot":f["spot"],"ltp":row[side+"_price"],"bid":row[side+"_bid"],"ask":row[side+"_ask"],
                     "entry_reference":leg["entry_vwap"],"max_entry":item["max_single_leg_price"],
                     "quantity":item["quantity"],"debit":item["entry_debit"],"full_loss_reference":item["full_loss_reference"],
                     "mode":mode,"context_source_id":market_context.source_id if mode!="continuation" and market_context is not None else None,
                     "forward_method":forward_method,"forward_proxy":comp["aligned_context"].get("forward_proxy",comp["aligned_context"].get("future")),
                     "forward_low":comp["aligned_context"].get("forward_low"),"forward_high":comp["aligned_context"].get("forward_high")}
        # Evidence is descriptive; missing evidence must never alter the candidate gate.
        from app.services.pcr_card_intelligence import build
        try:
            out["card"]["intelligence"]=build(frames,out["card"],session_allowed=session_allowed)
        except ReplayError:
            out["card"]["intelligence"]=None
    except ReplayError as exc:
        out.update(status="wait",reason=str(exc),card=None)
    return out
