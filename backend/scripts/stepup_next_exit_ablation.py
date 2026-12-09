"""Predeclared exit ablations. No orders or future observations.

Keep initial loss protection independent of profit trailing. Delay trailing
until 2R of observed favorable excursion, use a 1R giveback floor, and
optionally adapt that distance to recent observed absolute price changes.
These are hypotheses, not calibrated parameters or guaranteed loss caps.
"""
from collections import deque
from dataclasses import dataclass, field
from math import isfinite
from statistics import median

from app.services.stepup_adaptive import UnderlyingProtection, LongPremiumProtection

EXIT_MODES = ("fixed", "initial_only", "delayed_underlying", "delayed_premium",
              "delayed_both", "volatility_both", "volatility_extend")
ARM_R = 2.0
GIVEBACK_R = 1.0
VOL_WINDOW = 12
VOL_MIN_CHANGES = 5
VOL_MULTIPLIER = 3.0


@dataclass
class ObservedDistance:
    previous: float | None = None
    changes: deque = field(default_factory=lambda: deque(maxlen=VOL_WINDOW))

    def observe(self, value):
        if not isfinite(value):
            raise ValueError("nonfinite observation")
        if self.previous is not None:
            self.changes.append(abs(value - self.previous))
        self.previous = value

    def distance(self, risk, adaptive):
        if not adaptive or len(self.changes) < VOL_MIN_CHANGES:
            return GIVEBACK_R * risk
        # Absolute changes at actual observation cadence; not an ATR estimate.
        return max(GIVEBACK_R * risk, VOL_MULTIPLIER * median(self.changes))


@dataclass
class DelayedUnderlying(UnderlyingProtection):
    trailing: bool = False
    volatility: bool = False
    allow_extension: bool = False
    extended: bool = False
    premium_armed: bool = False
    distance_history: ObservedDistance = field(default_factory=ObservedDistance)

    def observe(self, price):
        if not isfinite(price) or price <= 0:
            raise ValueError("invalid underlying observation")
        if self.exit_reason:
            return self.exit_reason
        sign = 1 if self.direction == "BUY" else -1
        if sign * (price - self.stop) <= 0:
            self.exit_reason = "underlying_trailing_stop" if self.stage == "TRAILING" else "underlying_stop"
            return self.exit_reason
        if not self.extended and sign * (price - self.target) >= 0:
            if not (self.allow_extension and self.premium_armed and self.trailing):
                self.exit_reason = "underlying_target"
                return self.exit_reason
            self.extended = True
        self.distance_history.observe(price)
        self.peak_r = max(self.peak_r, sign * (price - self.entry) / self.risk)
        if self.trailing and self.peak_r >= ARM_R:
            distance = self.distance_history.distance(self.risk, self.volatility)
            proposed = self.entry + sign * max(0.0, self.peak_r * self.risk - distance)
            self.stop = max(self.stop, proposed) if sign == 1 else min(self.stop, proposed)
            self.stage = "TRAILING"
        return None


@dataclass
class DelayedPremium(LongPremiumProtection):
    trailing: bool = False
    volatility: bool = False
    distance_history: ObservedDistance = field(default_factory=ObservedDistance)

    def observe(self, net):
        if not isfinite(net):
            raise ValueError("invalid net liquidation")
        if self.exit_reason:
            return self.exit_reason
        # Previously committed stop is checked BEFORE calculating a new one.
        if net <= self.stop_net_inr:
            self.exit_reason = "option_net_trailing_stop" if self.stage == "TRAILING" else "option_net_initial_stop"
            return self.exit_reason
        self.distance_history.observe(net)
        self.peak_net_inr = max(self.peak_net_inr, net)
        if self.trailing and self.peak_net_inr >= ARM_R * self.risk_inr:
            distance = self.distance_history.distance(self.risk_inr, self.volatility)
            self.stop_net_inr = max(self.stop_net_inr, 0.0, self.peak_net_inr - distance)
            self.stage = "TRAILING"
        return None


def protection(mode, direction, entry, stop, target, premium, quantity, *, risk_fraction=.05):
    if mode not in EXIT_MODES:
        raise ValueError("unregistered exit mode")
    u = DelayedUnderlying.start(direction, entry, stop, target)
    u.trailing = mode in ("delayed_underlying", "delayed_both", "volatility_both", "volatility_extend")
    u.volatility = mode.startswith("volatility")
    u.allow_extension = mode == "volatility_extend"
    p = None
    if mode != "fixed":
        p = DelayedPremium.start(premium, quantity, risk_fraction=risk_fraction)
        p.trailing = mode in ("delayed_premium", "delayed_both", "volatility_both", "volatility_extend")
        p.volatility = mode.startswith("volatility")
    return u, p
