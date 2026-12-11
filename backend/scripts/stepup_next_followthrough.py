"""Trend extension challenger: retain the original exit unless profit
protection has already been armed by genuine net option-price observations.
No new premium target is invented. Research only.
"""
from dataclasses import dataclass

from app.services.stepup_adaptive import UnderlyingProtection, TRAIL_DISTANCE_R


@dataclass
class FollowThroughProtection(UnderlyingProtection):
    extended: bool = False

    def observe_with_premium(self, price, *, premium_trailing):
        if self.exit_reason:
            return self.exit_reason
        sign = 1 if self.direction == "BUY" else -1
        # Previously committed stop always wins. Extension is not allowed to
        # rescue a losing position or retroactively move a breached stop.
        if sign * (price - self.stop) <= 0:
            self.exit_reason = ("underlying_trailing_stop" if self.stage == "TRAILING"
                                else "underlying_stop")
            return self.exit_reason
        reached = sign * (price - self.target) >= 0
        if reached and not self.extended:
            if not premium_trailing:
                self.exit_reason = "underlying_target"
                return self.exit_reason
            self.extended = True
        if not self.extended:
            return super().observe(price)
        self.peak_r = max(self.peak_r, sign * (price - self.entry) / self.risk)
        proposed = self.entry + sign * (self.peak_r - TRAIL_DISTANCE_R) * self.risk
        self.stop = max(self.stop, self.entry, proposed) if sign == 1 else min(self.stop, self.entry, proposed)
        self.stage = "TRAILING"
        return None
