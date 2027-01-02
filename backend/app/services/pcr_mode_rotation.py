"""Zerodha-only session rotation. No market data stored in the schedule."""
from dataclasses import dataclass, field
from datetime import datetime, time, date
import asyncio
import json
import logging
import os

from app.services import pcr_market_board as board, pcr_automatic_scan as automatic
from app.services import research_workspace as store, pcr_foreground_btst as btst
from app.services.pcr_scan_history import MODES
from app.engines.pcr.sampled_replay import ReplayError

log = logging.getLogger(__name__)
ENV = "STERLING_PCR_BACKGROUND_MODES"
EXTRA = ("Scalp", "BTST", "Expiry", "Dual")


def enrollment(owner, account):
    """Separate affirmative, scoped opt-in. Never widen a legacy board grant."""
    raw = os.getenv(ENV, "")
    if not raw or len(raw)>16384:
        return ()
    try:
        entries = json.loads(raw)
        if not isinstance(entries, list) or len(entries)>8:
            return ()
        e, = [x for x in entries if (x["owner"],x["account"]) == (owner,account)]
        g = board.permission(owner,account)
        if (set(e)!={"owner","account","modes","valid_until_ms","profile","evidence_id"}
                or e["profile"]!="zerodha-research-v1" or not g.get("auto_board")
                or not g.get("board_history") or not isinstance(e["evidence_id"],str)
                or not e["evidence_id"].strip() or type(e["valid_until_ms"]) is not int
                or not automatic.now_ms()<e["valid_until_ms"]<=g["valid_until_ms"]
                or not isinstance(e["modes"],list) or not set(e["modes"]).issubset(EXTRA)):
            return ()
        return tuple(e["modes"])
    except (KeyError,TypeError,ValueError,store.ResearchError):
        return ()


def discover(masters, day, venues):
    # Only the existing verified index adapters. Never infer expiry from weekday.
    pairs = {}
    for venue, name in (("NFO","NIFTY"), ("BFO","SENSEX")):
        if venue not in venues:
            continue
        for r in masters[venue]:
            if (not isinstance(r,dict) or r.get("exchange")!=venue or r.get("name")!=name
                    or r.get("segment")!=venue+"-OPT" or r.get("instrument_type") not in ("CE","PE")):
                continue
            try:
                expiry = date.fromisoformat(r["expiry"])
                strike = float(r["strike"])
            except (KeyError,ValueError,TypeError):
                continue
            if expiry>=day and strike>0:
                pairs.setdefault((venue,name,expiry.isoformat()),{}).setdefault(strike,set()).add(r["instrument_type"])
    return sorted(k for k,v in pairs.items() if sum(len(s)==2 for s in v.values())>=2)


def plans(series, now, states):
    today = datetime.fromtimestamp(now/1000, store.IST).date()
    def at(d,h,m):
        return int(datetime.combine(d,time(h,m),tzinfo=store.IST).timestamp()*1000)
    seen = set()
    for venue, name, expiry in series:
        d = date.fromisoformat(expiry)
        base = dict(exchange=venue,underlying=name,expiry=expiry,expiry_ms=at(d,15,30))
        if d==today:
            for mode in ("directional","dual"):
                states.setdefault(MODES[mode], "window")
                if at(d,12,30)<=now and now+70000<at(d,15,15):
                    yield dict(**base,mode=mode,expiry_entry_cutoff_ms=at(d,15,15),
                        expiry_exit_start_ms=at(d,15,20),expiry_exit_cutoff_ms=at(d,15,25),
                        expiry_stop_rupees=250.,expiry_min_minutes=5.,expiry_max_minutes=180.,
                        expiry_min_wall_reduction=.1,expiry_min_gamma=.000001,
                        expiry_max_theta_cost=25000.,expiry_max_hero_premium=100.)
        elif (venue,name) not in seen and at(today,15,0)<=now and now+70000<at(today,15,25):
            try:
                nxt = date.fromisoformat(btst.next_session(today.isoformat(),venue))
            except (LookupError,ValueError):
                states["BTST"]="calendar"
                continue
            if d<=nxt or (nxt-today).days!=1:
                continue
            seen.add((venue,name))
            yield dict(**base,mode="btst",btst=dict(entry_start_ms=at(today,15,0),
                entry_cutoff_ms=at(today,15,25),exit_start_ms=at(nxt,9,15),exit_cutoff_ms=at(nxt,9,45),
                min_close_location=.7,min_breadth=.6,max_calendar_nights=1,allow_nonconsecutive_dates=False))


