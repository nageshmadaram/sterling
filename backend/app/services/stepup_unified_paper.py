"""Causal research-only multi-lane paper lifecycle for Unified.

Feed observed underlying rows, qualification output, and actual option depth
from separately timestamped requests. A later quote is needed for each
simulated entry or exit. No broker writes, invented premiums, or order routes.
"""
from dataclasses import dataclass
from collections import Counter
from datetime import time
from app.services.stepup_adaptive import UnderlyingProtection, LongPremiumProtection
from app.services.stepup_unified_premium_trail import ObservedPremiumTrail, validate_config as validate_trail_config
from app.services.stepup_unified_target_extension import TargetExtension, validate_config as validate_extension_config
from app.services.stepup_dynamic_book import ms, clock
from app.services.stepup_unified import POLICIES
from app.services.stepup_unified_options import preview, MAX_QUOTE_AGE_MS
from app.services.stepup_unified_portfolio import Commitment, admission, number
from app.services.snapback_costs_v2 import statutory_charges_v2
from app.services.strategy_universe import positive


def fees(contract, side, price):
    return statutory_charges_v2(exchange=contract["exchange"],segment="OPTIONS",
                                side=side,price=price,quantity=contract["lot_size"])["total"]


def bid_observation(contract, quote, receipt, after):
    """A genuine executable-size bid can support exit even without an ask."""
    if not isinstance(quote,dict) or quote.get("instrument_token")!=contract["instrument_token"]:
        return None
    try:
        stamp=clock(quote.get("exchange_timestamp") or quote.get("timestamp"))
        level=quote["depth"]["buy"][0]
        price,qty=level["price"],level["quantity"]
        if (stamp.date()!=receipt.date() or not 0<=ms(receipt)-ms(stamp)<=MAX_QUOTE_AGE_MS
                or ms(stamp)<=after or not positive(price) or type(qty) is not int
                or qty<contract["lot_size"]):
            return None
        return price,ms(stamp)
    except (ValueError,TypeError,AttributeError,KeyError,IndexError,OverflowError):
        return None


def key_of(row):
    return row.get("key") or row["symbol"]


def original_exit_reason(outcomes, listing, transition):
    """Use the original recorded transition, not the latest ladder geometry."""
    record=outcomes.get((listing,transition))
    if not record:
        return "ORIGINAL_OUTCOME_UNAVAILABLE"
    return {"PENDING":None,"STOP_OBSERVED":"ORIGINAL_STOP_OBSERVED",
            "TARGET_OBSERVED":"ORIGINAL_TARGET_OBSERVED",
            "UNRESOLVED_GAP":"ORIGINAL_UNRESOLVED_GAP",
            "UNRESOLVED_CLOSE":"ORIGINAL_UNRESOLVED_CLOSE"}.get(record.get("outcome"),"ORIGINAL_OUTCOME_UNAVAILABLE")


@dataclass
class Intent:
    key: str
    ident: tuple
    contract: dict
    commitment: Commitment
    decided: int


@dataclass
class Position:
    intent: Intent
    commitment: Commitment
    premium: float
    entry_fee: float
    entry_at: int
    underlying: UnderlyingProtection
    premium_guard: LongPremiumProtection | ObservedPremiumTrail
    last_quote: int
    exit_reason: str | None = None
    exit_at: int | None = None
    best_observed_net: float | None = None
    worst_observed_net: float | None = None
    last_excursion_quote: int = -1
    excursion_observations: int = 0
    excursion_missing_frames: int = 0
    target_extension: TargetExtension | None = None

    def observe_excursion(self, net, stamp):
        # Diagnostic only; never feed a retrospective mark to a stop.
        if stamp <= self.last_excursion_quote:
            return
        self.last_excursion_quote = stamp
        self.best_observed_net = net if self.best_observed_net is None else max(self.best_observed_net, net)
        self.worst_observed_net = net if self.worst_observed_net is None else min(self.worst_observed_net, net)
        self.excursion_observations += 1

    def excursion_result(self, net):
        # The actual closing proxy is included even if the provider reused a
        # quote timestamp. Extrema are sampled bounds, never intraframe highs.
        best = net if self.best_observed_net is None else max(self.best_observed_net, net)
        worst = net if self.worst_observed_net is None else min(self.worst_observed_net, net)
        return {"best_observed_net_inr": best, "worst_observed_net_inr": worst,
                "observed_mfe_inr": max(0., best), "observed_mae_inr": max(0., -worst),
                "observed_peak_giveback_inr": best-net,
                "excursion_observations": self.excursion_observations,
                "excursion_missing_frames": self.excursion_missing_frames}


