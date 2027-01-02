"""Bounded BTST index decision adapter, no orders or overnight retention.

The operator supplies reviewed membership and scheduled-event evidence;
the browser cannot attest that evidence. Breadth prices, spot OHLC and
same-instrument futures average_price are actual Kite observations.
"""
from dataclasses import replace
from datetime import date, datetime, timedelta, time as clock
from hashlib import sha256
from math import exp
import json
import os
import re
import stat
import time

from app.engines.pcr import btst_research as engine
from app.engines.pcr.continuation import discover as continuation
from app.engines.pcr.sampled_replay import ReplayError, day
from app.engines.pcr.strike_comparison import align, align_parity
from app.engines.pcr.research_pricing import PricingInputs, quote_iv_band
from app.services import research_workspace as store
from app.services.kite_engine import market_hours as calendar
from app.services.exchanges.kite.client import _research_quote_source_ms

ENV="STERLING_PCR_BTST_CONTEXT_GRANTS"
MAX_REVIEW_AGE_MS=1800000


def now_ms():
    return int(time.time()*1000)


def next_session(entry,exchange):
    d=date.fromisoformat(entry)
    for i in range(1,8):
        n=d+timedelta(days=i)
        if not calendar.calendar_covers(n):
            raise LookupError("Calendar coverage unavailable")
        if calendar.special_session(n) is not None:
            raise LookupError("Special next session not admitted")
        if calendar.is_trading_day(n,exchange):
            return n.isoformat()
    raise LookupError("No regular session in bounded carry window")


def check_windows(plan,expiry,exchange,rules,now,allowed):
    nights=engine.check_plan(plan,expiry,exchange,rules,next_session,allowed)
    if not plan.entry_start_ms<=now<plan.entry_cutoff_ms:
        raise ReplayError("Outside explicit closing observation window")
    start=datetime.fromtimestamp(plan.entry_start_ms/1000,store.IST)
    end=datetime.fromtimestamp(plan.entry_cutoff_ms/1000,store.IST)
    x0=datetime.fromtimestamp(plan.exit_start_ms/1000,store.IST)
    x1=datetime.fromtimestamp(plan.exit_cutoff_ms/1000,store.IST)
    # Conservative common closing/opening windows; not a claim about
    # exchange-specific auction or settlement times.
    if not clock(15,0)<=start.time()<end.time()<clock(15,30) or not clock(9,15)<=x0.time()<x1.time()<=clock(9,45):
        raise ReplayError("BTST requires final-half-hour entry and first-half-hour exit windows")
    return nights


REVIEW_FILE_ENV="STERLING_PCR_BTST_REVIEW_FILE"


def _review_input():
    """An explicitly configured private file can rotate without a process restart."""
    path=os.getenv(REVIEW_FILE_ENV)
    if not path:
        return os.environ.get(ENV,"")
    try:
        if not os.path.isabs(path):
            raise ValueError()
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as source:
            meta=os.fstat(fd)
            if (not stat.S_ISREG(meta.st_mode) or meta.st_uid!=os.geteuid()
                    or meta.st_mode & 0o077 or meta.st_size>131072):
                raise ValueError()
            return source.read(131073).decode("utf-8")
    except (ValueError,OSError):
        raise ReplayError("Private BTST review unavailable") from None


