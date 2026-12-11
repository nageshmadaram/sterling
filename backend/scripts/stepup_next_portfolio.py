"""Multi-position challenger using one budget, not two independently funded slots.

Two slots reuse conditional exhaustion execution. The shared ledger counts
cash paid, including entry charges, and reserves pending intentions at
observed ask plus modeled slippage. No borrowed cash or unrealized profits.
Risk and direction limits are separate hypotheses, not covariance estimates
or guaranteed loss caps. No broker order route.
"""
from collections import Counter, defaultdict
from datetime import datetime,time
from scripts.evaluate_stepup_standalone import IST, ms, STANDALONE_RISK, fees
from scripts.stepup_next_exhaustion import ExhaustionPolicy, LANES as BASE

LANES=("exhaustion_two_slot_cash_v1","exhaustion_two_slot_risk_v1",
       "exhaustion_two_slot_direction_v1","exhaustion_two_slot_correlation_v1")
PER_TRADE_RISK=.02
AGGREGATE_RISK=.04
SLOTS=2


def reservation(contract, premium):
    qty=contract["lot_size"]
    return premium*qty+fees(contract,"BUY",premium),premium*qty*STANDALONE_RISK


class Slot(ExhaustionPolicy):
    def __init__(self, portfolio, index, capital, bps, emit):
        super().__init__(BASE[1],capital,bps,
                         lambda e:emit({**e,"policy":portfolio.lane,"slot":index}))
        self.portfolio=portfolio
        self.used=portfolio.used
        self.reserved=(0.,0.)

    def available_budget(self):
        return self.portfolio.free_cash(self)

    def standalone_depth(self,quote,contract,receipt):
        q=super().standalone_depth(quote,contract,receipt)
        if q is None:
            return None
        cash,risk=reservation(contract,q[1]*(1+self.slippage))
        reason=self.portfolio.admission(self,contract,cash,risk)
        if reason:
            self.audit[reason]+=1
            return None
        return q