def excursion_summary(trades):
    """Report sampled liquidation extrema separately by direction and exit reason."""
    if any("observed_mfe_inr" not in t for t in trades):
        return None
    def metrics(rows):
        n=len(rows)
        return {"closed_trades":n,
                "mean_observed_mfe_inr":sum(t["observed_mfe_inr"] for t in rows)/n if n else None,
                "mean_observed_mae_inr":sum(t["observed_mae_inr"] for t in rows)/n if n else None,
                "mean_observed_peak_giveback_inr":sum(t["observed_peak_giveback_inr"] for t in rows)/n if n else None,
                "positive_peak_nonpositive_exit_count":sum(t["observed_mfe_inr"]>0 and t["net"]<=0 for t in rows),
                "trades_with_missing_mark_frames":sum(t["excursion_missing_frames"]>0 for t in rows),
                "mean_entry_delay_ms":sum(t["entry_delay_ms"] for t in rows)/n if n else None,
                "mean_exit_delay_ms":sum(t["exit_delay_ms"] for t in rows)/n if n else None}
    return {"all":metrics(trades),
            "by_side":{side:metrics([t for t in trades if t["side"]==side]) for side in ("CE","PE")},
            "by_exit_reason":{reason:metrics([t for t in trades if t["exit_reason"]==reason])
                              for reason in sorted({t["exit_reason"] for t in trades})},
            "qualification":"Observed bid liquidation proxies only; missing and intraframe prices are not reconstructed."}


