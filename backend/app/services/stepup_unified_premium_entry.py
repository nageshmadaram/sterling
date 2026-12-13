"""Opt-in, observed-depth-only premium entry challenger.

Not a price forecast or a validated strategy. Both CE and PE are long premium.
No interpolation, forward fill, order placement or baseline threshold changes.
"""
from collections import deque
from math import isfinite
from app.services.stepup_dynamic_book import clock, ms

FIELDS = {"window_seconds", "min_span_seconds", "max_gap_seconds",
          "min_samples", "min_move_fraction", "max_extension_fraction"}


class PremiumEntryBook:
    def __init__(self, config):
        if not isinstance(config, dict) or set(config) != FIELDS:
            raise ValueError("explicit premium entry filter settings required")
        w, span, gap, n = (config[k] for k in
                           ("window_seconds", "min_span_seconds", "max_gap_seconds", "min_samples"))
        lo, hi = (config[k] for k in ("min_move_fraction", "max_extension_fraction"))
        if not (all(type(v) is int for v in (w, span, gap, n))
                and 1 <= span <= w <= 300 and 1 <= gap <= w and 3 <= n <= 64
                and all(type(v) in (int, float) and isfinite(v) for v in (lo, hi))
                and 0 < lo < hi):
            raise ValueError("invalid premium entry filter settings")
        self.config = dict(config)
        self.histories = {}
        self.decisions = {}

    def observe_frame(self, required, observations, receipt):
        """Process only real, current-frame validated executable-size depth.

        Histories are keyed by exact contract identity and bounded to current
        requests; missing/invalid depth breaks continuity. Equal timestamps
        never create new observations or permit entry.
        """
        self.decisions = {}
        self.histories = {key: hist for key, hist in self.histories.items() if key in required}
        now = ms(receipt)
        cfg = self.config
        for key, contract in required.items():
            identity = (key, contract["instrument_token"])
            p = observations.get(key)
            if not p or p["status"] != "OBSERVED_DEPTH":
                self.histories.pop(key, None)
                continue
            stamp = ms(clock(p["quote_time"]))
            bid, ask = p["bid"], p["ask"]
            old_identity, hist = self.histories.get(key, (identity, deque(maxlen=64)))
            if old_identity != identity:
                hist = deque(maxlen=64)
            if hist:
                previous = hist[-1]
                if stamp == previous[0] and (bid, ask) == previous[1:]:
                    self.decisions[identity] = "PREMIUM_DUPLICATE_QUOTE"
                    continue
                if stamp <= previous[0] or stamp-previous[0] > cfg["max_gap_seconds"]*1000:
                    hist.clear()
            # preview validates source age; do not advance the window with receipt time.
            if stamp > now:
                self.histories.pop(key, None)
                continue
            hist.append((stamp, bid, ask))
            while hist and stamp-hist[0][0] > cfg["window_seconds"]*1000:
                hist.popleft()
            self.histories[key] = (identity, hist)
            if len(hist) < cfg["min_samples"] or stamp-hist[0][0] < cfg["min_span_seconds"]*1000:
                reason = "PREMIUM_HISTORY_INSUFFICIENT"
            elif ask/min(row[2] for row in hist)-1 > cfg["max_extension_fraction"]:
                reason = "PREMIUM_EXTENSION_LIMIT"
            elif (min(bid/hist[0][1]-1, ask/hist[0][2]-1) < cfg["min_move_fraction"]
                  or bid < hist[-2][1] or ask < hist[-2][2]):
                reason = "PREMIUM_MOMENTUM_UNCONFIRMED"
            else:
                reason = None
            self.decisions[identity] = reason

    def rejection(self, contract):
        return self.decisions.get((contract["key"], contract["instrument_token"]),
                                  "PREMIUM_DEPTH_UNAVAILABLE")
