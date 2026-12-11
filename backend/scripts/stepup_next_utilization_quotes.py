"""Recorded-quote capital utilization challengers.

Separate from the frozen exhaustion comparator. No broker requests, market
orders, immediate rotation fills or hindsight selection.
"""
from scripts.evaluate_stepup_standalone import depth, fees, ms, NO_ENTRY_AFTER
from scripts.stepup_next_exhaustion import ExhaustionPolicy, LANES as BASE_LANES, rank_economics
from scripts.stepup_next_utilization import cash_rank, stagnation_reason

LANES = ("exhaustion_cash_rank_quote_v1", "exhaustion_stagnation_quote_v1",
         "exhaustion_rotation_quote_v1")


class UtilizationPolicy(ExhaustionPolicy):
    def __init__(self, lane, capital, slippage_bps, emit):
        if lane not in LANES:
            raise ValueError("unregistered utilization lane")
        super().__init__(BASE_LANES[1],capital,slippage_bps,
                         lambda e: emit({**e,"policy":lane}))
        self.lane=lane

    def ranking_score(self,econ):
        if self.lane==LANES[0]:
            return cash_rank(econ["underlying_rr"],econ["required_cash_inr"],
                             min(self.capital,self.capital+self.net))
        return econ["underlying_rr"]

    def mark(self, rows, options, receipt):
        p=self.position
        if p is None or p.exit_reason or p.entry_receipt>=ms(receipt):
            return None
        # Only a fresh, accepted protection observation may drive stagnation.
        if p.last_depth_ms!=ms(receipt) or not rows.get(p.contract["symbol"],{}).get("data_eligible"):
            return None
        q=depth(options.get(p.contract["key"]),p.contract,receipt)
        if q is None or q[2]<p.contract["lot_size"]:
            return None
        sell=q[0]*(1-self.slippage)
        return (sell-p.premium)*p.contract["lot_size"]-p.buy_cost-fees(p.contract,"SELL",sell)

    def evaluate_stagnation(self, net, receipt, *, alternative_rr=None):
        if net is None:
            return
        p=self.position
        u, premium=p.underlying_protection,p.premium_protection
        reason=stagnation_reason((ms(receipt)-p.entry_receipt)/1000,
                                 u.peak_r,premium.peak_net_inr/premium.risk_inr,net,
                                 rotation=self.lane==LANES[2],alternative_rr=alternative_rr)
        if reason:
            self.audit[reason]+=1
            self._event("STAGNATION_DECISION",ms(receipt),reason=reason,
                        signal_id=list(p.signal_id),contract=self._contract(p.contract),
                        open_net_proxy=net,peak_underlying_r=u.peak_r,
                        peak_net_r=premium.peak_net_inr/premium.risk_inr,
                        alternative_rr=alternative_rr)
            self.request_exit(reason,ms(receipt))

    def receive(self,request_rows,receipt_rows,options,started,receipt):
        super().receive(request_rows,receipt_rows,options,started,receipt)
        if self.lane==LANES[1]:
            self.evaluate_stagnation(self.mark(receipt_rows,options,receipt),receipt)

    def decide(self,rows,contracts,receipt,*,previous_options=None,options=None):
        if self.lane==LANES[2] and self.position is not None and receipt.time()<NO_ENTRY_AFTER:
            net=self.mark(rows,options or {},receipt)
            if net is not None and net<=0:
                p=self.position
                budget=min(self.capital,self.capital+self.net+net)
                alternatives=[]
                for row in rows.values():
                    if row["symbol"]==p.contract["symbol"] or not self.eligible(row):
                        continue
                    ident=(row["symbol"],row["transitions"])
                    if ident in self.used:
                        continue
                    side="CE" if row["direction"]=="BUY" else "PE"
                    c=contracts.get((row["symbol"],side))
                    if c is None:
                        continue
                    q=self.standalone_depth((options or {}).get(c["key"]),c,receipt)
                    if q is not None:
                        econ=rank_economics(row,c,q,self.slippage)
                        if econ["required_cash_inr"]<=budget:
                            alternatives.append(econ["underlying_rr"])
                self.evaluate_stagnation(net,receipt,alternative_rr=max(alternatives,default=None))
        super().decide(rows,contracts,receipt,previous_options=previous_options,options=options)