def scoped(owner, account, plan):
    mode = MODES[plan.mode]
    if mode not in enrollment(owner,account):
        raise store.ResearchError("Background mode unavailable")
    g = board.permission(owner,account)
    review={}
    if mode=="BTST":
        try:
            review=btst.grant(owner,account,plan.underlying,plan.exchange,plan.btst,automatic.now_ms())
        except ReplayError:
            raise store.ResearchError("BTST evidence expired or unavailable") from None
    return dict(owner=owner,account=account,background=True,review=review,valid_until_ms=g["valid_until_ms"],
                evidence_id=g["evidence_id"],signal_history=g["board_history"],
                plans=[plan.model_dump()],profile="zerodha-research-v1")


@dataclass
class Rotation:
    last: dict = field(default_factory=dict)
    states: dict = field(default_factory=dict)
    current: str | None = None
    cursor: int = 0
    revision: int = 0
    series: list = field(default_factory=list)
    contracts: list = field(default_factory=list)
    public_check: dict = field(default_factory=dict)

    def observe(self,basket):
        self.public_check=basket.get("btst_check") or {}
        self.series = basket.get("series",[])
        self.contracts = []
        for item in basket["items"]:
            r=item["row"]
            if (r.get("instrument_class")!="stock" or r["exchange"]!="NFO"
                    or item.get("failure") or not item.get("frames")):
                continue
            for row in item["frames"][-1].get("expiries",[{}])[0].get("rows",[]):
                for side in ("call_", "put_"):
                    if row.get(side+"ask"):
                        self.contracts.append((r["underlying"],r["expiry"],row[side+"symbol"],
                            item["token"],row[side+"token"],row[side+"units"]))

    def choose(self, owner, account, venues, now, validate):
        enabled = enrollment(owner,account)
        if not enabled:
            return None
        choices = []
        previous=self.states.copy()
        self.states=dict.fromkeys(enabled,"window")
        g = board.permission(owner,account)
        for spec in plans(self.series,now,self.states):
            mode = MODES[spec["mode"]]
            if mode not in enabled or spec["exchange"] not in venues:
                continue
            p = validate({**g["assumptions"], **spec, "planning_stop_rupees":None,"account_id":account})
            if mode=="BTST":
                try:
                    btst.grant(owner,account,p.underlying,p.exchange,p.btst,now)
                except ReplayError:
                    check=self.public_check.get(p.exchange)
                    if check and not str(self.states[mode]).endswith("known_event"):
                        self.states[mode]=("sensex_" if p.exchange=="BFO" else "")+check
                    elif self.states[mode]=="window":
                        self.states[mode]="evidence"
                    continue
            choices.append(((mode,p.exchange,p.underlying), mode, p))
        if "Scalp" in enabled and "NFO" in venues:
            from app.services.exchanges.kite import ticker_manager
            info=ticker_manager.status(owner)
            tokens=set(info["subscribed"]) if info.get("connected") and info.get("account_id")==account else set()
            tokens &= ticker_manager.pcr_full_tokens(owner,account,now)
            eligible=[c for c in self.contracts if c[3] in tokens and c[4] in tokens]
            if eligible:
                choices.append((("Scalp",),"Scalp",eligible))
            else:
                self.states["Scalp"]="feed"
        for _,mode,_ in choices:
            prior=previous.get(mode)
            self.states[mode]=prior if prior in ("candidate","wait","incomplete") else "queued"
        if self.states!=previous:
            log.info("Extended PCR eligibility %s",self.states)
        if choices:
            return min(choices,key=lambda c:self.last.get(c[0],-1))

    async def run(self, choice, *, owner, account, lane, check, read, capture, deadline):
        key, mode, plan = choice
        self.last[key] = automatic.now_ms()
        self.current = mode
        self.states[mode] = "scanning"
        try:
            await check()
            if mode=="Scalp":
                candidate = await capture(plan,check)
            else:
                def current(o,a):
                    return scoped(o,a,plan)
                await automatic.run_scheduled(owner, account, current(owner,account), plan, read, check, lane, deadline, current)
                job = automatic.get(owner, account)
                if not job or job["state"]!="completed" or job["saved_history_count"]!=1:
                    raise store.ResearchError("Incomplete research publication")
                candidate = job["rows"][0]["state"]=="candidate"
            self.states[mode] = "candidate" if candidate else "wait"
            log.info("Extended PCR %s completed outcome=%s",mode,self.states[mode])
            self.revision += 1
        except asyncio.CancelledError:
            self.states[mode] = "stopped"
            raise
        except Exception as exc:
            state = "incomplete"
            if mode=="Scalp":
                if isinstance(exc,StreamGap):
                    state="ticks"
                else:
                    state={403:"permission",409:"changed",422:"unavailable",503:"timeout"}.get(
                        getattr(exc,"status_code",None),state)
            self.states[mode] = state
            log.warning("Extended PCR %s incomplete (%s) stage=%s", mode, type(exc).__name__,state)
        finally:
            self.current = None


