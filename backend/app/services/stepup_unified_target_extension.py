"""One-time paper-only extension after an original recorded target.

Never modifies the original ladder or its outcome ledger. No new order,
price forecast or inferred observations. Existing premium and portfolio
guards continue to operate independently.
"""
from math import isfinite
from app.services.stepup_dynamic_book import clock, ms

FIELDS = {"min_net_profit_r", "min_rising_changes", "max_gap_seconds",
          "max_extension_seconds", "lock_profit_fraction"}


def validate_config(config):
    if not isinstance(config, dict) or set(config) != FIELDS:
        raise ValueError("explicit target extension settings required")
    gain, lock = config["min_net_profit_r"], config["lock_profit_fraction"]
    count, gap, duration = (config[k] for k in
                            ("min_rising_changes", "max_gap_seconds", "max_extension_seconds"))
    if not (all(type(v) in (int,float) and isfinite(v) for v in (gain,lock))
            and 0 < gain <= 20 and 0 < lock < 1
            and type(count) is int and 2 <= count <= 64
            and type(gap) is int and 1 <= gap <= 300
            and type(duration) is int and 1 <= duration <= 300):
        raise ValueError("invalid target extension settings")
    return dict(config)


class TargetExtension:
    def __init__(self, config):
        self.config = validate_config(config)
        self.previous = None
        self.rising = 0
        self.started_at = None
        self.floor_net = None
        self.underlying_floor = None
        self.target_at = None
        self.decision = None
        self.continuity_broken = False

    def observe(self, net, stamp):
        if not isfinite(net) or type(stamp) is not int:
            raise ValueError("invalid target extension observation")
        old = self.previous
        if old and stamp <= old[0]:
            self.reset()
            return
        if old and stamp-old[0] > self.config["max_gap_seconds"]*1000:
            self.reset()
            old = None
        self.rising = (min(self.config["min_rising_changes"],self.rising+1)
                       if old and stamp-old[0] <= self.config["max_gap_seconds"]*1000
                       and net > old[1] else 0)
        self.previous = (stamp,net)

    def reset(self):
        if self.started_at is not None:
            self.continuity_broken = True
        self.previous = None
        self.rising = 0

    def consider(self, record, row, net, stamp, at, risk, existing_stop, side):
        if self.decision is not None:
            return "ALREADY_DECIDED"
        reason = self._qualify(record,row,net,stamp,at,risk,existing_stop,side)
        self.decision = reason or "EXTENDED"
        if reason is None:
            self.started_at = at
            self.target_at = ms(clock(record["outcome_at"]))
            self.floor_net = max(existing_stop, net*self.config["lock_profit_fraction"])
            self.underlying_floor = record["outcome_price"]
        return reason

    def _qualify(self, record, row, net, stamp, at, risk, existing_stop, side):
        try:
            target_at = ms(clock(record["outcome_at"]))
            floor = record["outcome_price"]
            spot = row["ltp"]
            sign = 1 if side == "CE" else -1
            if (record["outcome"] != "TARGET_OBSERVED" or not row.get("data_eligible")
                    or not all(isfinite(x) and x>0 for x in (floor,spot,risk))
                    or side not in ("CE","PE") or sign*(spot-floor)<0):
                return "TARGET_CONTEXT_UNAVAILABLE"
            if not (target_at <= stamp <= at):
                return "POST_TARGET_DEPTH_UNAVAILABLE"
        except (KeyError,TypeError,ValueError,AttributeError,OverflowError):
            return "TARGET_CONTEXT_UNAVAILABLE"
        if self.previous != (stamp,net) or self.rising < self.config["min_rising_changes"]:
            return "TARGET_PREMIUM_MOMENTUM_UNCONFIRMED"
        if net < self.config["min_net_profit_r"]*risk or net <= existing_stop:
            return "TARGET_PROFIT_INSUFFICIENT"
        return None

    def exit_reason(self, original_reason, row, net, stamp, at, side):
        if original_reason != "ORIGINAL_TARGET_OBSERVED":
            return original_reason or "TARGET_EXTENSION_ORIGINAL_OUTCOME_CHANGED"
        if at-self.started_at >= self.config["max_extension_seconds"]*1000:
            return "TARGET_EXTENSION_TIME_LIMIT"
        if self.continuity_broken or net is None or stamp is None or self.previous != (stamp,net):
            return "TARGET_EXTENSION_DEPTH_UNAVAILABLE"
        spot = row.get("ltp")
        sign = 1 if side == "CE" else -1
        if not row.get("data_eligible") or type(spot) not in (int,float) or not isfinite(spot) or spot<=0:
            return "TARGET_EXTENSION_UNDERLYING_UNAVAILABLE"
        if net <= self.floor_net:
            return "TARGET_EXTENSION_PROFIT_FLOOR"
        if sign*(spot-self.underlying_floor)<0:
            return "TARGET_EXTENSION_UNDERLYING_REVERSAL"
        return None

    def evidence(self):
        return {"decision":self.decision,"started_at":self.started_at,
                "original_target_observed_at":self.target_at,
                "profit_floor_net_inr":self.floor_net,
                "underlying_reversal_level":self.underlying_floor}
