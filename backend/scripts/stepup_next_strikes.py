"""Independent strike and account-risk research policies.

One lot, one position, same expiry, only observed full-lot depth.
Initial risk is a modeled premium stop threshold, not maximum loss.
No theoretical option price, implied Greek, or missing-depth substitution.
"""
from scripts.evaluate_stepup_standalone import STANDALONE_RISK, NO_ENTRY_AFTER, ms, fees
from scripts.stepup_next_exhaustion import ExhaustionPolicy, LANES as BASE_LANES, rank_economics

LANES=("exhaustion_adjacent_strike_quote_v1","exhaustion_account_risk_quote_v1",
       "exhaustion_adjacent_account_risk_quote_v1")
ACCOUNT_RISK_FRACTION=.02


def risk_admitted(premium,quantity,budget):
    return premium*quantity*STANDALONE_RISK <= max(0,budget)*ACCOUNT_RISK_FRACTION


class StrikePolicy(ExhaustionPolicy):
    def __init__(self,lane,capital,bps,emit,alternatives):
        if lane not in LANES:
            raise ValueError("unregistered strike lane")
        super().__init__(BASE_LANES[1],capital,bps,lambda e:emit({**e,"policy":lane}))
        self.lane=lane
        self.alternatives=alternatives

    def standalone_depth(self,quote,contract,receipt):
        q=super().standalone_depth(quote,contract,receipt)
        if q is None:
            return None
        if self.lane in (LANES[1],LANES[2]) and not risk_admitted(
            q[1]*(1+self.slippage),contract["lot_size"],min(self.capital,self.capital+self.net)):
            self.audit["account_risk_rejected"]+=1
            return None
        return q

    def decide(self,rows,contracts,receipt,*,previous_options=None,options=None):
        if self.position is not None or self.pending is not None or receipt.time()>=NO_ENTRY_AFTER:
            return
        selected={}
        for sym,row in rows.items():
            if not self.eligible(row) or (sym,row["transitions"]) in self.used:
                continue
            side="CE" if row["direction"]=="BUY" else "PE"
            ident=(sym,side)
            primary=contracts.get(ident)
            if primary is None:
                continue
            if self.lane==LANES[1]:
                selected[ident]=primary
                continue
            candidates=[]
            for c in self.alternatives.get(ident,(primary,)):
                q=self.standalone_depth((options or {}).get(c["key"]),c,receipt)
                if q is None:
                    continue
                econ=rank_economics(row,c,q,self.slippage)
                # Compare execution friction relative to the premium stop
                # budget, then current moneyness and a deterministic key.
                candidates.append((econ["friction_fraction_of_risk"],
                                   abs(c["strike"]-row["ltp"]),c["key"],c))
            if candidates:
                chosen=min(candidates,key=lambda x:x[:3])[-1]
                selected[ident]=chosen
                if chosen["key"]!=primary["key"]:
                    self.audit["adjacent_strike_selected"]+=1
        super().decide(rows,selected,receipt,previous_options=previous_options,options=options)
