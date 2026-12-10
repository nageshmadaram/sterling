"""Frozen quote-based analogue of Dec9 exhaustion/initial-only discovery.

Three independently budgeted policies: confirmed control, exhaustion gate,
and an otherwise identical friction-aware ranking challenger. No strict
premium momentum gate, PHP dependency, or broker order route. The minute
experiment and quote-based analogue have different clocks and fill rules.
"""
from math import isfinite

from scripts.evaluate_stepup_standalone import NO_ENTRY_AFTER, STANDALONE_RISK, fees, ms
from scripts.stepup_next_paper_session import ConditionalPolicy
from scripts.stepup_next_quality import quality
from scripts.stepup_next_exit_ablation import protection

LANES = ("confirmed_initial_quote_v1", "exhaustion_initial_quote_v1",
         "exhaustion_cost_rank_quote_v1")


def rank_economics(row, contract, q, slip):
    """Known entry friction versus premium-risk budget, not forecast P&L.

    Underlying RR and option friction are separate dimensions. The product
    is a deliberately simple ranking heuristic, not a premium reward/risk
    estimate. All candidates must separately pass the existing depth gate.
    """
    bid, ask, _, _ = q
    qty = contract["lot_size"]
    buy, sell = ask*(1+slip), bid*(1-slip)
    buy_fee = fees(contract, "BUY", buy)
    friction = (buy-sell)*qty + buy_fee + fees(contract, "SELL", sell)
    risk = buy*qty*STANDALONE_RISK
    rr = row["reward_risk"]
    if type(rr) not in (int,float) or not isfinite(rr) or rr <= 0 or risk <= 0:
        raise ValueError("invalid admitted candidate economics")
    fraction = friction/risk
    return {"underlying_rr": rr, "initial_friction_inr": friction,
            "premium_risk_inr": risk, "friction_fraction_of_risk": fraction,
            "required_cash_inr": buy*qty+buy_fee,
            "friction_weighted_score": rr*max(0.0, 1-fraction)}


class ExhaustionPolicy(ConditionalPolicy):
    def __init__(self, lane, capital, slippage_bps, emit):
        if lane not in LANES:
            raise ValueError("unregistered exhaustion lane")
        super().__init__("standalone_confirmed_5", capital, slippage_bps,
                         lambda event: emit({**event, "policy": lane}))
        self.lane = lane

    def eligible(self, row):
        if not super().eligible(row):
            return False
        return self.lane == LANES[0] or quality(row)

    def ranking_score(self, econ):
        return econ["friction_weighted_score"] if self.lane == LANES[2] else econ["underlying_rr"]

    def decide(self, rows, contracts, receipt, *, previous_options=None, options=None):
        if self.position is not None or self.pending is not None or receipt.time() >= NO_ENTRY_AFTER:
            return
        candidates = []
        for row in rows.values():
            if not super().eligible(row):
                continue
            if not self.eligible(row):
                self.audit["exhaustion_rejected"] += 1
                continue
            ident = (row["symbol"], row["transitions"])
            if ident in self.used:
                continue
            side = "CE" if row["direction"] == "BUY" else "PE"
            c = contracts.get((row["symbol"], side))
            if c is None:
                self.audit["contract_missing"] += 1
                continue
            q = self.standalone_depth((options or {}).get(c["key"]), c, receipt)
            if q is None:
                self.audit["depth_cost_or_capital_rejected"] += 1
                continue
            econ = rank_economics(row, c, q, self.slippage)
            score = self.ranking_score(econ)
            candidates.append((score, row, ident, c, econ))
        if not candidates:
            return
        score, row, ident, c, econ = min(candidates, key=lambda v: (-v[0],v[1]["symbol"]))
        self.used.add(ident)
        self.pending = (row, ident, c, ms(receipt))
        self.audit["entry_decisions"] += 1
        self._event("ENTRY_INTENT", ms(receipt), contract=self._contract(c),
                    signal_id=list(ident), underlying=row["ltp"], underlying_stop=row["stop"],
                    underlying_target=row["target"], ranking_score=score,
                    admitted_candidates=len(candidates), **econ)

    def receive(self, request_rows, receipt_rows, options, started, receipt):
        before = self.position
        super().receive(request_rows, receipt_rows, options, started, receipt)
        p = self.position
        if before is None and p is not None:
            p.underlying_protection, p.premium_protection = protection(
                "initial_only", p.direction, p.underlying, p.stop, p.target,
                p.premium, p.contract["lot_size"], risk_fraction=STANDALONE_RISK)
            self._event("EXIT_POLICY_ATTACHED", ms(receipt), contract=self._contract(p.contract),
                        signal_id=list(p.signal_id), exit_policy="initial_only")
