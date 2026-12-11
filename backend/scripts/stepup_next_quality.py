"""Quality-entry and exit ablation challengers on recorded Kite evidence.

All lanes use identical entry criteria; each changes only the exit policy
relative to the quality_combined control. Independent portfolios, not a
matched-entry experiment. No PHP input, no live order route.
"""
from math import isfinite

from scripts.evaluate_stepup_standalone import premium_confirmation, ms, positive
from scripts.stepup_next_economic import EconomicPolicy, observation
from scripts.stepup_next_exit_ablation import protection

LANES = {
    "quality_combined_v1": None,
    "quality_initial_v1": "initial_only",
    "quality_delayed_v1": "delayed_both",
    "quality_volatility_v1": "volatility_both",
    "quality_extend_v1": "volatility_extend",
}
MAX_RUNG_CONSUMED = .60
MIN_REMAINING_RR = 1.5
MIN_MOMENTUM_R = .20
MIN_EFFICIENCY = .35


def quality(row):
    """Reject exhaustion using the remaining ladder, not a future price."""
    if not row or not row.get("data_eligible") or row.get("status") != "WATCH":
        return False
    if row.get("direction") not in ("BUY", "SELL"):
        return False
    if not all(positive(row.get(k)) for k in ("entry", "ltp", "stop", "target")):
        return False
    if any(type(row.get(k)) not in (int, float) or not isfinite(row[k])
           for k in ("reward_risk", "momentum_r", "efficiency")):
        return False
    sign = 1 if row["direction"] == "BUY" else -1
    span = sign * (row["target"] - row["entry"])
    if span <= 0:
        return False
    progress = sign * (row["ltp"] - row["entry"]) / span
    return (0 <= progress <= MAX_RUNG_CONSUMED and
            row["reward_risk"] >= MIN_REMAINING_RR and
            row["momentum_r"] >= MIN_MOMENTUM_R and row["efficiency"] >= MIN_EFFICIENCY)


def sustained(samples, contract):
    """Three genuinely advancing synchronized observations, no gap fill."""
    if len(samples) != 3 or any(s is None for s in samples):
        return False
    first, second, third = samples
    base = first["row"]
    direction = base.get("direction")
    if direction not in ("BUY", "SELL") or contract["side"] != ("CE" if direction == "BUY" else "PE"):
        return False
    sign = 1 if direction == "BUY" else -1
    for a, b in zip((first, second), (second, third)):
        row = b["row"]
        if (row.get("direction") != direction or row.get("transitions") != base.get("transitions")
                or b["underlying_at"] <= a["underlying_at"]
                or sign*(row["ltp"]-a["row"]["ltp"]) <= 0):
            return False
        if not premium_confirmation((a["quote"], a["receipt"]), b["quote"], contract, b["receipt"]):
            return False
    return True


class QualityPolicy(EconomicPolicy):
    def __init__(self, lane, capital, slippage_bps, emit):
        if lane not in LANES:
            raise ValueError("unregistered quality lane")
        super().__init__("economic_confirmed_v1", capital, slippage_bps,
                         lambda event: emit({**event, "policy": lane}))
        self.lane = lane
        self.mode = LANES[lane]
        self.quality_history = {}
        self.momentum_symbols = set()
        self.in_decision = False

    def eligible(self, row):
        return (super().eligible(row) and quality(row) and
                (not self.in_decision or row["symbol"] in self.momentum_symbols))

    def decide(self, rows, contracts, receipt, *, previous_options=None, options=None):
        updated = {}
        self.momentum_symbols.clear()
        for (_, _), contract in contracts.items():
            key = contract["key"]
            sym = contract["symbol"]
            sample = observation(rows.get(sym), (options or {}).get(key), contract, receipt)
            # Any missing quote breaks the consecutive sequence.
            history = (self.quality_history.get(key, []) + [sample])[-3:]
            updated[key] = history
            if sustained(history, contract):
                self.momentum_symbols.add(sym)
        self.quality_history = updated
        self.in_decision = True
        try:
            for row in rows.values():
                if super().eligible(row) and not quality(row):
                    self.audit["weak_or_exhausted_rejected"] += 1
                elif quality(row) and row["symbol"] not in self.momentum_symbols:
                    self.audit["sustained_premium_rejected"] += 1
            super().decide(rows, contracts, receipt, previous_options=previous_options, options=options)
        finally:
            self.in_decision = False

    def initial_protections(self,p):
        if self.mode is None:
            return super().initial_protections(p)
        return protection(self.mode,p.direction,p.underlying,p.stop,p.target,
                          p.premium,p.contract["lot_size"])

    def receive(self, request_rows, receipt_rows, options, started, receipt):
        old = self.position
        super().receive(request_rows, receipt_rows, options, started, receipt)
        if self.mode is None or old is not None or self.position is None:
            return
        p = self.position
        # Protection was attached before the first liquidation observation.
        self._event("EXIT_POLICY_ATTACHED", ms(receipt), signal_id=list(p.signal_id),
                    contract=self._contract(p.contract), exit_policy=self.mode)

    def monitor(self, sym, sample, book):
        p = self.position
        if p is not None and self.mode is not None and p.contract["symbol"] == sym:
            up = p.underlying_protection
            was_extended = up.extended
            pp = p.premium_protection
            up.premium_armed = bool(pp and pp.stage == "TRAILING" and p.last_depth_ms is not None
                                    and 0 <= sample.received_ms-p.last_depth_ms <= 30_000)
            super().monitor(sym, sample, book)
            if up.extended and not was_extended:
                self._event("TARGET_EXTENSION", sample.received_ms, contract=self._contract(p.contract),
                            signal_id=list(p.signal_id), underlying=sample.ltp, underlying_stop=p.stop,
                            premium_stop_net_inr=pp.stop_net_inr)
            return
        super().monitor(sym, sample, book)
