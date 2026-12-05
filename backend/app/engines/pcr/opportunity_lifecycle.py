"""Research-only lifecycle for the comparative continuation decision.

Source-time sampled books, not receipt-causal fills. No qualified state, order
intent, live position, or actual realized P&L is produced by this module.
"""
from dataclasses import dataclass

from app.engines.pcr.continuation_selection import select
from app.engines.pcr.sampled_replay import day, ReplayError
from app.engines.pcr.archive_evidence import positive
from app.engines.pcr.btst_research import Observation, quote
from app.engines.pcr.execution_economics import scalar, EconomicsError


VERSION="pcr-continuation-lifecycle-v1"


@dataclass(frozen=True)
class ExitRules:
    min_entry_delay_ms: int
    max_entry_delay_ms: int
    max_gap_ms: int
    max_hold_ms: int
    stop_rupees: float
    trail_activation_rupees: float
    trail_distance_rupees: float
    exit_mode: str
    structure_exit: bool


def validate(r, target):
    if (not isinstance(r,ExitRules) or any(type(t) is not int or not 1<=t<=600000 for t in
            (r.min_entry_delay_ms,r.max_entry_delay_ms,r.max_gap_ms,r.max_hold_ms))
            or not r.min_entry_delay_ms<=r.max_entry_delay_ms<=r.max_gap_ms<=180000
            or r.exit_mode not in ("target","trailing") or type(r.structure_exit) is not bool):
        raise ReplayError("Explicit bounded lifecycle rules required")
    try:
        scalar(r.stop_rupees)
        scalar(r.trail_distance_rupees)
        if scalar(r.trail_activation_rupees)<scalar(target):
            raise ReplayError("Trailing activation cannot precede net target")
    except EconomicsError as exc:
        raise ReplayError(str(exc)) from exc


@dataclass(frozen=True)
class BookRules:
    lots: int
    max_receipt_lag_ms: int


