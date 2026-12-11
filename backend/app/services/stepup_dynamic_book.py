"""Dynamic-universe snapshot research signal book, no broker or order access.

This is the same causal rolling-breakout hypothesis as the historical snapshot
research, with membership supplied by the broker-derived selected universe.
Equity-session rules only; other markets require their own session policy.
Not a validated profitable strategy.
"""
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import date, datetime, time
from statistics import median
from zoneinfo import ZoneInfo
from app.services.strategy_universe import positive

IST = ZoneInfo("Asia/Kolkata")
WINDOW_MS = 300_000
MIN_SPAN_MS = 180_000
MIN_SAMPLES = 12
MAX_AGE_MS = 30_000
BREAKOUT_FRACTION = 0.0005
MIN_RANGE_FRACTION = 0.001
SIGNAL_LIFETIME_MS = 90_000
NO_ENTRY_AFTER = time(15,0)

def clock(value):
    dt = datetime.fromisoformat(str(value).replace("Z","+00:00"))
    return dt.astimezone(IST) if dt.tzinfo else dt.replace(tzinfo=IST)

def ms(value):
    return int(value.timestamp()*1000)

@dataclass
class Signal:
    ident: int
    sign: int
    trigger: float
    stop: float
    target: float
    stamp: int
    confirmed: bool = False


@dataclass
class State:
    history: deque = field(default_factory=deque)
    quote_ms: int = -1
    trade_ms: int = -1
    receipt_ms: int = -1
    generation: int = 0
    price: float | None = None
    signal: Signal | None = None
    sequence: int = 0
    valid: bool = False
    breadth_sign: int = 0
    breadth_stop: float | None = None
    breadth_anchor: float | None = None