def grant(owner,account,underlying,exchange,plan,now):
    path=os.getenv(REVIEW_FILE_ENV)
    # Never override an existing review (including a veto, stale file or invalid file).
    if path and os.path.isabs(path) and os.getenv("STERLING_PCR_BTST_PARTIAL_SCOPE") and not os.getenv(ENV):
        try:
            os.lstat(path)
        except FileNotFoundError:
            from app.services.pcr_btst_public import research_context
            return research_context(owner,account,underlying,exchange,plan,now)
        except OSError:
            raise ReplayError("Private BTST review unavailable") from None
    raw=_review_input()
    if not raw or len(raw)>131072:
        raise ReplayError("Reviewed BTST event and breadth evidence not configured")
    try:
        rows=json.loads(raw)
        if isinstance(rows,dict):
            from app.services.pcr_btst_exchange import resolve
            return resolve(rows,owner,account,underlying,exchange,plan,now)
        if not isinstance(rows,list) or not 1<=len(rows)<=8:
            raise ValueError()
        matches=[g for g in rows if isinstance(g,dict) and
                 tuple(g.get(k) for k in ("owner","account","underlying","exchange"))==(owner,account,underlying,exchange)]
        if len(matches)!=1:
            raise ValueError()
        g=matches[0]
        required={"owner","account","underlying","exchange","extended_allowed","transient_allowed",
                  "reviewed_ms","valid_until_ms","event_status","event_coverage_through_ms",
                  "event_evidence_id","membership_evidence_id","market_members","sector_members"}
        if (set(g)!=required or g["extended_allowed"] is not True or g["transient_allowed"] is not True
                or not all(engine.timestamp(g[k]) for k in ("reviewed_ms","valid_until_ms","event_coverage_through_ms"))
                or not 0<=now-g["reviewed_ms"]<=MAX_REVIEW_AGE_MS
                or g["valid_until_ms"]<now or g["event_coverage_through_ms"]<plan.exit_cutoff_ms
                or g["event_status"]!="clear"
                or not all(engine.label(g[k]) for k in ("event_evidence_id","membership_evidence_id"))):
            raise ValueError()
        market,sector=g["market_members"],g["sector_members"]
        venue="NSE" if exchange=="NFO" else "BSE"
        if (not isinstance(market,dict) or not 2<=len(market)<=250
                or not isinstance(sector,list) or not 2<=len(sector)<=len(market)
                or any(not isinstance(k,str) or not re.fullmatch(venue+r":[A-Z0-9&._-]{1,100}",k)
                       or type(v) is not int or not 0<v<2**53 for k,v in market.items())
                or len(set(market.values()))!=len(market)
                or any(not isinstance(k,str) or k not in market for k in sector)
                or len(set(sector))!=len(sector)):
            raise ValueError()
        return g
    except ReplayError:
        raise
    except (ValueError,TypeError,KeyError):
        raise ReplayError("Scoped reviewed BTST event/breadth evidence missing, stale or invalid") from None