def lifecycle(frames,curve,later,*,expiry,rules,exit_rules,min_spot_bps,min_imbalance,session_allowed):
    validate(exit_rules,rules.target_rupees)
    if not isinstance(later,list) or len(later)>117:
        raise ReplayError("Bounded later archive slice required")
    decision=select(frames,curve,expiry=expiry,rules=rules,min_spot_bps=min_spot_bps,
                    min_imbalance=min_imbalance,session_allowed=session_allowed)
    out={"version":VERSION,"qualified":False,"decision":decision,"setup_state":"INVALIDATED",
         "sampled_state":"not_entered","reason":decision["reason"],"events":[],
         "card":None,"sampled_net_pnl":None,"actual_net_pnl":None,"last_mark_net_pnl":None,
         "mfe_rupees":None,"mae_rupees":None,"entry_ms":None,"exit_ms":None,
         "entry_debit":None,"exit_credit":None,"receipt_causality_verified":False,
         "performance_verified":False,"live_entry_authorized":False}
    if decision["status"]!="candidate":
        return out
    k=decision["selected_strike"]
    side=decision["atm_baseline"]["side"]
    cmp=decision["comparison"]
    chosen=next(r for r in cmp["rows"] if r["strike"]==k)
    stamp=cmp["decision_source_ms"]
    b=BookRules(rules.lots,rules.max_skew_ms)
    def book(f,available=None):
        # Available is a source-time proxy only; never claim actual receipt.
        row=next((r for e in f.get("expiries",[]) if e.get("expiry")==expiry
                  for r in e.get("rows",[]) if r.get("strike")==k),None)
        if row is None:
            raise ReplayError("Selected contract missing")
        if available is None:
            times=(row.get(side+"_asof_ms"),f.get("spot_asof_ms"))
            if not all(type(t) is int and t>0 for t in times):
                raise ReplayError("Missing selected quote or spot source time")
            available=max(times)
        q=quote(Observation(f,available),expiry,k,side,b,session_allowed)
        return q,row
    first,row=book(frames[-1],stamp)
    tick=scalar(first["tick"])
    cap=scalar(chosen["max_single_leg_price"])
    # Exact tick-grid recheck and independently enforce full-debit budget.
    cap=(cap//tick)*tick
    fee=scalar(rules.cost_rupees,zero=True)
    cap=min(cap,((scalar(rules.loss_budget)-fee)//(tick*first["quantity"]))*tick)
    if cap<=0 or first["buy_exact"]["worst_price"]>cap:
        raise ReplayError("Selected entry cap is not admissible")
    quantity=first["quantity"]
    card={"underlying":first["scope"][1],"exchange":first["scope"][2],"expiry":expiry,"strike":k,"side":side,
          "symbol":first["identity"][0][0],"quantity":quantity,"signal_ms":stamp,
          "quote_ms":first["stamp"],"spot_at_signal":first["spot"],"spot_at_last_observation":first["spot"],
          "ltp":row[side+"_price"],"bid":row[side+"_bid"],"ask":row[side+"_ask"],
          "entry_reference":float(first["buy_exact"]["vwap"]),"max_entry":float(cap),
          "entry_vwap":None,"exit_vwap":None,"cost_rupees":rules.cost_rupees,
          "stop_reference":None,"target_reference":None,"trail_reference":None}
    out.update(setup_state="RESEARCH_CANDIDATE",sampled_state="watching",reason=None,card=card)
    def event(state,t,reason):
        out["events"].append({"state":state,"source_ms":t,"reason":reason})
    event("DETECTED",stamp,"Original continuation conditions")
    event("RESEARCH_CANDIDATE",stamp,"Selected contract passed comparative economics")
    def finish(setup,state,reason,t):
        out.update(setup_state=setup,sampled_state=state,reason=reason)
        event(state,t,reason)
        return out
    last=first
    entry=None
    peak=trough=None
    sign=1 if side=="call" else -1
    for f in later:
        try:
            q,row=book(f)
            if (q["scope"]!=first["scope"] or q["identity"]!=first["identity"] or q["tick"]!=first["tick"]
                    or day(q["available"])!=day(stamp) or not 0<q["available"]-last["available"]<=exit_rules.max_gap_ms
                    or q["stamp"]<=last["stamp"] or q["spot_time"]<last["spot_time"]):
                raise ReplayError("Contract, session or observation continuity failed")
        except (ReplayError,EconomicsError) as exc:
            return finish("INVALIDATED","incomplete",str(exc),last["available"])
        last=q
        card.update(quote_ms=q["stamp"],spot_at_last_observation=q["spot"],ltp=row.get(side+"_price") if positive(row.get(side+"_price")) else None,
                    bid=row[side+"_bid"],ask=row[side+"_ask"])
        structure=sign*(scalar(q["spot"])-scalar(first["spot"]))<0
        if entry is None:
            if exit_rules.structure_exit and structure:
                return finish("INVALIDATED","not_entered","Underlying structure failed before entry",q["available"])
            if q["available"]-stamp>exit_rules.max_entry_delay_ms:
                return finish("MISSED","not_entered","Entry window expired",q["available"])
            if q["buy_exact"]["worst_price"]>cap:
                return finish("MISSED","not_entered","Displayed ask depth exceeded frozen cap; no chase",q["available"])
            if q["stamp"]-stamp<exit_rules.min_entry_delay_ms:
                continue
            if q["buy_exact"]["vwap"]-q["sell_exact"]["vwap"]>scalar(rules.max_spread_points):
                return finish("INVALIDATED","not_entered","Displayed spread exceeded limit",q["available"])
            entry=q
            out.update(sampled_state="sampled_holding",entry_ms=q["available"],entry_debit=float(q["buy_exact"]["amount"]))
            price=q["buy_exact"]["vwap"]
            stop=price+(fee-scalar(exit_rules.stop_rupees))/quantity
            card.update(entry_vwap=float(price),stop_reference=float(stop) if stop>0 else None,
                        target_reference=float(price+(fee+scalar(rules.target_rupees))/quantity))
            event("sampled_entry",q["available"],"Later full-depth hypothetical entry")
        mark=q["sell_exact"]["amount"]-entry["buy_exact"]["amount"]-fee
        peak=mark if peak is None else max(peak,mark)
        trough=mark if trough is None else min(trough,mark)
        out.update(last_mark_net_pnl=float(mark),mfe_rupees=float(peak),mae_rupees=float(trough))
        armed=exit_rules.exit_mode=="trailing" and peak>=scalar(exit_rules.trail_activation_rupees)
        if armed:
            trail=entry["buy_exact"]["vwap"]+(fee+peak-scalar(exit_rules.trail_distance_rupees))/quantity
            card["trail_reference"]=float(trail) if trail>0 else None
        if q is entry:
            continue
        reason=("observed_stop" if mark<=-scalar(exit_rules.stop_rupees) else
                "observed_structure_failure" if exit_rules.structure_exit and structure else
                "observed_target" if exit_rules.exit_mode=="target" and mark>=scalar(rules.target_rupees) else
                "observed_trailing_exit" if armed and mark<=peak-scalar(exit_rules.trail_distance_rupees) else
                "observed_time_exit" if q["available"]-out["entry_ms"]>=exit_rules.max_hold_ms else None)
        if reason:
            card["exit_vwap"]=float(q["sell_exact"]["vwap"])
            out.update(sampled_net_pnl=float(mark),exit_credit=float(q["sell_exact"]["amount"]),exit_ms=q["available"])
            return finish("INVALIDATED" if reason=="observed_structure_failure" else "RESEARCH_CANDIDATE",
                          "sampled_closed",reason,q["available"])
    return finish("RESEARCH_CANDIDATE","incomplete","Archive ended before observed entry or exit rule",last["available"])
