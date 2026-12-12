"""Shared experimental adaptive exit state, with no broker/order side effects.

Both CE and PE are long-premium purchases. Direction changes only underlying
geometry; option liquidation P&L always increases when the bid increases.
Stops trigger on observations; they do not guarantee a fill or capped loss.
"""
from dataclasses import dataclass, field
from statistics import median
from math import isfinite

POLICY = "stepup-adaptive-v2"
TRAIL_ACTIVATION_R = 1.0
TRAIL_DISTANCE_R = 0.5
PREMIUM_RISK_FRACTION = 0.20


@dataclass
class UnderlyingProtection:
    direction: str
    entry: float
    initial_stop: float
    target: float
    stop: float
    peak_r: float = 0.0
    stage: str = "INITIAL"
    exit_reason: str | None = None

    @classmethod
    def start(cls, direction, entry, stop, target):
        if direction not in ("BUY", "SELL") or not all(isfinite(p) and p > 0 for p in (entry, stop, target)):
            raise ValueError("Invalid geometry")
        sign = 1 if direction == "BUY" else -1
        if sign * (entry - stop) <= 0 or sign * (target - entry) <= 0:
            raise ValueError("Invalid directional geometry")
        return cls(direction, entry, stop, target, stop)

    @property
    def risk(self):
        return abs(self.entry - self.initial_stop)

    def observe(self, price):
        if not isfinite(price) or price <= 0:
            raise ValueError("Invalid observed underlying price")
        if self.exit_reason:
            return self.exit_reason
        sign = 1 if self.direction == "BUY" else -1
        if sign * (price - self.stop) <= 0:
            self.exit_reason = "underlying_trailing_stop" if self.stage == "TRAILING" else "underlying_stop"
        elif sign * (self.target - price) <= 0:
            self.exit_reason = "underlying_target"
        else:
            self.peak_r = max(self.peak_r, sign * (price - self.entry) / self.risk)
            if self.peak_r >= TRAIL_ACTIVATION_R:
                proposed = self.entry + sign * (self.peak_r - TRAIL_DISTANCE_R) * self.risk
                self.stop = max(self.stop, proposed) if sign == 1 else min(self.stop, proposed)
                self.stage = "TRAILING"
        return self.exit_reason


def validate_trailing_controls(controls):
    """Explicit, unvalidated research scenario, not a recommended setting."""
    if controls is None:
        return None
    fields={"activation_r","min_distance_r","max_distance_r","volatility_multiplier","window"}
    if not isinstance(controls,dict) or set(controls)!=fields:
        raise ValueError("explicit trailing control settings required")
    numeric=fields-{"window"}
    if (any(type(controls[k]) not in (int,float) or not isfinite(controls[k])
            or controls[k]<=0 for k in numeric)
            or type(controls["window"]) is not int or not 2<=controls["window"]<=120
            or controls["min_distance_r"]>controls["max_distance_r"]
            or controls["max_distance_r"]>controls["activation_r"]):
        raise ValueError("invalid trailing controls")
    return dict(controls)


@dataclass
class LongPremiumProtection:
    risk_inr: float
    stop_net_inr: float
    peak_net_inr: float = 0.0
    stage: str = "INITIAL"
    exit_reason: str | None = None
    trailing_controls: dict | None = None
    previous_net: float | None = None
    observed_changes: list = field(default_factory=list)

    @classmethod
    def start(cls, premium, quantity, *, risk_fraction=PREMIUM_RISK_FRACTION, trailing_controls=None):
        if not isfinite(premium) or premium <= 0 or type(quantity) is not int or quantity <= 0:
            raise ValueError("Invalid long option entry")
        if type(risk_fraction) not in (int, float) or not isfinite(risk_fraction) or not 0 < risk_fraction < 1:
            raise ValueError("Invalid premium risk fraction")
        risk = premium * quantity * risk_fraction
        if not isfinite(risk) or risk <= 0:
            raise ValueError("Invalid risk budget")
        return cls(risk, -risk, trailing_controls=validate_trailing_controls(trailing_controls))

    def observe(self, net_liquidation_inr):
        if not isfinite(net_liquidation_inr):
            raise ValueError("Invalid liquidation estimate")
        if self.exit_reason:
            return self.exit_reason
        # Stop first at previously committed boundary. No same-observation
        # retroactive exit at a newly tightened stop.
        if net_liquidation_inr <= self.stop_net_inr:
            self.exit_reason = ("option_net_trailing_stop" if self.stage == "TRAILING"
                                else "option_net_initial_stop")
            return self.exit_reason
        self.peak_net_inr = max(self.peak_net_inr, net_liquidation_inr)
        controls=self.trailing_controls
        activation=TRAIL_ACTIVATION_R*self.risk_inr
        distance=TRAIL_DISTANCE_R*self.risk_inr
        if controls is not None:
            # Use observed liquidation changes, not future bars or synthetic IV.
            # Require a full window of distinct observations supplied by caller.
            if self.previous_net is not None:
                self.observed_changes.append(abs(net_liquidation_inr-self.previous_net))
                del self.observed_changes[:-controls["window"]]
            self.previous_net=net_liquidation_inr
            if len(self.observed_changes)<controls["window"]:
                return None
            activation=controls["activation_r"]*self.risk_inr
            if self.stage=="INITIAL":
                if net_liquidation_inr<activation:
                    return None
                # A peak before warmup is not a currently lockable profit.
                self.peak_net_inr=net_liquidation_inr
            distance=min(controls["max_distance_r"]*self.risk_inr,
                         max(controls["min_distance_r"]*self.risk_inr,
                             controls["volatility_multiplier"]*median(self.observed_changes)))
        # The old stop is never loosened, even if observed volatility expands.
        if self.peak_net_inr >= activation:
            proposed=self.peak_net_inr-distance
            if controls is not None:
                proposed=min(proposed,net_liquidation_inr)
            self.stop_net_inr = max(self.stop_net_inr, 0.0,proposed)
            self.stage = "TRAILING"
        return None
