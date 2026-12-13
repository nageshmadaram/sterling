"""Causal research-only multi-lane paper lifecycle for Unified.

Feed observed underlying rows, qualification output, and actual option depth
from separately timestamped requests. A later quote is needed for each
simulated entry or exit. No broker writes, invented premiums, or order routes.
"""
from dataclasses import dataclass
from collections import Counter
from datetime import datetime, time
from math import isclose
from app.services.stepup_adaptive import UnderlyingProtection, LongPremiumProtection, validate_trailing_controls
from app.services.stepup_dynamic_book import ms, clock
from app.services.stepup_unified import POLICIES
from app.services.stepup_unified_options import preview, MAX_QUOTE_AGE_MS, same_contract, add_required_contract, quote_matches_contract
from app.services.stepup_unified_portfolio import Commitment, admission, number
from app.services.snapback_costs_v2 import statutory_charges_v2
from app.services.strategy_universe import positive


def fees(contract, side, price):
    return statutory_charges_v2(exchange=contract["exchange"],segment="OPTIONS",
                                side=side,price=price,quantity=contract["lot_size"])["total"]


def bid_observation(contract, quote, receipt, after):
    """A genuine executable-size bid can support exit even without an ask."""
    if not quote_matches_contract(contract,quote):
        return None
    try:
        stamp=clock(quote.get("exchange_timestamp") or quote.get("timestamp"))
        level=quote["depth"]["buy"][0]
        price,qty=level["price"],level["quantity"]
        # A missing/empty ask is not an obstacle to selling into valid bid
        # depth, but a reported positive ask below the bid is contradictory.
        asks=quote["depth"].get("sell")
        if isinstance(asks,list) and asks and isinstance(asks[0],dict):
            ask=asks[0].get("price")
            if positive(ask) and positive(price) and price>ask:
                return None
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


def validate_entry_controls(controls):
    """Optional predeclared research challenger; baseline unchanged by default."""
    if controls is None:
        return None
    fields={"max_intent_age_ms","min_bid_return","max_ask_return","min_remaining_rr"}
    if not isinstance(controls,dict) or not fields<=set(controls)<=fields|{"max_signal_age_ms"}:
        raise ValueError("explicit entry control settings required")
    if "max_signal_age_ms" in controls:
        maximum=controls["max_signal_age_ms"]
        if type(maximum) is not int or maximum<=0:
            raise ValueError("invalid original signal age limit")
    age=controls["max_intent_age_ms"]
    if (type(age) is not int or age<=0
            or not number(controls["min_bid_return"]) or controls["min_bid_return"]<0
            or not number(controls["max_ask_return"]) or controls["max_ask_return"]<0
            or not number(controls["min_remaining_rr"]) or controls["min_remaining_rr"]<=0):
        raise ValueError("invalid entry controls")
    return dict(controls)


def entry_signal_age_reason(row, receipt, controls):
    """Measure original qualification age, not the latest ticker or intent age."""
    if controls is None or "max_signal_age_ms" not in controls:
        return None
    try:
        stamp=datetime.fromisoformat(row["original_qualified_at"])
        if stamp.tzinfo is None or receipt.tzinfo is None:
            raise ValueError("explicit qualification clock required")
        stamp=stamp.astimezone(receipt.tzinfo)
        if stamp.date()!=receipt.date() or stamp>receipt:
            raise ValueError("noncausal qualification clock")
        age=ms(receipt)-ms(stamp)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        return "ORIGINAL_SIGNAL_AGE_UNAVAILABLE"
    if age>controls["max_signal_age_ms"]:
        return "ORIGINAL_SIGNAL_EXPIRED"
    return None


def entry_geometry_reason(row, side, controls):
    if controls is None:
        return None
    price,stop,target=(row.get(k) for k in ("ltp","stop","target"))
    if side not in ("BUY","SELL") or not all(number(v) and v>0 for v in (price,stop,target)):
        return "ENTRY_GEOMETRY_UNAVAILABLE"
    sign=1 if side=="BUY" else -1
    risk,reward=sign*(price-stop),sign*(target-price)
    if risk<=0 or reward<=0 or reward/risk<controls["min_remaining_rr"]:
        return "ENTRY_EXHAUSTED"
    return None