class PortfolioPolicy:
    # NextPaperSession's single-intent shortcut is not used: monitor below
    # checks each slot's pending state on relevant intervening ticks.
    pending=None

    def __init__(self,lane,capital,bps,emit):
        if lane not in LANES:
            raise ValueError("unregistered portfolio lane")
        self.lane=self.name=lane
        self.capital=capital
        self.used=set()
        self.slots=[Slot(self,i,capital,bps,emit) for i in range(SLOTS)]
        self.peak_positions=0
        self.peak_cash=0.
        self.peak_risk=0.
        self._receipt_budget=None
        self._correlation=None
        self._correlation_receipt=None
        if lane==LANES[3]:
            from scripts.stepup_next_correlation import ReturnCorrelation
            self._correlation=ReturnCorrelation()

    def budget(self):
        actual=max(0.,min(self.capital,self.capital+sum(s.net for s in self.slots)))
        return min(actual,self._receipt_budget) if self._receipt_budget is not None else actual

    def commitments(self,exclude=None):
        out=[]
        for s in self.slots:
            if s is exclude:
                continue
            p=s.position
            if p is not None:
                c=p.contract
                out.append((c,p.premium*c["lot_size"]+p.buy_cost,
                            p.premium*c["lot_size"]*STANDALONE_RISK))
            elif s.pending is not None:
                out.append((s.pending[2],*s.reserved))
        return out

    def free_cash(self,slot):
        return max(0.,self.budget()-sum(cash for _,cash,_ in self.commitments(slot)))

    def admission(self,slot,contract,cash,risk):
        other=self.commitments(slot)
        if any(c["symbol"]==contract["symbol"] for c,_,_ in other):
            return "portfolio_duplicate_underlying"
        if cash>self.free_cash(slot):
            return "portfolio_cash_rejected"
        if self.lane!=LANES[0]:
            if risk>PER_TRADE_RISK*self.budget():
                return "portfolio_per_trade_risk_rejected"
            if risk+sum(r for _,_,r in other)>AGGREGATE_RISK*self.budget():
                return "portfolio_aggregate_risk_rejected"
        if self.lane==LANES[2] and any(c["side"]==contract["side"] for c,_,_ in other):
            return "portfolio_direction_concentration_rejected"
        if self._correlation is not None:
            for c,_,_ in other:
                if self._correlation_receipt is None:
                    return "portfolio_correlation_unavailable"
                ok,signed,n=self._correlation.admitted(contract,c,self._correlation_receipt)
                if signed is None:
                    return "portfolio_correlation_unavailable"
                if not ok:
                    return "portfolio_correlation_concentration_rejected"
        return None

    def sample_exposure(self):
        active=[s for s in self.slots if s.position is not None]
        self.peak_positions=max(self.peak_positions,len(active))
        self.peak_cash=max(self.peak_cash,sum(
            s.position.premium*s.position.contract["lot_size"]+s.position.buy_cost for s in active))
        self.peak_risk=max(self.peak_risk,sum(
            s.position.premium*s.position.contract["lot_size"]*STANDALONE_RISK for s in active))

    def monitor(self,sym,sample,book):
        for s in self.slots:
            s.monitor(sym,sample,book)
            if s.pending is not None and s.pending[2]["symbol"]==sym:
                now=datetime.fromtimestamp(sample.received_ms/1000,IST)
                rows={r["symbol"]:r for r in book.snapshot(
                    now,market_open=time(9,15)<=now.time()<time(15,30),symbols=(sym,))["rows"]}
                s.check_intent(rows,sample.received_ms,"intervening_underlying_invalidated")

    def check_intent(self,rows,stamp,reason):
        for s in self.slots:
            s.check_intent(rows,stamp,reason)

    def before_frame(self,rows,started):
        for s in self.slots:
            s.before_frame(rows,started)

    def receive(self,request_rows,receipt_rows,options,started,receipt):
        # First service existing exposures; then requalify pending fills
        # sequentially against the shared cash and remaining reservations.
        # Proceeds observed at receipt are not assumed before receipt.
        if self._correlation is not None:
            self._correlation.observe(receipt_rows,receipt)
            self._correlation_receipt=receipt
        active=[s for s in self.slots if s.position is not None]
        waiting=[s for s in self.slots if s.position is None]
        # Pending fills are never financed by a same-response exit.
        self._receipt_budget=self.budget()
        try:
            for s in waiting+active:
                s.receive(request_rows,receipt_rows,options,started,receipt)
                if s.pending is None:
                    s.reserved=(0.,0.)
                self.sample_exposure()
        finally:
            self._receipt_budget=None

    def decide(self,rows,contracts,receipt,*,previous_options=None,options=None):
        for s in self.slots:
            if s.position is not None or s.pending is not None:
                continue
            s.decide(rows,contracts,receipt,previous_options=previous_options,options=options)
            if s.pending is not None:
                c=s.pending[2]
                q=s.standalone_depth((options or {}).get(c["key"]),c,receipt)
                if q is None:
                    s.cancel(ms(receipt),"portfolio_reservation_unavailable")
                    continue
                s.reserved=reservation(c,q[1]*(1+s.slippage))
                s._event("PORTFOLIO_RESERVATION",ms(receipt),contract=s._contract(c),
                         reserved_cash=s.reserved[0],modeled_risk=s.reserved[1],
                         remaining_cash=self.free_cash(s)-s.reserved[0])

    def finish(self,stamp):
        for s in self.slots:
            s.finish(stamp)
            s.reserved=(0.,0.)

    def result(self):
        trades=sorted((t for s in self.slots for t in s.trades),
                      key=lambda t:(t["exit_receipt_ms"],t["entry_receipt_ms"],t["contract"]))
        unresolved=sum(s.position is not None for s in self.slots)
        net=sum(t["net"] for t in trades)
        wins=sum(max(0,t["net"]) for t in trades)
        losses=sum(max(0,-t["net"]) for t in trades)
        grouped=defaultdict(float)
        for t in trades:
            grouped[t["exit_receipt_ms"]]+=t["net"]
        equity=peak=dd=0.
        for _,delta in sorted(grouped.items()):
            equity+=delta
            peak=max(peak,equity)
            dd=max(dd,peak-equity)
        audit=Counter()
        for s in self.slots:
            audit.update(s.audit)
        return {"closed_trades":len(trades),"unresolved_positions":unresolved,
                "net_closed_pnl":round(net,2),
                "complete_net_pnl":round(net,2) if trades and not unresolved else None,
                "evaluation_status":"UNRESOLVED" if unresolved else "CLOSED_TRADES" if trades else "NO_CLOSED_TRADES",
                "net_expectancy":round(net/len(trades),2) if trades else None,
                "profit_factor":round(wins/losses,4) if losses else None,
                "win_rate":sum(t["net"]>0 for t in trades)/len(trades) if trades else None,
                "closed_trade_drawdown":round(dd,2),"audit":dict(audit),"trades":trades,
                "portfolio":{"starting_capital":self.capital,"maximum_slots":SLOTS,
                             "peak_concurrent_positions":self.peak_positions,
                             "peak_cash_committed_inr":round(self.peak_cash,2),
                             "peak_modeled_initial_risk_inr":round(self.peak_risk,2),
                             "per_trade_risk_fraction":PER_TRADE_RISK if self.lane!=LANES[0] else None,
                             "aggregate_risk_fraction":AGGREGATE_RISK if self.lane!=LANES[0] else None,
                             "one_per_direction":self.lane==LANES[2],
                             "signed_correlation_limit":.70 if self.lane==LANES[3] else None,
                             "minimum_paired_returns":30 if self.lane==LANES[3] else None,
                             "qualification":"Underlying return correlation and direction are concentration proxies, not option covariance or hedge guarantees."}}