class PaperLane:
    def __init__(self, policy, limits, *, slippage_bps, premium_risk_fraction, max_spread_fraction, premium_trailing=None, target_extension=None):
        if policy not in (*POLICIES, 'sectoral'):
            raise ValueError("unknown Unified policy")
        if not number(slippage_bps) or not 0<=slippage_bps<=100:
            raise ValueError("invalid slippage scenario")
        if not number(premium_risk_fraction) or not 0<premium_risk_fraction<1:
            raise ValueError("explicit premium stop required")
        if not number(max_spread_fraction) or not 0<max_spread_fraction<1:
            raise ValueError("explicit spread limit required")
        self.policy,self.limits=policy,limits
        self.slippage_bps=slippage_bps
        self.risk_fraction=premium_risk_fraction
        self.premium_trailing=validate_trail_config(premium_trailing) if premium_trailing is not None else None
        self.target_extension=validate_extension_config(target_extension) if target_extension is not None else None
        self.max_spread=max_spread_fraction
        self.slip=slippage_bps/10000
        self.pending={}
        self.positions={}
        self.used=set()
        self.trades=[]
        self.events=[]
        self.net=0.
        self.last_at=-1
        self.day=None
        self.finished=False
        self.peak_committed=0.
        self.peak_positions=0
        self.mark_peak=0.
        self.mark_drawdown=0.
        self.mark_frames=0
        self.missing_mark_frames=0
        self.session_halted=False
        # Counts describe candidate-frame observations, not distinct trades.
        self.entry_rejections={side:Counter() for side in ('CE','PE')}
        self.recorded_rejection_reasons=set()

    def record_entry_rejection(self, at, ident, side, reason):
        self.entry_rejections[side][reason]+=1
        # One reason event per signal and reason, not one per polling frame.
        key=(ident,side,reason)
        if key not in self.recorded_rejection_reasons:
            self.recorded_rejection_reasons.add(key)
            self.emit("ENTRY_REJECTED_OBSERVED",at,ident,side=side,reason=reason)

    def required_contracts(self):
        return {x.contract["key"]:x.contract for x in self.pending.values()} | {
            x.intent.contract["key"]:x.intent.contract for x in self.positions.values()}

    def emit(self, kind, at, ident, **details):
        self.events.append({"policy":self.policy,"kind":kind,"receipt_ms":at,
                            "signal_id":list(ident),"live_execution":False,**details})

    def commitments(self, exclude=None):
        return [p.commitment for k,p in self.positions.items() if k!=exclude]+[
            p.commitment for k,p in self.pending.items() if k!=exclude]

    def entry_check(self, contract, quote, receipt):
        p=preview(contract,quote,receipt,slippage_bps=self.slippage_bps)
        if p["status"]!="OBSERVED_DEPTH":
            return None, "MISSING_OR_INVALID_DEPTH"
        if p["spread_fraction"]>self.max_spread:
            return None, "SPREAD_LIMIT"
        # Do not open a position whose immediate modeled liquidation already
        # consumes the entire planned premium stop.
        if p["round_trip_friction_inr"] >= p["ask"]*(1+self.slip)*contract["lot_size"]*self.risk_fraction:
            return None, "FRICTION_EXHAUSTS_STOP_BUDGET"
        return p, None

    def entry_preview(self, contract, quote, receipt):
        return self.entry_check(contract,quote,receipt)[0]

    def exit(self, p, reason, at):
        if p.exit_reason is None:
            p.exit_reason,p.exit_at=reason,at
            self.emit("EXIT_INTENT",at,p.intent.ident,reason=reason)

    def step(self, rows, evaluation, contracts, quotes, underlying_at, started, receipt, *, correlation=None, original_outcomes=None, premium_entry_gate=None):
        """Contracts keyed by underlying; depth keyed by exchange-qualified contract.

        The caller must capture all selected and required held/pending contract
        quotes, not only the latest ATM. No fill can precede its own intent.
        Rows/evaluation must be produced before the option request starts.
        """
        if self.finished or not all(x.tzinfo is not None for x in (underlying_at,started,receipt)):
            raise ValueError("invalid or finished research session")
        at,request,underlying_ms=ms(receipt),ms(started),ms(underlying_at)
        if not (self.last_at < request <= at and underlying_ms<=request
                and underlying_at.date()==started.date()==receipt.date()
                and (self.day is None or self.day==receipt.date())):
            raise ValueError("noncausal research frame")
        self.last_at,self.day=at,receipt.date()
        fresh=0<=at-underlying_ms<=30_000
        current={key_of(r):r for r in evaluation["raw_watches"]} if fresh else {}
        def qualifies(k, ident, side):
            r=current.get(k,{})
            return (r.get("economic_id")==ident[0] and r.get("transitions")==ident[1]
                    and r.get("direction")==side and r.get("decisions",{}).get(self.policy,{}).get("qualified") is True)
        # Existing positions remain independent of rank. No entry can spend
        # proceeds from an exit observed in this same option response.
        before_net=self.net
        open_before=list(self.positions.items())
        # Reconcile existing liquidation evidence before any pending fill.
        # Do not admit additional risk on a missing mark or breached loss limit.
        prior_equity=before_net
        prior_mark_complete=True
        for _,pos in open_before:
            contract=pos.intent.contract
            mark=bid_observation(contract,quotes.get(contract["key"]),receipt,-1)
            if mark is None or mark[1]<pos.last_quote:
                prior_mark_complete=False
                pos.excursion_missing_frames+=1
                if isinstance(pos.premium_guard,ObservedPremiumTrail):
                    pos.premium_guard.break_continuity()
                continue
            sell=mark[0]*(1-self.slip)
            mark_net=(sell-pos.premium)*contract["lot_size"]-pos.entry_fee-fees(contract,"SELL",sell)
            prior_equity+=mark_net
            pos.observe_excursion(mark_net,mark[1])
        if before_net<=-self.limits.capital*self.limits.max_session_loss_fraction or (
                prior_mark_complete and prior_equity<=-self.limits.capital*self.limits.max_session_loss_fraction):
            self.session_halted=True
            for _,pos in open_before:
                self.exit(pos,"SESSION_LOSS_LIMIT",at)
        for k,intent in list(self.pending.items()):
            c=intent.contract
            row=rows.get(intent.key,{})
            side="BUY" if c["side"]=="CE" else "SELL"
            p=self.entry_preview(c,quotes.get(c["key"]),receipt)
            fresh_quote=bool(p and ms(clock(p["quote_time"]))>intent.decided)
            del self.pending[k]
            reason=None
            if (self.session_halted or not prior_mark_complete or not fresh or not qualifies(intent.key,intent.ident,side)
                    or (original_outcomes is not None and original_exit_reason(original_outcomes,intent.key,intent.ident[1]) is not None)
                    or receipt.time()>=time(15,0)
                    or not time(9,15)<=receipt.time()<time(15,30)):
                reason="SIGNAL_INVALIDATED"
            elif not fresh_quote or request<=intent.decided:
                reason="NO_LATER_EXECUTABLE_DEPTH"
            else:
                commitment=Commitment(k,intent.commitment.sector,c["side"],p["one_lot_cash_inr"])
                reason=admission(self.limits,self.commitments(),commitment,before_net,correlation=correlation)
                if reason is None and premium_entry_gate is not None:
                    reason=premium_entry_gate(c)
                    if reason:
                        self.record_entry_rejection(at,intent.ident,c["side"],"PENDING:"+reason)
            if reason:
                self.emit("ENTRY_CANCELLED",at,intent.ident,reason=reason)
                continue
            try:
                guard=UnderlyingProtection.start(side,row["ltp"],row["stop"],row["target"])
                premium=p["ask"]*(1+self.slip)
                premium_guard=(LongPremiumProtection.start(premium,c["lot_size"],risk_fraction=self.risk_fraction)
                               if self.premium_trailing is None else
                               ObservedPremiumTrail(premium,c["lot_size"],self.risk_fraction,self.premium_trailing))
            except (ValueError,TypeError,KeyError):
                self.emit("ENTRY_CANCELLED",at,intent.ident,reason="INVALID_CURRENT_GEOMETRY")
                continue
            self.positions[k]=Position(intent,commitment,premium,fees(c,"BUY",premium),at,
                                      guard,premium_guard,ms(clock(p["quote_time"])))
            # Entry-frame bid is from the same real depth preview as the ask.
            position=self.positions[k]
            sell=p["bid"]*(1-self.slip)
            mark_net=(sell-premium)*c["lot_size"]-position.entry_fee-fees(c,"SELL",sell)
            position.observe_excursion(mark_net,position.last_quote)
            if isinstance(position.premium_guard,ObservedPremiumTrail):
                position.premium_guard.seed(mark_net,position.last_quote)
            if self.target_extension is not None:
                position.target_extension=TargetExtension(self.target_extension)
                position.target_extension.observe(mark_net,position.last_quote)
            self.emit("PAPER_OPEN",at,intent.ident,contract=c,premium_proxy=premium,
                      cash_committed=commitment.cash)
        self.peak_committed=max(self.peak_committed,sum(p.commitment.cash for p in self.positions.values()))
        self.peak_positions=max(self.peak_positions,len(self.positions))
        for k,p in open_before:
            c=p.intent.contract
            row=rows.get(p.intent.key,{})
            q=bid_observation(c,quotes.get(c["key"]),receipt,
                              max(p.last_quote,p.exit_at or -1))
            if p.exit_reason is not None and request>p.exit_at and q and receipt.time()<time(15,30):
                sell=q[0]*(1-self.slip)
                gross=(sell-p.premium)*c["lot_size"]
                net=gross-p.entry_fee-fees(c,"SELL",sell)
                self.net+=net
                trade={"contract":c["key"],"side":c["side"],"quantity":c["lot_size"],
                       "entry_at":p.entry_at,"exit_at":at,"buy_price_proxy":p.premium,
                       "sell_price_proxy":sell,"gross":gross,"net":net,"exit_reason":p.exit_reason,
                       "entry_delay_ms":p.entry_at-p.intent.decided,"exit_delay_ms":at-p.exit_at,
                       **p.excursion_result(net)}
                if isinstance(p.premium_guard,ObservedPremiumTrail):
                    trade["premium_trailing_evidence"]=p.premium_guard.evidence()
                if p.target_extension is not None:
                    trade["target_extension_evidence"]=p.target_extension.evidence()
                self.trades.append(trade)
                del self.positions[k]
                self.emit("PAPER_CLOSED",at,p.intent.ident,trade=trade)
                continue
            if p.exit_reason is not None:
                continue
            extension=p.target_extension
            extension_net=None
            if extension is not None:
                if q:
                    sell=q[0]*(1-self.slip)
                    extension_net=(sell-p.premium)*c["lot_size"]-p.entry_fee-fees(c,"SELL",sell)
                    extension.observe(extension_net,q[1])
                else:
                    extension.reset()
            if receipt.time()>=time(15,20):
                self.exit(p,"SESSION_TIME_EXIT",at)
            elif original_outcomes is not None:
                reason=original_exit_reason(original_outcomes,p.intent.key,p.intent.ident[1])
                if extension is not None and extension.started_at is not None:
                    reason=extension.exit_reason(reason,row if fresh else {},extension_net,q[1] if q else None,at,c["side"])
                    if reason:
                        self.exit(p,reason,at)
                elif reason=="ORIGINAL_TARGET_OBSERVED" and extension is not None:
                    record=original_outcomes.get((p.intent.key,p.intent.ident[1]),{})
                    rejection=(extension.consider(record,row,extension_net,q[1],at,
                                p.premium_guard.risk_inr,p.premium_guard.stop_net_inr,c["side"])
                               if fresh and q else "POST_TARGET_EVIDENCE_UNAVAILABLE")
                    if rejection:
                        extension.decision=rejection
                        self.emit("TARGET_EXTENSION_REJECTED",at,p.intent.ident,reason=rejection)
                        self.exit(p,reason,at)
                    else:
                        self.emit("TARGET_EXTENDED",at,p.intent.ident,**extension.evidence())
                elif reason:
                    self.exit(p,reason,at)
                elif not fresh or not row.get("data_eligible") or not positive(row.get("ltp")):
                    self.exit(p,"UNDERLYING_DATA_UNAVAILABLE",at)
            elif not fresh or not row.get("data_eligible") or not positive(row.get("ltp")):
                self.exit(p,"UNDERLYING_DATA_UNAVAILABLE",at)
            else:
                reason=p.underlying.observe(row["ltp"])
                if reason:
                    self.exit(p,reason,at)
            if q:
                p.last_quote=q[1]
                sell=q[0]*(1-self.slip)
                liquidation=(sell-p.premium)*c["lot_size"]-p.entry_fee-fees(c,"SELL",sell)
                reason=(p.premium_guard.observe(liquidation,q[1])
                        if isinstance(p.premium_guard,ObservedPremiumTrail)
                        else p.premium_guard.observe(liquidation))
                if reason:
                    self.exit(p,reason,at)
            elif at-p.last_quote>30_000:
                self.exit(p,"OPTION_DEPTH_STALE",at)
        # Mark every open long option at the available real bid, net of
        # modeled liquidation costs. Never forward-fill an absent mark.
        equity=self.net
        complete=True
        for p in self.positions.values():
            c=p.intent.contract
            q=bid_observation(c,quotes.get(c["key"]),receipt,-1)
            if q is None or q[1]<p.last_quote:
                complete=False
                continue
            sell=q[0]*(1-self.slip)
            equity+=(sell-p.premium)*c["lot_size"]-p.entry_fee-fees(c,"SELL",sell)
        if complete:
            self.mark_frames+=1
            self.mark_peak=max(self.mark_peak,equity)
            self.mark_drawdown=max(self.mark_drawdown,self.mark_peak-equity)
        else:
            self.missing_mark_frames+=1
        if self.net<=-self.limits.capital*self.limits.max_session_loss_fraction or (
                complete and equity<=-self.limits.capital*self.limits.max_session_loss_fraction):
            self.session_halted=True
        if self.session_halted:
            for k,intent in list(self.pending.items()):
                self.emit("ENTRY_CANCELLED",at,intent.ident,reason="SESSION_LOSS_LIMIT")
                del self.pending[k]
            for p in self.positions.values():
                self.exit(p,"SESSION_LOSS_LIMIT",at)
        if self.session_halted or not complete or not fresh or not time(9,15)<=receipt.time()<time(15,0):
            return
        for r in evaluation["lanes"][self.policy]:
            key=key_of(r)
            ident=(r["economic_id"],r["transitions"])
            k=ident[0]
            if ident in self.used or k in self.positions or k in self.pending:
                continue
            c=contracts.get(key)
            side="CE" if r["direction"]=="BUY" else "PE"
            if not c or c["side"]!=side:
                self.record_entry_rejection(at,ident,side,"NO_MATCHING_CONTRACT")
                continue
            p, rejection=self.entry_check(c,quotes.get(c["key"]),receipt)
            if not p:
                self.record_entry_rejection(at,ident,side,rejection)
                continue
            if premium_entry_gate is not None:
                rejection=premium_entry_gate(c)
                if rejection:
                    self.record_entry_rejection(at,ident,side,rejection)
                    continue
            commitment=Commitment(k,r.get("sector"),side,p["one_lot_cash_inr"])
            reason=admission(self.limits,self.commitments(),commitment,self.net,correlation=correlation)
            if reason:
                self.record_entry_rejection(at,ident,side,"PORTFOLIO:"+reason)
                self.emit("PORTFOLIO_REJECTED",at,ident,reason=reason)
                continue
            self.used.add(ident)
            self.pending[k]=Intent(key,ident,c,commitment,at)
            self.emit("ENTRY_INTENT",at,ident,contract=c,reserved_cash=commitment.cash)

    def finish(self):
        if self.finished:
            raise ValueError("already finalized")
        self.finished=True
        for intent in self.pending.values():
            self.emit("ENTRY_CANCELLED",self.last_at,intent.ident,reason="CAPTURE_ENDED")
        self.pending.clear()
        for p in self.positions.values():
            self.emit("PAPER_UNRESOLVED",self.last_at,p.intent.ident,reason=p.exit_reason or "CAPTURE_ENDED")
        wins=sum(max(0,t["net"]) for t in self.trades)
        losses=sum(max(0,-t["net"]) for t in self.trades)
        deltas=Counter()
        for t in self.trades:
            deltas[t["exit_at"]]+=t["net"]
        equity=peak=drawdown=0.
        for at,delta in sorted(deltas.items()):
            equity+=delta
            peak=max(peak,equity)
            drawdown=max(drawdown,peak-equity)
        side_metrics={}
        for side in ("CE","PE"):
            trades=[t for t in self.trades if t["side"]==side]
            side_metrics[side]={"closed_trades":len(trades),"net_closed_pnl":sum(t["net"] for t in trades)}
        return {"policy":self.policy,"slippage_bps":self.slippage_bps,"closed_trades":len(self.trades),
                "gross_closed_pnl":sum(t["gross"] for t in self.trades),
                "modeled_charges":sum(t["gross"]-t["net"] for t in self.trades),
                "net_expectancy":self.net/len(self.trades) if self.trades else None,
                "profit_factor":wins/losses if losses else None,
                "win_rate":sum(t["net"]>0 for t in self.trades)/len(self.trades) if self.trades else None,
                "closed_trade_drawdown":drawdown,
                "observed_mark_drawdown":self.mark_drawdown if self.mark_frames else None,
                "complete_mark_drawdown":self.mark_drawdown if self.mark_frames and not self.missing_mark_frames else None,
                "mark_frames":self.mark_frames,"missing_mark_frames":self.missing_mark_frames,
                "session_halted":self.session_halted,"peak_cash_committed":self.peak_committed,
                "peak_positions":self.peak_positions,"by_side":side_metrics,
                **({"premium_trailing":dict(self.premium_trailing)} if self.premium_trailing is not None else {}),
                **({"target_extension":dict(self.target_extension)} if self.target_extension is not None else {}),
                "observed_excursions":excursion_summary(self.trades),
                "event_counts":dict(Counter(e["kind"] for e in self.events)),
                "entry_rejection_observations_by_side":{side:dict(counts) for side,counts in self.entry_rejections.items()},
                "unresolved_positions":len(self.positions),"net_closed_pnl":self.net,
                "complete_net_pnl":self.net if not self.positions else None,
                "trades":self.trades,"events":self.events,"live_execution":False,
                "promotion_eligible":False,"qualification":"Observed depth paper proxies, not actual fills."}