def entry_confirmation_reason(intent, current, at, controls):
    if controls is None:
        return None
    anchor=getattr(intent,"first_decided",None)
    anchor=intent.decided if anchor is None else anchor
    if not (anchor<=intent.decided<at and at-anchor<=controls["max_intent_age_ms"]):
        return "ENTRY_INTENT_EXPIRED"
    bid,ask=current.get("bid"),current.get("ask")
    if not all(number(v) and v>0 for v in (bid,ask,intent.reference_bid,intent.reference_ask)):
        return "PREMIUM_MOMENTUM_UNAVAILABLE"
    bid_return=(bid-intent.reference_bid)/intent.reference_bid
    ask_return=(ask-intent.reference_ask)/intent.reference_ask
    minimum,maximum=controls["min_bid_return"],controls["max_ask_return"]
    if not all(number(v) for v in (bid_return,ask_return)):
        return "PREMIUM_MOMENTUM_UNAVAILABLE"
    if bid_return<minimum and not isclose(bid_return,minimum,rel_tol=1e-12,abs_tol=1e-12):
        return "PREMIUM_MOMENTUM_UNCONFIRMED"
    if ask_return>maximum and not isclose(ask_return,maximum,rel_tol=1e-12,abs_tol=1e-12):
        return "PREMIUM_ENTRY_EXHAUSTED"
    return None


def validate_target_extension_controls(controls):
    """Explicit prospective-only overlay; no default extension."""
    if controls is None:
        return None
    if (not isinstance(controls,dict) or set(controls)!={"min_locked_r","max_extension_ms"}
            or not number(controls["min_locked_r"]) or controls["min_locked_r"]<=0
            or type(controls["max_extension_ms"]) is not int or controls["max_extension_ms"]<=0):
        raise ValueError("invalid target extension controls")
    return dict(controls)


def entry_session_loss_reason(limits, marked_equity, preview):
    """Reject a fill whose immediate modeled friction breaches the loss limit."""
    friction=preview.get("round_trip_friction_inr")
    if not number(marked_equity) or not number(friction) or friction<0:
        return "ENTRY_LIQUIDATION_EVIDENCE_UNAVAILABLE"
    if marked_equity-friction<=-limits.capital*limits.max_session_loss_fraction:
        return "PROJECTED_SESSION_LOSS_LIMIT"
    return None


@dataclass
class Intent:
    key: str
    ident: tuple
    contract: dict
    commitment: Commitment
    decided: int
    reference_bid: float | None = None
    reference_ask: float | None = None
    first_decided: int | None = None


@dataclass
class Position:
    intent: Intent
    commitment: Commitment
    premium: float
    entry_fee: float
    entry_at: int
    underlying: UnderlyingProtection
    premium_guard: LongPremiumProtection
    last_quote: int
    exit_reason: str | None = None
    exit_at: int | None = None
    extension_deadline: int | None = None


