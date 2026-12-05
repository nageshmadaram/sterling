"""Transient displayed-book lifecycle for foreground research.

One frozen candidate per monitor. Subsequent *available* books, not submitted
orders, determine hypothetical entries/exits. No retries, no mark-as-fill,
no actual P&L and no implied continuous monitoring between REST observations.
"""
from copy import deepcopy
from dataclasses import dataclass
from app.engines.pcr.opportunity_lifecycle import ExitRules, BookRules, validate
from app.engines.pcr.expiry_research import pair_book
from app.engines.pcr.btst_research import Observation
from app.engines.pcr.sampled_replay import ReplayError, day
from app.engines.pcr.execution_economics import scalar, EconomicsError

TERMINAL={"missed","invalidated","incomplete","sampled_closed"}


@dataclass(frozen=True)
class Policy:
    exit: ExitRules
    target_rupees: float
    cost_rupees: float
    loss_budget: float
    lots: int
    max_spread_points: float
    scenario_ms: int
    expiry_entry_cutoff_ms: int | None = None
    expiry_exit_start_ms: int | None = None
    expiry_exit_cutoff_ms: int | None = None
    hero_max_premium: float | None = None
    expiry_min_entry_remaining_ms: int = 0
    expiry_cutoff_ms: int | None = None


def _book(card,frame,receipt,p,allowed):
    sides=("call","put") if card["side"]=="dual" else (card["side"],)
    if receipt is None:
        raise ReplayError("Server availability evidence missing")
    q=pair_book(Observation(frame,receipt.ready_ms),card["expiry"],card["strike"],sides,
                BookRules(p.lots,30000),allowed)
    if (q["scope"]!=("kite",card["underlying"],card["exchange"])
            or q["quantity"]!=card["quantity"]
            or " + ".join(x[0] for x in q["identity"])!=card["symbol"]):
        raise ReplayError("Frozen contract identity mismatch")
    return q


def start(result,frame,receipt,*,p,now,allowed):
    validate(p.exit,p.target_rupees)
    if result["status"]!="candidate" or result["card"] is None:
        raise ReplayError("Research candidate required")
    c=deepcopy(result["card"])
    q=_book(c,frame,receipt,p,allowed)
    fee=scalar(p.cost_rupees,zero=True)
    # Card cap is a displayed price per unit (combined for dual). Use the
    # original expiry decision debit cap directly when present.
    d=result["decision"] or {}
    cap=(scalar(d["entry_debit_cap"]) if c["side"]=="dual" else
         scalar(c["max_entry"])*q["quantity"])
    cap=min(cap,scalar(p.loss_budget)-fee)
    if p.hero_max_premium is not None:
        cap=min(cap,scalar(p.hero_max_premium)*q['quantity'])
    # pair_book returns validated Fraction prices; preserve exact tick arithmetic.
    worst=sum(q["worst_prices"])*q["quantity"]
    if (not 0<=now-q["available"]<=30000 or now>=p.scenario_ms or cap<=0
            or q["buy"]>cap or worst>cap):
        raise ReplayError("Frozen candidate no longer satisfies displayed entry cap")
    return {"card":c,"policy":p,"first":q,"last":q,"cap":cap,"decision_ms":now,
            "entry":None,"peak":None,"trough":None,"state":"watching",
            "reason":"Waiting for a later eligible book; no entry yet",
            "entry_ms":None,"exit_ms":None,"entry_debit":None,"exit_credit":None,
            "sampled_net_pnl":None,"last_mark_net_pnl":None,
            "events":[{"state":"watching","available_ms":now}]}


def finish(state,kind,reason,now):
    state=deepcopy(state)
    if state["state"] in TERMINAL:return state
    state.update(state=kind,reason=reason)
    state["events"].append({"state":kind,"available_ms":now})
    return state


