"""Opt-in paper-only trailing hypothesis on genuine net bid observations.

The dispersion measure is a median absolute successive sampled P&L change
in initial-risk units, not an annualized volatility estimate. No synthetic
prices, broker calls, or change to the baseline premium guard.
"""
from collections import deque
from math import isfinite
from statistics import median

from app.services.stepup_adaptive import LongPremiumProtection

FIELDS = {"activation_r", "min_distance_r", "max_distance_r",
          "variation_multiplier", "min_changes", "max_gap_seconds"}


def validate_config(config):
    if not isinstance(config, dict) or set(config) != FIELDS:
        raise ValueError("explicit premium trailing settings required")
    activation, low, high, multiplier = (config[k] for k in (
        "activation_r", "min_distance_r", "max_distance_r", "variation_multiplier"))
    n, gap = config["min_changes"], config["max_gap_seconds"]
    if not (all(type(v) in (int, float) and isfinite(v) for v in
                (activation, low, high, multiplier))
            and 0 < activation <= 20 and 0 < low <= high <= 20
            and 0 < multiplier <= 100
            and type(n) is int and 3 <= n <= 64
            and type(gap) is int and 1 <= gap <= 300):
        raise ValueError("invalid premium trailing settings")
    return dict(config)


class ObservedPremiumTrail:
    def __init__(self, premium, quantity, risk_fraction, config):
        base = LongPremiumProtection.start(premium, quantity, risk_fraction=risk_fraction)
        self.config = validate_config(config)
        self.risk_inr = base.risk_inr
        self.stop_net_inr = base.stop_net_inr
        self.peak_net_inr = 0.
        self.stage = "INITIAL"
        self.exit_reason = None
        self.previous = None
        self.changes = deque(maxlen=self.config["min_changes"])
        self.last_distance_r = None
        self.tightenings = 0

    def break_continuity(self):
        # Missing observations never loosen the existing stop or erase peak.
        self.previous = None
        self.changes.clear()

    def seed(self, net, stamp):
        if not isfinite(net) or type(stamp) is not int:
            raise ValueError("invalid observed liquidation seed")
        self.previous = (stamp, net)

    def observe(self, net, stamp):
        if not isfinite(net) or type(stamp) is not int:
            raise ValueError("invalid observed liquidation")
        if self.exit_reason:
            return self.exit_reason
        if self.previous is not None and stamp <= self.previous[0]:
            raise ValueError("non-increasing premium observation")
        # Existing committed stop is checked before any adjustment.
        if net <= self.stop_net_inr:
            self.exit_reason = ("option_net_trailing_stop" if self.stage == "TRAILING"
                                else "option_net_initial_stop")
            return self.exit_reason
        if self.previous is not None:
            old_stamp, old_net = self.previous
            if stamp-old_stamp > self.config["max_gap_seconds"]*1000:
                self.break_continuity()
            else:
                self.changes.append(abs(net-old_net)/self.risk_inr)
        self.previous = (stamp, net)
        new_peak = net > self.peak_net_inr
        self.peak_net_inr = max(self.peak_net_inr, net)
        # Do not tighten on a retreat from a previously observed peak.
        # The initial stop remains in force until sufficient continuous
        # evidence and a new favorable high meet the activation threshold.
        cfg = self.config
        if (new_peak and self.peak_net_inr >= cfg["activation_r"]*self.risk_inr
                and len(self.changes) >= cfg["min_changes"]):
            distance = min(cfg["max_distance_r"], max(cfg["min_distance_r"],
                           cfg["variation_multiplier"]*median(self.changes)))
            proposed = max(0., self.peak_net_inr-distance*self.risk_inr)
            if proposed > self.stop_net_inr:
                self.stop_net_inr = proposed
                self.stage = "TRAILING"
                self.last_distance_r = distance
                self.tightenings += 1
        return None

    def evidence(self):
        return {"model": "observed_premium_variation_trail_v1",
                "initial_risk_inr": self.risk_inr,
                "last_committed_stop_net_inr": self.stop_net_inr,
                "peak_net_inr": self.peak_net_inr, "stage": self.stage,
                "last_distance_r": self.last_distance_r,
                "tightenings": self.tightenings}