class StreamGap(store.ResearchError):
    """No complete decision window on the subscribed pair."""


def save_scalp(owner,account,contract,result,guard,permission):
    from app.services import pcr_transient_scalp as scalp, pcr_opportunity_ledger as ledger
    from app.services.pcr_durable_recorder import _storage
    from app.services.pcr_scan_history import positive,stamp
    name,expiry,symbol,_,token,*_=contract
    c=result["contract"]
    signal=result["signal"]
    if ((c["account"],c["underlying"],c["symbol"],c["token"],c["expiry"]) !=
            (account,name,symbol,token,expiry) or c["side"] not in ("call","put")
            or result["status"]!="candidate" or result["live_entry_authorized"] is not False
            or not stamp(signal["callback_ms"]) or not positive(signal["entry_cap"])
            or not positive(signal["quantity"]) or not positive(result["strike"])):
        raise store.ResearchError("Invalid research decision")
    decision=dict(version="pcr-transient-decision-v1",evaluated_ms=signal["callback_ms"],
        entry_cap=signal["entry_cap"],quantity=signal["quantity"],qualified=False,
        live_entry_authorized=False,actual_net_pnl=None,performance_verified=False)
    from app.services.pcr_hits import scalp_levels
    levels = scalp_levels(signal)
    if levels:
        decision.update(levels)
        observed = result.get("observed_exit") or {}
        if (observed.get("hit") in ("sl","target") and stamp(observed.get("hit_ms"))
                and signal["callback_ms"] < observed["hit_ms"] <= signal["callback_ms"]+5000):
            decision.update(hit=observed["hit"],hit_ms=observed["hit_ms"])
    payload=dict(strategy="Scalp",subtype="transient_decision",instrument_class="stock",
        underlying=name,exchange="NFO",expiry=expiry,status="candidate",qualified=False,live=False,
        reply=dict(account_id=account,request=dict(account_id=account,symbol=symbol,side=c["side"],
            strike=result["strike"]),later_snapshot_ids=[],result=decision))
    with store.connection(history_write=True) as conn:
        guard(conn)
        if scalp.permission(owner,account,scalp.now_ms())!=permission:
            raise store.ResearchError("Stream authorization changed")
        _storage(conn,board.permission(owner,account)["board_history"])
        ledger._persist(conn,owner,account,payload)