def advance(previous,frame,receipt,*,now,allowed):
    state=deepcopy(previous)
    if state["state"] in TERMINAL:return state
    p=state["policy"]
    r=p.exit
    first,last,c=state["first"],state["last"],state["card"]
    try:
        q=_book(c,frame,receipt,p,allowed)
        if (q["identity"]!=first["identity"] or q["ticks"]!=first["ticks"]
                or day(q["available"])!=day(state["decision_ms"])
                or not 0<=now-q["available"]<=30000
                or not 0<q["available"]-last["available"]<=r.max_gap_ms
                or q["available"]<=state["decision_ms"]
                or any(a<=b for a,b in zip(q["times"],last["times"]))
                or q["spot_time"]<last["spot_time"]):
            raise ReplayError("Frozen identity, source-time or availability continuity failed")
        if p.expiry_exit_cutoff_ms is not None and now>p.expiry_exit_cutoff_ms:
            raise ReplayError("Liquidation window ended without an eligible observed book")
        state["last"]=q
        fee=scalar(p.cost_rupees,zero=True)
        qty=q["quantity"]
        structure=(c["side"]!="dual" and
            (1 if c["side"]=="call" else -1)*(scalar(q["spot"])-scalar(first["spot"]))<0)
        if state["entry"] is None:
            if r.structure_exit and structure:
                return finish(state,"invalidated","Underlying structure failed before entry",now)
            deadline=min(state["decision_ms"]+r.max_entry_delay_ms,p.scenario_ms,
                         p.expiry_entry_cutoff_ms or p.scenario_ms)
            if p.expiry_cutoff_ms is not None:
                deadline=min(deadline,p.expiry_cutoff_ms-p.expiry_min_entry_remaining_ms)
            if now>=deadline:
                return finish(state,"missed","Frozen entry window or scenario expired",now)
            if sum(q["worst_prices"])*qty>state["cap"]:
                return finish(state,"missed","Displayed ask exceeded frozen cap; no chase",now)
            if min(q["times"])<=state["decision_ms"] or q["available"]-state["decision_ms"]<r.min_entry_delay_ms:
                return state
            if (q["buy"]-q["sell"])/qty>scalar(p.max_spread_points):
                return finish(state,"invalidated","Displayed spread exceeded limit",now)
            state.update(entry=q,entry_ms=q["available"],entry_debit=float(q["buy"]),
                         state="sampled_holding",reason="Later displayed-depth hypothetical entry")
            state["events"].append({"state":"sampled_holding","available_ms":q["available"]})
        entry=state["entry"]
        mark=q["sell"]-entry["buy"]-fee
        state["peak"]=mark if state["peak"] is None else max(mark,state["peak"])
        state["trough"]=mark if state["trough"] is None else min(mark,state["trough"])
        state["last_mark_net_pnl"]=float(mark)
        if q is entry:return state
        armed=r.exit_mode=="trailing" and state["peak"]>=scalar(r.trail_activation_rupees)
        reason=("observed_stop" if mark<=-scalar(r.stop_rupees) else
                "observed_structure_failure" if r.structure_exit and structure else
                "observed_target" if r.exit_mode=="target" and mark>=scalar(p.target_rupees) else
                "observed_trailing_exit" if armed and mark<=state["peak"]-scalar(r.trail_distance_rupees) else
                "observed_expiry_liquidation" if p.expiry_exit_start_ms is not None and now>=p.expiry_exit_start_ms else
                "observed_time_exit" if q["available"]-state["entry_ms"]>=r.max_hold_ms else None)
        if reason:
            state.update(sampled_net_pnl=float(mark),exit_credit=float(q["sell"]),exit_ms=q["available"])
            return finish(state,"sampled_closed",reason,q["available"])
        return state
    except (ReplayError,EconomicsError) as exc:
        return finish(state,"incomplete",str(exc),now)


def public(state):
    if state is None:return None
    c,p,q=state["card"],state["policy"],state["last"]
    qty=q["quantity"]
    entry=state["entry"]
    fee=scalar(p.cost_rupees,zero=True)
    stop=target=trail=None
    if entry is not None:
        stop=(entry["buy"]+fee-scalar(p.exit.stop_rupees))/qty
        target=(entry["buy"]+fee+scalar(p.target_rupees))/qty
        if p.exit.exit_mode=="trailing" and state["peak"]>=scalar(p.exit.trail_activation_rupees):
            trail=(entry["buy"]+fee+state["peak"]-scalar(p.exit.trail_distance_rupees))/qty
    return {"version":"pcr-foreground-lifecycle-v1","state":state["state"],"reason":state["reason"],
            "underlying":c["underlying"],"exchange":c["exchange"],"expiry":c["expiry"],"strike":c["strike"],
            "side":c["side"],"symbol":c["symbol"],"quantity":qty,"decision_ms":state["decision_ms"],
            "quote_ms":min(q["times"]),"available_ms":q["available"],
            "spot_at_signal":c["spot"],"spot":q["spot"],
            "entry_reference":c["entry_reference"],"max_entry":float(state["cap"]/qty),
            "displayed_buy_vwap":float(q["buy"]/qty),"displayed_sell_vwap":float(q["sell"]/qty),
            "entry_ms":state["entry_ms"],"exit_ms":state["exit_ms"],"entry_debit":state["entry_debit"],
            "exit_credit":state["exit_credit"],"sampled_net_pnl":state["sampled_net_pnl"],
            "last_mark_net_pnl":state["last_mark_net_pnl"],
            "mfe_rupees":float(state["peak"]) if state["peak"] is not None else None,
            "mae_rupees":float(state["trough"]) if state["trough"] is not None else None,
            "stop_reference":float(stop) if stop is not None and stop>0 else None,
            "target_reference":float(target) if target is not None else None,
            "trail_reference":float(trail) if trail is not None and trail>0 else None,
            "actual_net_pnl":None,"qualified":False,"live_entry_authorized":False,
            "atomic_fill_verified":False,"receipt_causality_verified":False,"events":deepcopy(state["events"])}
