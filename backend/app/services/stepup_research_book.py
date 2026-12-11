"""Independent, read-only StepUp tick challenger. No orders or PHP inputs.

Experimental policy frozen before evaluation. A watch is an underlying-price
observation, NOT an option-contract recommendation or a proven profitable trade.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, time
from math import isfinite
from typing import Any
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.engines.stepup import STEPUP_UNIVERSE_42, StepUpLadderEngine
from app.services.stepup_adaptive import UnderlyingProtection, POLICY as EXIT_POLICY

IST = ZoneInfo("Asia/Kolkata")
POLICY = "stepup-next-v1"
SEED_START = time(9, 15, 20)
SEED_END = time(9, 15, 35)
MAX_RECEIPT_GAP_MS = 75_000
MAX_OBSERVATION_AGE_MS = 10_000
MAX_TRADE_LAG_MS = 5_000
CONFIRM_MS = 5_000
MIN_CONFIRM_SECONDS = 3
MOMENTUM_WINDOW_MS = 30_000
MIN_DISPLACEMENT_R = 0.20
MIN_EFFICIENCY = 0.35
MIN_REWARD_RISK = 1.5


def _price(value: Any) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and isfinite(value) and value > 0)


@dataclass
class SymbolEvidence:
    opening: float
    price: float
    seed_clock: str
    last_epoch: int
    last_receipt: int
    path: deque[tuple[int, float]] = field(default_factory=lambda: deque(maxlen=64))
    event: Any = None
    event_received: int | None = None
    confirm_seconds: set[int] = field(default_factory=set)
    transitions: int = 0
    unavailable: str | None = None
    shadow: UnderlyingProtection | None = None
    shadow_transition: int = 0
    shadow_entry_time: str | None = None
    shadow_exit_time: str | None = None


class StepUpNextBook:
    def __init__(self, session_date: str, *, seed_end=SEED_END, include_initial=False, instrument_types=None):
        if not SEED_START <= seed_end <= time(9, 16):
            raise ValueError("Opening seed window outside experimental bounds")
        self.session_date = session_date
        self.seed_end = seed_end
        self.include_initial = include_initial
        self.instrument_types = dict(instrument_types) if instrument_types is not None else None
        self.universe = tuple(self.instrument_types) if self.instrument_types is not None else STEPUP_UNIVERSE_42
        self.allowed_symbols = frozenset(self.universe)
        if not self.allowed_symbols:
            raise ValueError("empty research universe")
        if self.instrument_types is not None:
            from app.engines.stepup.engine import resolve_instrument_type
            for symbol, kind in self.instrument_types.items():
                resolve_instrument_type(symbol, kind)
        self.engine = StepUpLadderEngine(inclusive_stop=True, php_quirks=True)
        self.symbols: dict[str, SymbolEvidence] = {}
        self.invalid: dict[str, str] = {}
        self.overflow = False

    def observe(self, symbol: str, sample: Any) -> None:
        """Use timestamped ticker observations only, never candle extrema."""
        if self.overflow or symbol not in self.allowed_symbols or symbol in self.invalid:
            return
        if sample.source != "ticker" or sample.from_post_close_feed:
            return
        receipt, epoch, price = sample.received_ms, sample.ts_s, sample.ltp
        if type(receipt) is not int or type(epoch) is not int or not _price(price):
            return
        if not 0 <= receipt - epoch * 1000 <= MAX_TRADE_LAG_MS:
            return
        dt = datetime.fromtimestamp(epoch, IST)
        seen = datetime.fromtimestamp(receipt / 1000, IST)
        if (dt.date().isoformat() != self.session_date or seen.date().isoformat() != self.session_date
                or dt.strftime("%H:%M:%S") != sample.hms
                or not time(9, 15) <= dt.time() < time(15, 30)
                or seen.time() >= time(15, 30)):
            return
        evidence = self.symbols.get(symbol)
        opening = sample.session_open
        if evidence is None:
            if dt.time() < SEED_START:
                return
            if dt.time() > self.seed_end or seen.time() > self.seed_end:
                self.invalid[symbol] = "Opening observation missing; next full session required"
                return
            if not _price(opening):
                return
            self.engine.seed_from_open_bar(
                symbol=symbol, session_date=self.session_date,
                session_open=opening, bar0_close=price, ts=sample.hms,
                explicit_type=self.instrument_types[symbol] if self.instrument_types is not None else None)
            evidence = SymbolEvidence(float(opening), float(price), sample.hms, epoch, receipt)
            evidence.path.append((epoch, float(price)))
            self.symbols[symbol] = evidence
            if self.include_initial:
                state = self.engine.get_state(symbol)
                if state is not None and state.active:
                    # Initial state is an observed candidate, not an assumed
                    # fill at the opening price or a fabricated transition.
                    evidence.event = SimpleNamespace(at_ltp=price, ts=sample.hms)
                    evidence.event_received = receipt
                    evidence.confirm_seconds = {epoch}
                    evidence.transitions = 1
            return
        if epoch < evidence.last_epoch or receipt < evidence.last_receipt:
            return
        if _price(opening) and float(opening) != evidence.opening:
            self.invalid[symbol] = "Opening price changed"
            self._invalidate_shadow(evidence)
            return
        if receipt - evidence.last_receipt > MAX_RECEIPT_GAP_MS:
            self.invalid[symbol] = "Observation gap exceeded 75 seconds; state uncertain"
            self._invalidate_shadow(evidence)
            return
        if evidence.unavailable:
            return
        if evidence.shadow and not evidence.shadow.exit_reason:
            if seen.time() >= time(15, 20):
                evidence.shadow.exit_reason = "session_time_exit"
            else:
                evidence.shadow.observe(price)
            if evidence.shadow.exit_reason:
                evidence.shadow_exit_time = seen.isoformat(timespec="milliseconds")
        state, events, diag = self.engine.on_tick(
            symbol=symbol, session_date=self.session_date, session_open=evidence.opening,
            ltp=price, ts=sample.hms)
        evidence.price = float(price)
        evidence.last_epoch, evidence.last_receipt = epoch, receipt
        if evidence.path and evidence.path[-1][0] == epoch:
            evidence.path[-1] = (epoch, float(price))
        else:
            evidence.path.append((epoch, float(price)))
        while evidence.path and (epoch - evidence.path[0][0]) * 1000 > MOMENTUM_WINDOW_MS:
            evidence.path.popleft()
        if state is None or not state.active:
            evidence.unavailable = (diag.get("unavailable_reason") or "Unsupported ladder state")
            self._invalidate_shadow(evidence)
            return
        if events:
            evidence.event = events[-1]
            evidence.event_received = receipt
            evidence.confirm_seconds = {epoch}
            evidence.transitions += len(events)
        elif evidence.event is not None and len(evidence.confirm_seconds) < MIN_CONFIRM_SECONDS:
            evidence.confirm_seconds.add(epoch)
        # Track observed underlying price, not a fabricated option fill.
        if (seen.time() < time(15, 0) and evidence.transitions > evidence.shadow_transition
                and (evidence.shadow is None or evidence.shadow.exit_reason is not None)
                and evidence.event_received is not None
                and receipt - evidence.event_received >= CONFIRM_MS
                and len(evidence.confirm_seconds) >= MIN_CONFIRM_SECONDS):
            row = self.snapshot(seen, market_open=True, symbols=(symbol,))["rows"][0]
            if row["status"] == "WATCH":
                evidence.shadow = UnderlyingProtection.start(
                    state.direction, float(price), float(state.initial_stop), float(state.target_price))
                evidence.shadow_transition = evidence.transitions
                evidence.shadow_entry_time = seen.isoformat(timespec="milliseconds")
                evidence.shadow_exit_time = None

    @staticmethod
    def _invalidate_shadow(evidence: SymbolEvidence) -> None:
        if evidence.shadow and not evidence.shadow.exit_reason:
            evidence.shadow.exit_reason = "data_integrity_lost"

    def snapshot(self, now: datetime, *, market_open: bool, feed_blocked: bool = False,
                 symbols=None) -> dict[str, Any]:
        symbols = self.universe if symbols is None else symbols
        rows = []
        now_ms = int(now.timestamp() * 1000)
        open_now = market_open and now.date().isoformat() == self.session_date
        for sym in symbols:
            evidence = self.symbols.get(sym)
            state = self.engine.get_state(sym)
            row: dict[str, Any] = {"symbol": sym, "status": "WAIT", "data_eligible": False, "direction": None,
                "watch_side": None, "ltp": None, "entry": None, "target": None,
                "stop": None, "reward_risk": None, "momentum_r": None, "efficiency": None,
                "trigger_price": None, "trigger_time": None, "received_at": None,
                "transitions": 0, "reason": "Awaiting genuine opening ticker observation"}
            if evidence is not None and state is not None:
                row.update(direction=state.direction if state.active else None,
                           ltp=evidence.price, entry=float(state.entry_price) if state.active else None,
                           target=float(state.target_price) if state.active else None,
                           stop=float(state.initial_stop) if state.active else None,
                           transitions=evidence.transitions,
                           received_at=datetime.fromtimestamp(evidence.last_receipt / 1000, IST).isoformat(timespec="milliseconds"))
                if evidence.event is not None:
                    row.update(trigger_price=float(evidence.event.at_ltp), trigger_time=evidence.event.ts)
                if state.active:
                    sign = 1 if state.direction == "BUY" else -1
                    risk = sign * (evidence.price - float(state.initial_stop))
                    reward = sign * (float(state.target_price) - evidence.price)
                    base_risk = abs(float(state.entry_price) - float(state.initial_stop))
                    prices = [p for _, p in evidence.path]
                    displacement = sign * (prices[-1] - prices[0]) if prices else 0
                    variation = sum(abs(b - a) for a, b in zip(prices, prices[1:]))
                    rr = reward / risk if reward > 0 and risk > 0 else None
                    momentum = displacement / base_risk if base_risk > 0 else 0
                    efficiency = max(0.0, displacement / variation) if variation else 0
                    row.update(reward_risk=round(rr, 3) if rr is not None else None,
                               momentum_r=round(momentum, 3), efficiency=round(efficiency, 3))
                    if evidence.event is None:
                        row["reason"] = "Awaiting observed ladder transition"
                    elif (evidence.event_received is None
                          or evidence.last_receipt - evidence.event_received < CONFIRM_MS
                          or len(evidence.confirm_seconds) < MIN_CONFIRM_SECONDS):
                        row["reason"] = "Awaiting persistent transition"
                    elif (len(evidence.path) < MIN_CONFIRM_SECONDS
                          or (evidence.path[-1][0] - evidence.path[0][0]) < 5
                          or momentum < MIN_DISPLACEMENT_R or efficiency < MIN_EFFICIENCY):
                        row["reason"] = "Directional momentum not confirmed"
                    elif rr is None or rr < MIN_REWARD_RISK:
                        row["reason"] = "Insufficient remaining underlying reward/risk"
                    else:
                        row.update(status="WATCH", watch_side="CE" if state.direction == "BUY" else "PE",
                                   reason="Underlying watch only; option quote and net costs unverified")
                if evidence.unavailable or not state.active:
                    row.update(status="WAIT", watch_side=None, reason=evidence.unavailable or "Unsupported ladder state")
            reason = None
            if self.overflow or feed_blocked:
                reason = "Observation integrity unavailable"
            elif sym in self.invalid:
                reason = self.invalid[sym]
            elif not open_now:
                reason = "Regular market closed; historical observation only"
            elif evidence is None and now.time() > self.seed_end:
                reason = "Opening ticker not captured; no reconstructed entry"
            elif evidence is not None and not 0 <= now_ms - evidence.last_receipt <= MAX_OBSERVATION_AGE_MS:
                reason = "Current observation stale"
            if reason:
                row.update(status="WAIT", watch_side=None, reason=reason)
            elif evidence is not None and state is not None and state.active and not evidence.unavailable:
                row["data_eligible"] = True
            if open_now and now.time() >= time(15, 0) and row["status"] == "WATCH":
                row.update(status="WAIT", watch_side=None, reason="New entry window closed; existing shadow exit tracking only")
            row["option_entry_action"] = ("BUY " + row["watch_side"]) if row["watch_side"] else None
            row["adaptive_shadow"] = None
            if evidence is not None and evidence.shadow is not None:
                shadow = evidence.shadow
                unavailable = (feed_blocked or self.overflow or sym in self.invalid or not open_now
                               or not 0 <= now_ms - evidence.last_receipt <= MAX_OBSERVATION_AGE_MS)
                status = ("EXIT_OBSERVED" if shadow.exit_reason and shadow.exit_reason != "data_integrity_lost"
                          else "UNVERIFIED" if unavailable or shadow.exit_reason
                          else "TRACKING")
                row["adaptive_shadow"] = {
                    "kind": "underlying_research_only", "entry_action": "BUY CE" if shadow.direction == "BUY" else "BUY PE",
                    "status": status, "entry": shadow.entry, "initial_stop": shadow.initial_stop,
                    "stop": shadow.stop, "target": shadow.target, "peak_r": round(shadow.peak_r, 3),
                    "stage": shadow.stage, "exit_reason": shadow.exit_reason,
                    "entry_observed_at": evidence.shadow_entry_time,
                    "exit_observed_at": evidence.shadow_exit_time,
                }
            rows.append(row)
        return {"policy": POLICY, "exit_policy": EXIT_POLICY, "research_only": True, "live_execution": False,
                "option_economics_verified": False, "profitability_verified": False,
                "observed_symbols": len(self.symbols),
                "watch_count": sum(r["status"] == "WATCH" for r in rows), "rows": rows}