async def acquire(client,underlying,exchange,plan,g):
    if "exchange_symbols" in g:
        from app.services.pcr_btst_exchange import map_members
        venue="NSE" if exchange=="NFO" else "BSE"
        cash=await client.get_pcr_instrument_master(venue)
        g=dict(g,market_members=map_members(cash,venue,g["exchange_symbols"]))
    master=await client.get_research_futures_universe(exchange)
    # Reuse the existing master validator and deterministic expiry ordering.
    name="NIFTY" if underlying=="NIFTY 50" else underlying
    contracts=store.curve_contracts(master,name,exchange,now_ms())
    future=next((r for r in contracts if r["expiry"]>plan.next_date),None)
    if future is None:
        raise ReplayError("Unexpired reference future unavailable")
    key=exchange+":"+future["contract"]
    meta=(await client.get_research_contract_metadata([key])).get(key)
    if (not isinstance(meta,dict) or meta.get("expiry")!=future["expiry"]
            or meta.get("tradingsymbol")!=future["contract"] or meta.get("instrument_type")!="FUT"
            or meta.get("segment")!=exchange+"-FUT"
            or type(meta.get("instrument_token")) is not int or not 0<meta["instrument_token"]<2**53
            or meta["instrument_token"] in g["market_members"].values()):
        raise ReplayError("Reference future identity unavailable")
    tokens={**g["market_members"],key:meta["instrument_token"]}
    quotes=await client.get_quote(sorted(tokens))
    available=now_ms()
    values={}
    for symbol,token in tokens.items():
        q=quotes.get(symbol) if isinstance(quotes,dict) else None
        if not isinstance(q,dict) or q.get("instrument_token")!=token:
            raise ReplayError("Missing or mismatched BTST breadth/reference quote")
        stamp=_research_quote_source_ms(q.get("timestamp"),available)
        price=q.get("last_price")
        if (stamp is None or not 0<=available-stamp<=30000 or day(stamp)!=plan.entry_date
                or not engine.bounded(price,.000001,1e12)):
            raise ReplayError("Stale BTST breadth/reference quote")
        o=q.get("ohlc")
        prev=o.get("close") if isinstance(o,dict) else None
        if symbol!=key and not engine.bounded(prev,.000001,1e12):
            raise ReplayError("Missing previous close in reviewed breadth basket")
        values[symbol]=(stamp,price,prev if symbol!=key else None)
    vwap=quotes[key].get("average_price")
    if not engine.bounded(vwap,.000001,1e12) or not engine.bounded(quotes[key].get("volume"),1,1e15):
        raise ReplayError("Observed reference-future VWAP/volume unavailable")
    times=[v[0] for v in values.values()]
    if max(times)-min(times)>30000:
        raise ReplayError("BTST context source times not aligned")
    def breadth(keys):
        return sum(values[k][1]>values[k][2] for k in keys)/len(keys)
    digest=sha256(json.dumps({"grant":g,"values":values,"future":key,"vwap":vwap},
                   sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return {"asof_ms":max(times),"oldest_ms":min(times),"available_ms":available,
            "future":key,"future_price":values[key][1],"vwap":vwap,
            "market_breadth":breadth(g["market_members"]),"sector_breadth":breadth(g["sector_members"]),
            "market_count":len(g["market_members"]),"sector_count":len(g["sector_members"]),
            "event_status":g["event_status"],"event_coverage_through_ms":g["event_coverage_through_ms"],
            "event_evidence_id":g["event_evidence_id"],"membership_evidence_id":g["membership_evidence_id"],
            "source_id":digest}


def evaluate(frames,receipts,curve,*,expiry,rules,btst_rules,plan,evidence,now,session_allowed,forward_method):
    out={"status":"wait","reason":"Collecting three fresh observations","card":None,"decision":None}
    if len(frames)<3:return out
    try:
        if len(receipts)!=3 or any(r is None for r in receipts) or evidence is None:
            raise ReplayError("Three availability observations and reviewed daily evidence required")
        f=frames[-1]
        if (f["underlying"],f["exchange"]) not in engine.SCOPES:
            raise ReplayError("BTST is restricted to admitted cash-settled index scope")
        check_windows(plan,expiry,f["exchange"],btst_rules,now,session_allowed)
        obs=[engine.Observation(x,r.ready_ms) for x,r in zip(frames,receipts)]
        if obs[-1].available_ms>now:
            raise ReplayError("Future observation availability")
        obs[-1]=engine.Observation(f,now)
        d=continuation(frames,expiry=expiry,min_spot_bps=btst_rules.min_spot_bps,
                       min_imbalance=btst_rules.min_imbalance,session_allowed=session_allowed)
        if not d["challenger_candidate"]:
            raise ReplayError("Directional PCR continuation evidence absent")
        side,strike=d["side"],d["strike"]
        a=align_parity(f,expiry,session_allowed,rules) if forward_method=="parity" else align(f,curve,expiry,session_allowed,rules.max_skew_ms)
        forward=a.get("forward_proxy",a.get("future"))
        row=next(r for e in f["expiries"] if e["expiry"]==expiry for r in e["rows"] if r["strike"]==strike)
        stamps=a["source_times_ms"]+[row[side+"_asof_ms"],evidence["oldest_ms"],evidence["asof_ms"]]
        if (not all(0<=now-t<=30000 for t in stamps)
                or max(stamps)-min(stamps)>rules.max_skew_ms
                or not evidence["asof_ms"]<=evidence["available_ms"]<=now):
            raise ReplayError("BTST option, spot and daily evidence not synchronized")
        oh=f.get("spot_ohlc")
        if not isinstance(oh,dict):
            raise ReplayError("Observed index daily OHLC unavailable")
        years=(plan.expiry_cutoff_ms-now)/engine.YEAR_MS
        band=quote_iv_band(PricingInputs(forward,strike,years,exp(-rules.annual_rate*years),
            "CE" if side=="call" else "PE"),row[side+"_bid"],row[side+"_ask"])
        if band is None:
            raise ReplayError("Conditional BTST IV band unavailable")
        valuation_id=sha256(json.dumps({"alignment":a,"strike":strike,"side":side,"now":now,
                       "rate":rules.annual_rate,"expiry_ms":rules.expiry_ms},sort_keys=True,allow_nan=False).encode()).hexdigest()
        val=engine.Valuation("kite",f["underlying"],f["exchange"],expiry,strike,side,forward,
                            band["iv_mid"]*100,rules.annual_rate,max(a["source_times_ms"]+[row[side+"_asof_ms"]]),now,valuation_id)
        daily=engine.DailyContext("kite",f["underlying"],f["exchange"],max(f["spot_asof_ms"],evidence["asof_ms"]),
             now,oh.get("open"),oh.get("high"),oh.get("low"),evidence["vwap"],evidence["sector_breadth"],
             evidence["market_breadth"],evidence["event_status"],evidence["event_coverage_through_ms"],evidence["source_id"],
             "futures_quote",evidence["future_price"])
        q=engine.quote(obs[-1],expiry,strike,side,btst_rules,session_allowed)
        br=replace(btst_rules,target_points=rules.target_rupees/q["quantity"],planning_scenario="up" if side=="call" else "down")
        scenarios=[engine.Scenario("up",rules.up_bps,rules.iv_shift_pp),
                   engine.Scenario("down",rules.down_bps,rules.iv_shift_pp),engine.Scenario("flat",0,0)]
        decision=engine.discover(obs,expiry=expiry,rules=br,plan=plan,daily=daily,valuation=val,scenarios=scenarios,
                                 next_session=next_session,session_allowed=session_allowed,
                                 partial_research=evidence["event_status"]=="partial")
        out.update(status=decision["status"],reason=decision["reason"],decision=decision)
        if decision["status"]!="candidate":return out
        qty=q["quantity"]
        debit=float(q["buy_exact"]["amount"])
        out["card"]={"underlying":f["underlying"],"exchange":f["exchange"],"expiry":expiry,"strike":strike,
            "side":side,"symbol":row[side+"_symbol"],"signal_ms":now,"quote_ms":row[side+"_asof_ms"],"spot":f["spot"],
            "ltp":row[side+"_price"],"bid":row[side+"_bid"],"ask":row[side+"_ask"],
            "entry_reference":float(q["buy_exact"]["vwap"]),"max_entry":decision["entry_cap"],"quantity":qty,
            "debit":debit,"full_loss_reference":debit+rules.cost_rupees,"mode":"btst",
            "context_source_id":evidence["source_id"],"valuation_source_id":valuation_id,
            "forward_method":forward_method,"forward_proxy":forward,"forward_low":a.get("forward_low"),
            "forward_high":a.get("forward_high"),"btst_evidence":{"next_session":plan.next_date,
              "exit_start_ms":plan.exit_start_ms,"exit_cutoff_ms":plan.exit_cutoff_ms,
              "reference_future":evidence["future"],"reference_price":evidence["future_price"],"reference_vwap":evidence["vwap"],
              "market_count":evidence["market_count"],"sector_count":evidence["sector_count"],
              "event_evidence_id":evidence["event_evidence_id"],"membership_evidence_id":evidence["membership_evidence_id"],
              "event_coverage_through_ms":evidence["event_coverage_through_ms"],
              "event_authority_independently_verified":False,"overnight_stop_guaranteed":False,"overnight_outcome":None}}
        if evidence["event_status"]=="partial":
            out["card"]["overnight_coverage"]="partial"
        return out
    except ReplayError as exc:
        out.update(status="wait",reason=str(exc),card=None)
        return out
