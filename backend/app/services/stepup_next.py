"""Independent, read-only StepUp tick challenger. No orders or PHP inputs.

Experimental policy frozen before evaluation. A watch is an underlying-price
observation, NOT an option-contract recommendation or a proven profitable trade.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, time
from math import isfinite
from typing import Any, Callable
from zoneinfo import ZoneInfo

from app.engines.stepup import STEPUP_UNIVERSE_42, StepUpLadderEngine
from app.engines.stepup.engine import normalize_symbol, resolve_instrument_type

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


class StepUpNextBook:
    def __init__(self, session_date: str, *, instrument_types=None):
        self.session_date = session_date
        # Existing callers keep the frozen original universe. Dynamic callers
        # must supply explicitly classified, canonical broker instruments.
        self.instrument_types = None if instrument_types is None else dict(instrument_types)
        if self.instrument_types is not None:
            if not self.instrument_types:
                raise ValueError("empty dynamic signal universe")
            for symbol, kind in self.instrument_types.items():
                if normalize_symbol(symbol) != symbol or kind not in ("stock", "index"):
                    raise ValueError("explicit canonical instrument classification required")
                resolve_instrument_type(symbol, kind)
        self.universe = STEPUP_UNIVERSE_42 if self.instrument_types is None else tuple(self.instrument_types)
        self.allowed_symbols = frozenset(self.universe)
        self.engine = StepUpLadderEngine(inclusive_stop=True, php_quirks=True)
        self.symbols: dict[str, SymbolEvidence] = {}
        self.invalid: dict[str, str] = {}
        self.overflow = False
        self.last_watches: dict[str, dict[str, Any]] = {}
        # One signal per observed ladder transition, not one per poll or tick.
        self.signal_ledger: dict[str, dict[str, Any]] = {}
        self.pending_signals: dict[str, set[str]] = {}
        self.replay_coverage: dict[str, Any] = {}
        self.minute_proxy: dict[str, list[dict[str, Any]]] = {}
        self.minute_proxy_as_of: dict[str, str] = {}
        self.minute_proxy_received_at: dict[str, str] = {}
        self.minute_proxy_errors: dict[str, str] = {}
        self.signal_sink: Callable[[dict[str, Any]], None] | None = None

    def _settle_signals(self, symbol: str, price: float, receipt: int, *, gap=False) -> None:
        pending = self.pending_signals.get(symbol, set())
        for key in tuple(pending):
            row = self.signal_ledger[key]
            sign = 1 if row["watch_side"] == "CE" else -1
            if gap:
                outcome = "UNRESOLVED_GAP"
            elif sign * (price - row["stop"]) <= 0:
                outcome = "STOP_OBSERVED"
            elif sign * (row["target"] - price) <= 0:
                outcome = "TARGET_OBSERVED"
            else:
                continue
            row.update(outcome=outcome,
                       outcome_price=None if gap else price,
                       outcome_at=datetime.fromtimestamp(receipt / 1000, IST).isoformat(timespec="milliseconds"))
            pending.discard(key)
            if self.signal_sink is not None:
                self.signal_sink(row)

    def _remember_signal(self, symbol: str, row: dict[str, Any], receipt: int) -> None:
        key = f"{self.session_date}:{symbol}:{row['transitions']}"
        if key in self.signal_ledger:
            return
        record = {**row, "signal_id": key, "status": "HISTORICAL", "data_eligible": False,
                  "qualified_at": datetime.fromtimestamp(receipt / 1000, IST).isoformat(timespec="milliseconds"),
                  "outcome": "PENDING", "outcome_price": None, "outcome_at": None,
                  "evidence_kind": "TICKER_QUALIFICATION"}
        self.signal_ledger[key] = record
        self.pending_signals.setdefault(symbol, set()).add(key)
        if self.signal_sink is not None:
            self.signal_sink(record)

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
            if dt.time() > SEED_END or seen.time() > SEED_END:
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
            return
        if epoch < evidence.last_epoch or receipt < evidence.last_receipt:
            return
        if _price(opening) and float(opening) != evidence.opening:
            self._settle_signals(symbol, price, receipt, gap=True)
            self.invalid[symbol] = "Opening price changed"
            return
        if receipt - evidence.last_receipt > MAX_RECEIPT_GAP_MS:
            self._settle_signals(symbol, price, receipt, gap=True)
            self.invalid[symbol] = "Observation gap exceeded 75 seconds; state uncertain"
            return
        if evidence.unavailable:
            return
        self._settle_signals(symbol, price, receipt)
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
            return
        if events:
            evidence.event = events[-1]
            evidence.event_received = receipt
            evidence.confirm_seconds = {epoch}
            evidence.transitions += len(events)
        elif evidence.event is not None and len(evidence.confirm_seconds) < MIN_CONFIRM_SECONDS:
            evidence.confirm_seconds.add(epoch)
        # Preserve the latest qualified observation independently of current
        # eligibility. This is a research observation, never an order or fill.
        if (evidence.event_received is not None
                and receipt - evidence.event_received >= CONFIRM_MS
                and len(evidence.confirm_seconds) >= MIN_CONFIRM_SECONDS):
            row = self.snapshot(seen, market_open=True, only_symbol=symbol)["rows"][0]
            if row["status"] == "WATCH":
                self.last_watches[symbol] = {**row, "qualified_at": seen.isoformat(timespec="milliseconds")}
                self._remember_signal(symbol, row, receipt)

    def restore_history(self, loaded: Any) -> None:
        """Restore historical evidence only, never re-enable live admission after a gap."""
        replay = StepUpNextBook(self.session_date, instrument_types=self.instrument_types)
        recorded_symbols = set()
        recorded_count = 0
        for sym, bucket in loaded.by_symbol.items():
            seen_ids: set[str] = set()
            # Receipt order, not OHLC or an assumed intraminute path.
            ticks = sorted((t for t in bucket.ticks
                            if t.causal and t.source == "ticker"
                            and type(t.received_ms) is int and t.observation_id),
                           key=lambda t: t.received_ms)
            for tick in ticks:
                if tick.observation_id in seen_ids:
                    continue
                seen_ids.add(tick.observation_id)
                recorded_symbols.add(sym)
                recorded_count += 1
                replay.observe(sym, tick)
        self.replay_coverage = {"recorded_ticker_symbols": len(recorded_symbols),
                                "recorded_ticker_ticks": recorded_count,
                                "seeded_symbols": len(replay.symbols),
                                "invalid_symbols": dict(replay.invalid)}
        for key, record in replay.signal_ledger.items():
            if key not in self.signal_ledger:
                self.signal_ledger[key] = {**record, "replayed": True,
                                           "evidence_kind": "RECORDED_TICKER_REPLAY"}
        # A persisted qualification is stronger evidence of historical emission
        # than a replay. Never replace it with a hypothetical replay decision.
        for key, record in loaded.signal_records.items():
            replayed = self.signal_ledger.get(key)
            restored = dict(record)
            if (restored.get("outcome") == "PENDING" and replayed
                    and replayed.get("qualified_at") == restored.get("qualified_at")
                    and all(replayed.get(k) == restored.get(k) for k in ("watch_side", "ltp", "stop", "target"))
                    and replayed.get("outcome") not in (None, "PENDING")):
                restored.update({k: replayed.get(k) for k in ("outcome", "outcome_price", "outcome_at")})
            self.signal_ledger[key] = restored
        for sym, row in replay.last_watches.items():
            previous = self.last_watches.get(sym)
            if previous is None or row["qualified_at"] > previous["qualified_at"]:
                self.last_watches[sym] = {**row, "replayed": True}

    def snapshot(self, now: datetime, *, market_open: bool, feed_blocked: bool = False, only_symbol: str | None = None) -> dict[str, Any]:
        rows = []
        now_ms = int(now.timestamp() * 1000)
        open_now = market_open and now.date().isoformat() == self.session_date
        for sym in ((only_symbol,) if only_symbol is not None else self.universe):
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
            elif evidence is None and now.time() > SEED_END:
                reason = "Opening ticker not captured; no reconstructed entry"
            elif evidence is not None and not 0 <= now_ms - evidence.last_receipt <= MAX_OBSERVATION_AGE_MS:
                reason = "Current observation stale"
            if reason:
                row.update(status="WAIT", watch_side=None, reason=reason)
            elif evidence is not None and state is not None and state.active and not evidence.unavailable:
                row["data_eligible"] = True
            rows.append(row)
        # A completed close fetched near its close is a current research
        # candidate, distinct from a ticker watch or a historical replay.
        minute_candidates = []
        if open_now and now.time()<time(15,0) and only_symbol is None:
            for sym,records in self.minute_proxy.items():
                seen=self.minute_proxy_received_at.get(sym)
                covered=self.minute_proxy_as_of.get(sym)
                if not seen or not covered or sym in self.minute_proxy_errors:
                    continue
                observed=datetime.fromisoformat(seen)
                end=datetime.fromisoformat(covered)
                if not (0 <= (observed-end).total_seconds() < 60 and
                        0 <= (now-observed).total_seconds() < 60 and
                        0 <= (now-end).total_seconds() < 60):
                    continue
                for r in records:
                    if r["outcome"]=="PENDING" and datetime.fromisoformat(r["qualified_at"])==end:
                        minute_candidates.append({**r,"received_at":seen,"evidence_kind":"FRESH_MINUTE_CLOSE",
                                                  "data_eligible":False,"status":"HISTORICAL",
                                                  "reason":"Fresh completed-minute research candidate; not a ticker watch or option order"})
        return {"policy": POLICY, "research_only": True, "live_execution": False,
                "option_economics_verified": False, "profitability_verified": False,
                "observed_symbols": len(self.symbols),
                "watch_count": sum(r["status"] == "WATCH" for r in rows), "rows": rows,
                "signal_ledger": ([] if only_symbol is not None else
                    sorted(({**r, "outcome": ("UNRESOLVED_GAP" if (self.overflow or feed_blocked) else "UNRESOLVED_CLOSE")
                             if r["outcome"] == "PENDING" and not open_now else r["outcome"]}
                            for r in self.signal_ledger.values()),
                           key=lambda r: (r["qualified_at"], r["signal_id"]), reverse=True)),
                "replay_coverage": self.replay_coverage,
                "minute_proxy_symbols": len(self.minute_proxy),
                "minute_proxy_as_of": dict(self.minute_proxy_as_of),
                "minute_proxy_errors": dict(self.minute_proxy_errors),
                "minute_candidates": minute_candidates,
                "live_blockers": dict(self.invalid),
                "opening_window_missed": open_now and now.time()>SEED_END and not self.symbols,
                "live_feed_blocked": bool(feed_blocked or self.overflow),
                "minute_proxy_signals": ([] if only_symbol is not None else
                    sorted((r for records in self.minute_proxy.values() for r in records),
                           key=lambda r: (r["qualified_at"], r["signal_id"]), reverse=True)),
                "historical_watches": ([] if only_symbol is not None else
                    [{**r, "status": "HISTORICAL", "data_eligible": False}
                     for r in self.last_watches.values()])}


def replay_completed_minutes(symbol: str, session_date: str, parsed: list, *, as_of: datetime | None = None, gate_audit: list[dict[str, Any]] | None = None, explicit_type: str | None = None) -> list[dict[str, Any]] | None:
    """Independent minute-close proxy, NOT the live tick policy or option trades.

    Same confirmation approximation as the frozen confirmed_close research:
    one completed minute after transition, three closes, .20R, .35 efficiency,
    1.5 remaining R/R. No assumed intrabar path or future data at decision.
    Independent underlying candidates, not the portfolio-selected trades.
    """
    start = int(datetime.fromisoformat(session_date + "T09:15:00+05:30").timestamp())
    end = start + 375 * 60
    if as_of is not None:
        if as_of.tzinfo is None or as_of.astimezone(IST).date().isoformat()<session_date:
            return None
        end=min(end,int(as_of.timestamp())//60*60)
        parsed=[b for b in parsed if b[0]<end]
    if end<=start or [b[0] for b in parsed] != list(range(start,end,60)):
        return None
    engine = StepUpLadderEngine()
    opening = parsed[0][2]
    records = []
    pending = []
    seq = 0
    last_transition = None
    used = set()
    prices = []
    diagnostic = None
    for i, (epoch, _, o, h, l, px) in enumerate(parsed):
        now = datetime.fromtimestamp(epoch + 60, IST)
        clock = now.strftime("%H:%M:%S")
        prices.append(px)
        for record in list(pending):
            sign = 1 if record["watch_side"] == "CE" else -1
            outcome = ("STOP_CLOSE_PROXY" if sign * (px - record["stop"]) <= 0 else
                       "TARGET_CLOSE_PROXY" if sign * (record["target"] - px) <= 0 else None)
            if outcome:
                record.update(outcome=outcome, outcome_price=px, outcome_at=now.isoformat())
                pending.remove(record)
        if i == 0:
            engine.seed_from_open_bar(symbol=symbol, session_date=session_date,
                                     session_open=opening, bar0_close=px, ts=clock, explicit_type=explicit_type)
            continue
        state, events, _ = engine.on_tick(symbol=symbol, session_date=session_date,
                                         session_open=opening, ltp=px, ts=clock)
        if events:
            seq += len(events)
            last_transition = i
            if gate_audit is not None:
                if diagnostic is not None and diagnostic["disposition"]=="PENDING":
                    diagnostic["disposition"]="SUPERSEDED"
                diagnostic={"transition":seq,"transition_at":now.isoformat(),
                            "direction":state.direction if state and state.direction in ("BUY","SELL") else None,
                            "decision_at":now.isoformat(),"confirmation":"WAIT",
                            "momentum":"UNAVAILABLE","reward_risk":"UNAVAILABLE",
                            "disposition":"PENDING"}
                gate_audit.append(diagnostic)
        if diagnostic is not None and diagnostic["disposition"]=="PENDING":
            diagnostic["decision_at"]=now.isoformat()
            if now.time()>=time(15,0):
                diagnostic["disposition"]="ENTRY_CUTOFF"
            elif not state or not state.active:
                diagnostic["disposition"]="LADDER_UNAVAILABLE"
        if (i < 2 or last_transition is None or i - last_transition < 1 or
                seq in used or not state or not state.active or now.time() >= time(15, 0)):
            continue
        sign = 1 if state.direction == "BUY" else -1
        entry, stop, target = map(float, (state.entry_price, state.initial_stop, state.target_price))
        risk, reward = sign * (px - stop), sign * (target - px)
        geometry_ok = risk > 0 and reward > 0 and reward / risk >= MIN_REWARD_RISK
        path = prices[-3:]
        variation = sum(abs(b - a) for a, b in zip(path, path[1:]))
        displacement = sign * (path[-1] - path[0])
        base_risk = abs(entry - stop)
        momentum_ok = bool(variation and base_risk and displacement / base_risk >= MIN_DISPLACEMENT_R and displacement / variation >= MIN_EFFICIENCY)
        if diagnostic is not None and diagnostic["disposition"]=="PENDING":
            diagnostic.update(confirmation="PASS",momentum="PASS" if momentum_ok else "FAIL",
                              reward_risk="PASS" if geometry_ok else "FAIL")
        if not geometry_ok or not momentum_ok:
            continue
        record = {"signal_id": f"{session_date}:{symbol}:minute:{seq}", "symbol": symbol,
                  "status": "HISTORICAL", "data_eligible": False, "direction": state.direction,
                  "watch_side": "CE" if sign == 1 else "PE", "ltp": px,
                  "entry": entry, "stop": stop, "target": target,
                  "qualified_at": now.isoformat(), "transitions": seq,
                  "reward_risk": round(reward / risk, 3),
                  "momentum_r": round(displacement / base_risk, 3),
                  "efficiency": round(displacement / variation, 3),
                  "trigger_price": None, "trigger_time": None, "received_at": None,
                  "reason": "Completed minute-close proxy; not a live signal or option fill",
                  "replayed": True, "evidence_kind": "MINUTE_CLOSE_PROXY",
                  "outcome": "PENDING", "outcome_price": None, "outcome_at": None}
        records.append(record)
        pending.append(record)
        used.add(seq)
        if diagnostic is not None and diagnostic["disposition"]=="PENDING":
            diagnostic["disposition"]="MINUTE_PROXY_QUALIFIED"
    if end==start+375*60:
        if diagnostic is not None and diagnostic["disposition"]=="PENDING":
            diagnostic["disposition"]="SESSION_END"
        for record in pending:
            record["outcome"] = "SESSION_END_CLOSE_PROXY"
    return records