class DynamicSnapshotBook:
    def __init__(self, day, symbols):
        self.day = date.fromisoformat(day)
        self.states = {s: State() for s in symbols}
        self.audit = Counter()
        self.last_receipt = -1
        self.observed = set()

    def reset(self, state, reason):
        state.history.clear()
        state.signal = None
        state.valid = False
        state.breadth_sign = 0
        state.breadth_stop = None
        state.breadth_anchor = None
        state.generation += 1
        self.audit[reason] += 1

    def missing_frame(self):
        for state in self.states.values():
            if state.valid or state.history:
                self.reset(state, "missing_frame_reset")

    def observe(self, quotes, receipt):
        at = ms(receipt)
        if receipt.date() != self.day or at <= self.last_receipt:
            raise ValueError("noncausal snapshot receipt")
        self.last_receipt = at
        if not time(9, 15) <= receipt.time() < time(15, 30):
            return
        if not isinstance(quotes, dict):
            raise ValueError("invalid underlying snapshot mapping")
        for sym, s in self.states.items():
            raw = quotes.get(sym)
            try:
                if not isinstance(raw, dict) or not positive(raw.get("last_price")):
                    raise ValueError("invalid price")
                px = float(raw["last_price"])
                stamp = ms(clock(raw.get("exchange_timestamp") or raw.get("timestamp")))
                traded = raw.get("last_trade_time")
                trade_ms = ms(clock(traded)) if traded is not None else stamp
                if not 0 <= at-stamp <= MAX_AGE_MS or not 0 <= at-trade_ms <= MAX_AGE_MS:
                    raise ValueError("stale or future quote")
                if trade_ms > stamp:
                    raise ValueError("trade after exchange snapshot")
            except (ValueError, TypeError, AttributeError, OverflowError, OSError):
                self.reset(s, "missing_stale_or_invalid_snapshot")
                continue
            if stamp < s.quote_ms or (stamp == s.quote_ms and s.price != px):
                self.reset(s, "nonmonotonic_or_conflicting_snapshot")
                continue
            if stamp == s.quote_ms:
                self.audit["duplicate_snapshot"] += 1
                continue
            if s.receipt_ms >= 0 and (at-s.receipt_ms > MAX_AGE_MS or stamp-s.quote_ms > MAX_AGE_MS):
                self.reset(s, "gap_reset")
            s.quote_ms, s.trade_ms, s.receipt_ms, s.price, s.valid = stamp, trade_ms, at, px, True
            if traded is None:
                self.audit["exchange_timestamp_only"] += 1
            self.observed.add(sym)
            self.audit["accepted_snapshot"] += 1
            while s.history and at-s.history[0][0] > WINDOW_MS:
                s.history.popleft()
            if s.breadth_anchor is None:
                s.breadth_anchor = px
            if s.breadth_sign and s.breadth_sign*(px-s.breadth_stop) <= 0:
                s.breadth_sign, s.breadth_stop = 0, None
                self.audit["breadth_stop_invalidated"] += 1
            old = s.signal
            if old:
                if (at-old.stamp > SIGNAL_LIFETIME_MS or old.sign*(px-old.stop) <= 0
                        or old.sign*(old.target-px) <= 0
                        or (not old.confirmed and old.sign*(px-old.trigger) < 0)):
                    s.signal = None
                    self.audit["signal_expired_or_invalidated"] += 1
                elif not old.confirmed and old.sign*(px-old.trigger) > 0:
                    old.confirmed = True
                    s.breadth_sign, s.breadth_stop = old.sign, old.stop
                    self.audit["confirmed_breakout"] += 1
            # The current quote is excluded from its own breakout range.
            if s.signal is None and len(s.history) >= MIN_SAMPLES and at-s.history[0][0] >= MIN_SPAN_MS:
                lo = min(p for _, p in s.history)
                hi = max(p for _, p in s.history)
                width = hi-lo
                sign = (1 if px > hi*(1+BREAKOUT_FRACTION) else
                        -1 if px < lo*(1-BREAKOUT_FRACTION) else 0)
                if sign and width >= px*MIN_RANGE_FRACTION and receipt.time() < NO_ENTRY_AFTER:
                    risk = max(width/2, px*MIN_RANGE_FRACTION)
                    stop, target = px-sign*risk, px+sign*2*risk
                    if positive(stop) and positive(target):
                        s.sequence += 1
                        s.signal = Signal(s.sequence, sign, px, stop, target, at)
                        self.audit["breakout_observed"] += 1
            s.history.append((at, px))

    def rows(self, receipt):
        at = ms(receipt)
        market = receipt.date() == self.day and time(9, 15) <= receipt.time() < time(15, 30)
        rows = {}
        for sym, s in self.states.items():
            fresh = (market and s.valid and 0 <= at-s.receipt_ms <= MAX_AGE_MS
                     and 0 <= at-s.quote_ms <= MAX_AGE_MS
                     and 0 <= at-s.trade_ms <= MAX_AGE_MS)
            row = {"symbol": sym, "data_eligible": fresh, "status": "WAIT",
                   "direction": None, "ltp": s.price, "stop": None, "target": None,
                   "trigger_time": None, "transitions": s.sequence, "reward_risk": None}
            row["breadth_direction"] = ("BUY" if s.breadth_sign > 0 else "SELL" if s.breadth_sign < 0 else None) if fresh else None
            row["breadth_change"] = (s.price/s.breadth_anchor-1) if fresh and s.breadth_anchor else None
            # Directional participation is independent of breakout watches.
            # Compare robust early/late price medians over a common rolling
            # receipt window; require enough actual observations after gaps.
            samples = [(t,p) for t,p in s.history if 0 <= at-t <= WINDOW_MS]
            ready = fresh and len(samples)>=MIN_SAMPLES and samples[-1][0]-samples[0][0]>=240_000
            row.update(trend_ready=ready,trend_direction=None,trend_return=None,trend_strength=None,trend_acceleration=None)
            if ready:
                start=median(p for _,p in samples[:3])
                end=median(p for _,p in samples[-3:])
                change=end/start-1
                step=median(abs(b[1]/a[1]-1) for a,b in zip(samples,samples[1:]))
                threshold=max(BREAKOUT_FRACTION,2*step)
                direction="BUY" if change>threshold else "SELL" if change < -threshold else None
                mid=median(p for _,p in samples[len(samples)//2-1:len(samples)//2+2])
                acceleration=end/mid-1-(mid/start-1)
                row.update(trend_return=change,trend_direction=direction,
                           trend_strength=abs(change)/threshold,trend_acceleration=acceleration)
            sig = s.signal
            if fresh and sig and 0 <= at-sig.stamp <= SIGNAL_LIFETIME_MS:
                risk = sig.sign*(s.price-sig.stop)
                reward = sig.sign*(sig.target-s.price)
                rr = reward/risk if risk > 0 and reward > 0 else None
                row.update(direction="BUY" if sig.sign > 0 else "SELL", stop=sig.stop,
                           target=sig.target, trigger_time=sig.stamp, reward_risk=rr)
                if sig.confirmed and rr is not None and rr >= 1.5 and receipt.time() < NO_ENTRY_AFTER:
                    row["status"] = "WATCH"
            rows[sym] = row
        return rows