class PaperLane:
    def __init__(self, policy, limits, *, slippage_bps, premium_risk_fraction, max_spread_fraction, entry_controls=None, trailing_controls=None, target_extension_controls=None):
        if policy not in (*POLICIES, 'sectoral'):
            raise ValueError("unknown Unified policy")
        if not number(slippage_bps) or not 0<=slippage_bps<=100:
            raise ValueError("invalid slippage scenario")
        if not number(premium_risk_fraction) or not 0<premium_risk_fraction<1:
            raise ValueError("explicit premium stop required")
        if not number(max_spread_fraction) or not 0<max_spread_fraction<1:
            raise ValueError("explicit spread limit required")
        self.entry_controls=validate_entry_controls(entry_controls)
        self.trailing_controls=validate_trailing_controls(trailing_controls)
        self.target_extension_controls=validate_target_extension_controls(target_extension_controls)
        self.policy,self.limits=policy,limits
        self.slippage_bps=slippage_bps
        self.risk_fraction=premium_risk_fraction
        self.max_spread=max_spread_fraction
        self.slip=slippage_bps/10000
        self.pending={}
        self.positions={}
        self.used=set()
        # One fresh-depth retry per transition, only after an unfilled
        # intent is cancelled for missing executable evidence. Filled or
        # invalidated transitions remain consumed.
        self.depth_retry_after={}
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

    def required_contracts(self):
        required={}
        for x in self.pending.values():
            add_required_contract(required,x.contract)
        for x in self.positions.values():
            add_required_contract(required,x.intent.contract)
        return required

    def emit(self, kind, at, ident, **details):
        self.events.append({"policy":self.policy,"kind":kind,"receipt_ms":at,
                            "signal_id":list(ident),"live_execution":False,**details})

    def commitments(self, exclude=None):
        return [p.commitment for k,p in self.positions.items() if k!=exclude]+[
            p.commitment for k,p in self.pending.items() if k!=exclude]

    def entry_preview(self, contract, quote, receipt):
        p=preview(contract,quote,receipt,slippage_bps=self.slippage_bps)
        if p["status"]!="OBSERVED_DEPTH" or p["spread_fraction"]>self.max_spread:
            return None
        # Do not open a position whose immediate modeled liquidation already
        # consumes the entire planned premium stop.
        if p["round_trip_friction_inr"] >= p["ask"]*(1+self.slip)*contract["lot_size"]*self.risk_fraction:
            return None
        return p

    def exit(self, p, reason, at):
        if p.exit_reason is None:
            p.exit_reason,p.exit_at=reason,at
            self.emit("EXIT_INTENT",at,p.intent.ident,reason=reason)

    def target_extension_reason(self,p,row,receipt,original_outcomes,*,fresh=True):
        """Evaluate a sticky original target without revising the original ledger.

        Extension must be armed by protection established before this boundary.
        No newly received premium observation can retroactively justify holding.
        """
        reason=original_exit_reason(original_outcomes,p.intent.key,p.intent.ident[1])
        controls=self.target_extension_controls
        if controls is None:
            return reason
        if reason!="ORIGINAL_TARGET_OBSERVED":
            if p.extension_deadline is not None:
                return reason or "TARGET_EXTENSION_EVIDENCE_LOST"
            return reason
        at=ms(receipt)
        guard=p.premium_guard
        side="BUY" if p.intent.contract["side"]=="CE" else "SELL"
        sign=1 if side=="BUY" else -1
        eligible=(fresh and row.get("data_eligible") is True
                  and row.get("direction")==side and positive(row.get("ltp"))
                  and sign*(row["ltp"]-p.underlying.target)>=0
                  and 0<=at-p.last_quote<=30_000
                  and guard.stage=="TRAILING" and guard.exit_reason is None
                  and guard.stop_net_inr>=controls["min_locked_r"]*guard.risk_inr)
        if p.extension_deadline is not None:
            if at>=p.extension_deadline:
                return "TARGET_EXTENSION_TIME_LIMIT"
            return None if eligible else "TARGET_EXTENSION_EVIDENCE_LOST"
        if not eligible:
            return reason
        record=original_outcomes[(p.intent.key,p.intent.ident[1])]
        try:
            target_at=datetime.fromisoformat(record["outcome_at"])
            if target_at.tzinfo is None or target_at.astimezone(receipt.tzinfo).date()!=receipt.date():
                return reason
            target_ms=ms(target_at)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
            return reason
        deadline=target_ms+controls["max_extension_ms"]
        if not p.entry_at<target_ms<=at<deadline:
            return reason
        p.extension_deadline=deadline
        self.emit("TARGET_EXTENSION_STARTED",at,p.intent.ident,
                  original_target_at=target_ms,deadline_ms=deadline,
                  locked_net_inr=guard.stop_net_inr)
        return None

    def prepare_exits(self, rows, observed, *, original_outcomes=None):
        """Register known exits before requesting option depth.

        Only evidence already received at this boundary may create an intent.
        A later request and exchange quote are still mandatory for liquidation.
        Do not advance premium protection without a new option observation.
        """
        if self.finished or observed.tzinfo is None:
            raise ValueError("invalid exit preparation")
        at=ms(observed)
        if at<=self.last_at or (self.day is not None and observed.date()!=self.day):
            raise ValueError("noncausal exit preparation")
        for p in self.positions.values():
            if p.exit_reason is not None:
                continue
            if observed.time()>=time(15,20):
                self.exit(p,"SESSION_TIME_EXIT",at)
            elif original_outcomes is not None:
                row=rows.get(p.intent.key,{})
                reason=self.target_extension_reason(p,row,observed,original_outcomes)
                if reason:
                    self.exit(p,reason,at)
                else:
                    if row.get("data_eligible") is not True or not positive(row.get("ltp")):
                        self.exit(p,"UNDERLYING_DATA_UNAVAILABLE",at)
            # A known stale premium path can trigger liquidation before the
            # next request, rather than spending another capture cycle.
            if p.exit_reason is None and at-p.last_quote>30_000:
                self.exit(p,"OPTION_DEPTH_STALE",at)

    def step(self, rows, evaluation, contracts, quotes, underlying_at, started, receipt, *, correlation=None, original_outcomes=None):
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
                continue
            sell=mark[0]*(1-self.slip)
            prior_equity+=(sell-pos.premium)*contract["lot_size"]-pos.entry_fee-fees(contract,"SELL",sell)
        if before_net<=-self.limits.capital*self.limits.max_session_loss_fraction or (
                prior_mark_complete and prior_equity<=-self.limits.capital*self.limits.max_session_loss_fraction):
            self.session_halted=True
            for _,pos in open_before:
                self.exit(pos,"SESSION_LOSS_LIMIT",at)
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
                       "entry_intent_at":p.intent.decided,"exit_intent_at":p.exit_at,
                       "exit_quote_at":q[1],"exit_latency_ms":at-p.exit_at,
                       "sell_price_proxy":sell,"gross":gross,"net":net,"exit_reason":p.exit_reason}
                self.trades.append(trade)
                del self.positions[k]
                self.emit("PAPER_CLOSED",at,p.intent.ident,trade=trade)
                continue
            if p.exit_reason is not None:
                continue
            if receipt.time()>=time(15,20):
                self.exit(p,"SESSION_TIME_EXIT",at)
            elif original_outcomes is not None:
                reason=self.target_extension_reason(p,row,receipt,original_outcomes,fresh=fresh)
                if reason:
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
                reason=p.premium_guard.observe(liquidation)
                if reason:
                    self.exit(p,reason,at)
            elif self.target_extension_controls is not None and p.extension_deadline is not None:
                self.exit(p,"TARGET_EXTENSION_DEPTH_UNAVAILABLE",at)
            elif at-p.last_quote>30_000:
                self.exit(p,"OPTION_DEPTH_STALE",at)
        # Exit intent or liquidation takes precedence over adding risk.
        # Keep this frame blocked even if a held position just closed;
        # the same response cannot fund or justify a new entry.
        exit_priority=any(p.exit_reason is not None for _,p in open_before)
        # A retry is valid only while the same listing, direction, contract
        # and qualification remain continuously available after cancellation.
        for ident,(cancelled,key,contract,first_decided,reference_bid,reference_ask) in list(self.depth_retry_after.items()):
            if ident in self.used:
                continue
            side="BUY" if contract["side"]=="CE" else "SELL"
            if (self.session_halted or not prior_mark_complete or exit_priority
                    or (self.entry_controls is not None and
                        at-first_decided>=self.entry_controls["max_intent_age_ms"])
                    or not time(9,15)<=receipt.time()<time(15,0)
                    or not qualifies(key,ident,side)
                    or entry_signal_age_reason(rows.get(key,{}),receipt,self.entry_controls)
                    or not same_contract(contract,contracts.get(key))
                    or (original_outcomes is not None and original_exit_reason(original_outcomes,key,ident[1]) is not None)):
                self.used.add(ident)
                self.emit("ENTRY_RETRY_INVALIDATED",at,ident)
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
            elif exit_priority:
                reason="EXIT_PRIORITY"
            elif not same_contract(c,contracts.get(intent.key)):
                reason="OPTION_SELECTION_CHANGED"
            elif not fresh_quote or request<=intent.decided:
                reason="NO_LATER_EXECUTABLE_DEPTH"
            elif (reason:=entry_signal_age_reason(row,receipt,self.entry_controls)):
                pass
            elif (reason:=entry_geometry_reason(row,side,self.entry_controls)):
                pass
            elif (reason:=entry_confirmation_reason(intent,p,at,self.entry_controls)):
                pass
            elif (reason:=entry_session_loss_reason(self.limits,prior_equity,p)):
                pass
            else:
                commitment=Commitment(k,intent.commitment.sector,c["side"],p["one_lot_cash_inr"])
                reason=admission(self.limits,self.commitments(),commitment,before_net,correlation=correlation)
            if reason:
                self.emit("ENTRY_CANCELLED",at,intent.ident,reason=reason)
                if reason=="NO_LATER_EXECUTABLE_DEPTH" and intent.ident not in self.depth_retry_after:
                    first=intent.decided if intent.first_decided is None else intent.first_decided
                    if self.entry_controls is None or at-first<self.entry_controls["max_intent_age_ms"]:
                        self.depth_retry_after[intent.ident]=(at,intent.key,dict(c),first,
                            intent.reference_bid,intent.reference_ask)
                        self.used.discard(intent.ident)
                continue
            try:
                guard=UnderlyingProtection.start(side,row["ltp"],row["stop"],row["target"])
                premium=p["ask"]*(1+self.slip)
                premium_guard=LongPremiumProtection.start(premium,c["lot_size"],risk_fraction=self.risk_fraction,
                    trailing_controls=self.trailing_controls)
            except (ValueError,TypeError,KeyError):
                self.emit("ENTRY_CANCELLED",at,intent.ident,reason="INVALID_CURRENT_GEOMETRY")
                continue
            self.positions[k]=Position(intent,commitment,premium,fees(c,"BUY",premium),at,
                                      guard,premium_guard,ms(clock(p["quote_time"])))
            self.emit("PAPER_OPEN",at,intent.ident,contract=c,premium_proxy=premium,
                      cash_committed=commitment.cash)
            # Include this fill's immediate liquidation cost before checking the next pending entry.
            prior_equity-=p["round_trip_friction_inr"]
        self.peak_committed=max(self.peak_committed,sum(p.commitment.cash for p in self.positions.values()))
        self.peak_positions=max(self.peak_positions,len(self.positions))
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
        if self.session_halted or exit_priority or not complete or not fresh or not time(9,15)<=receipt.time()<time(15,0):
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
                continue
            p=self.entry_preview(c,quotes.get(c["key"]),receipt)
            if not p:
                continue
            retry=self.depth_retry_after.get(ident)
            if retry is not None and ms(clock(p["quote_time"]))<=retry[0]:
                continue
            row=rows.get(key,{})
            reason=(entry_signal_age_reason(row,receipt,self.entry_controls)
                    or entry_geometry_reason(row,r["direction"],self.entry_controls))
            if reason:
                self.emit("ENTRY_FILTER_REJECTED",at,ident,reason=reason)
                continue
            commitment=Commitment(k,r.get("sector"),side,p["one_lot_cash_inr"])
            reason=admission(self.limits,self.commitments(),commitment,self.net,correlation=correlation)
            if reason:
                self.emit("PORTFOLIO_REJECTED",at,ident,reason=reason)
                continue
            self.used.add(ident)
            first_decided=None
            reference_bid,reference_ask=p.get("bid"),p.get("ask")
            if retry is not None and self.entry_controls is not None:
                # A retry cannot reset the challenger clock or rebase premium
                # momentum to a later, potentially already exhausted price.
                first_decided,reference_bid,reference_ask=retry[3:]
            self.pending[k]=Intent(key,ident,dict(c),commitment,at,
                                  reference_bid,reference_ask,first_decided)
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
                "event_counts":dict(Counter(e["kind"] for e in self.events)),
                "unresolved_positions":len(self.positions),"net_closed_pnl":self.net,
                "complete_net_pnl":self.net if not self.positions else None,
                **({"entry_controls":dict(self.entry_controls)} if self.entry_controls is not None else {}),
                **({"trailing_controls":dict(self.trailing_controls)} if self.trailing_controls is not None else {}),
                **({"target_extension_controls":dict(self.target_extension_controls)} if self.target_extension_controls is not None else {}),
                "trades":self.trades,"events":self.events,"live_execution":False,
                "promotion_eligible":False,"qualification":"Observed depth paper proxies, not actual fills."}
