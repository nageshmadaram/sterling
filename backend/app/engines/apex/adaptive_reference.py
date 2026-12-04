"""Offline matched-entry adaptive stop research; never an execution policy.

All numerical parameters are uncalibrated scenarios, not recommendations.
Each candidate uses only quotes received by the baseline before its emission.
No lot preference; exchange quantity is used solely for risk/cost conversion.
"""
from collections import Counter, deque
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_FLOOR
from statistics import median

from .feed import pair
from .live_signals import SignalEngine, MAX_AGE_MS, MAX_EXCHANGE_AGE_MS, OBSERVATION_HORIZON_MS
from .scanner import _decimal
from . import ceil_tick


@dataclass(frozen=True)
class Policy:
    risk_budget_rupees: D
    cost_points: D
    minimum_stop_points: D = D("2")
    premium_fraction: D = D("0.02")
    noise_multiplier: D = D("3")
    window_ms: int = 30_000
    minimum_span_ms: int = 10_000
    minimum_samples: int = 8
    horizon_ms: int = OBSERVATION_HORIZON_MS
    profit_mode: str = "wide_trail"
    target_exit_delay_ms: int = 1000
    entry_delay_ms: int = 0
    entry_deadline_ms: int = 5000
    max_entry_chase_points: D = D("0.25")
    minimum_movement_to_risk: D = D("0")

    def __post_init__(self):
        for name in ("risk_budget_rupees", "cost_points", "minimum_stop_points",
                     "premium_fraction", "noise_multiplier"):
            v = _decimal(getattr(self, name))
            if v < 0 or (name != "cost_points" and v <= 0):
                raise ValueError("invalid research policy")
            object.__setattr__(self, name, v)
        for name in ("max_entry_chase_points","minimum_movement_to_risk"):
            v = _decimal(getattr(self,name))
            if v < 0:
                raise ValueError("invalid entry research parameter")
            object.__setattr__(self,name,v)
        if (type(self.entry_delay_ms) is not int or type(self.entry_deadline_ms) is not int
                or not 0 <= self.entry_delay_ms <= self.entry_deadline_ms <= MAX_AGE_MS
                or self.entry_deadline_ms == 0):
            raise ValueError("invalid entry delay or deadline")
        if self.profit_mode not in {"wide_trail", "net_floor", "target_delayed"}:
            raise ValueError("unknown profit research mode")
        if type(self.target_exit_delay_ms) is not int or not 1 <= self.target_exit_delay_ms <= MAX_AGE_MS:
            raise ValueError("invalid target exit delay")
        if self.minimum_stop_points <= D("1") or self.premium_fraction >= 1:
            raise ValueError("wider stop scenario required")
        for v in (self.window_ms, self.minimum_span_ms, self.minimum_samples, self.horizon_ms):
            if type(v) is not int or v <= 0:
                raise ValueError("invalid research window")
        if not (2 <= self.minimum_samples <= 128 and
                self.minimum_span_ms <= self.window_ms <= 120_000 and
                self.horizon_ms <= 60 * 60_000):
            raise ValueError("invalid research bounds")


@dataclass(frozen=True)
class Sample:
    ms: int
    bid: D
    spot: D


def plan(policy, samples, *, entry, bid, tick, lot, side, now_ms):
    """Return a causal risk plan or a typed rejection, never squeeze the stop."""
    if type(lot) is not int or lot <= 0 or side not in {"CE", "PE"}:
        raise ValueError("invalid contract")
    entry, bid, tick = map(_decimal, (entry, bid, tick))
    if not 0 < bid < entry or tick <= 0:
        raise ValueError("invalid executable prices")
    samples = tuple(samples)
    if (len(samples) < policy.minimum_samples or
            samples[-1].ms != now_ms or
            samples[-1].ms - samples[0].ms < policy.minimum_span_ms):
        return None, "INSUFFICIENT_CAUSAL_HISTORY"
    if (samples[0].ms < now_ms - policy.window_ms or
            any(s.bid <= 0 or s.spot <= 0 for s in samples) or
            any(not 0 < b.ms-a.ms <= MAX_AGE_MS for a,b in zip(samples,samples[1:]))):
        return None, "DISCONTINUOUS_HISTORY"
    option_noise = median(abs(b.bid-a.bid) for a,b in zip(samples,samples[1:]))
    stock_noise = median(abs(b.spot-a.spot) for a,b in zip(samples,samples[1:]))
    distance = max(policy.minimum_stop_points, entry*policy.premium_fraction,
                   policy.noise_multiplier*option_noise,
                   entry-min(s.bid for s in samples)+2*tick)
    stop = ((entry-distance)/tick).to_integral_value(rounding=ROUND_FLOOR)*tick
    if not 0 < stop < bid:
        return None, "NO_VALID_WIDE_STOP"
    distance = entry-stop
    planned_risk = (distance+policy.cost_points)*lot
    if planned_risk > policy.risk_budget_rupees:
        return None, "RISK_BUDGET_EXCEEDED"
    # Structural stock invalidation is buffered by observed stock-price noise.
    # When no nonzero movement is measurable, use no fabricated stock tick.
    structure = (min(s.spot for s in samples)-stock_noise if side == "CE"
                 else max(s.spot for s in samples)+stock_noise)
    if structure <= 0:
        return None, "INVALID_STOCK_STRUCTURE"
    return {"initial_stop": stop, "initial_distance": distance,
            "structure_level": structure, "option_noise": option_noise,
            "stock_noise": stock_noise, "planned_risk_rupees": planned_risk,
            "premium_at_risk_rupees": (entry+policy.cost_points)*lot,
            "net_target": ceil_tick(entry+D("1")+policy.cost_points,tick),
            "trail_distance": ceil_tick(max(policy.minimum_stop_points,
                                            policy.noise_multiplier*option_noise,
                                            entry*policy.premium_fraction),tick)}, None


class AdaptiveReplayEngine(SignalEngine):
    """Keep baseline signal identity intact; independently track shadow exits.

    The shadow may continue after the baseline stops. One active shadow per
    contract prevents overlapping positions from inflating opportunity counts.
    """

    def __init__(self, universe, day, *, policy, on_signal, on_progress, min_lot=1):
        self.policy = policy
        self.samples = {}
        self.shadow_active = {}
        self.shadow_results = {}
        self.shadow_diagnostics = Counter()
        self._baseline_signal = on_signal
        super().__init__(universe, day, on_signal=self._register,
                         on_progress=on_progress, min_lot=min_lot)

    def _register(self, row):
        sid = self._baseline_signal(row)
        return self._admit(sid, row)

    def _admit(self, sid, row):
        token, stamp = row["token"], row["timestamp_ms"]
        if token in self.shadow_active:
            self._skip(sid, "OVERLAPPING_SHADOW")
            return sid
        c = self.contracts[token]
        result, reason = plan(self.policy, self.samples.get(token, ()),
                              entry=row["entry"], bid=row["option_bid"],
                              tick=c.tick, lot=c.lot_size, side=c.option_type,
                              now_ms=stamp)
        if result is None:
            self._skip(sid, reason)
            return sid
        if self.policy.minimum_movement_to_risk > 0 and "entry_features" in row:
            historical = median(D(v) for v in row["entry_features"]["bid_changes"])
            ratio = historical / (result["initial_distance"]+self.policy.cost_points)
            if ratio < self.policy.minimum_movement_to_risk:
                self._skip(sid,"MOVEMENT_TO_RISK_BELOW_THRESHOLD")
                return sid
        entry = D(row["entry"])
        self.shadow_active[token] = {
            **result, "signal_id":sid, "entry":entry, "side":c.option_type,
            "token":token, "symbol":c.symbol, "underlying":c.underlying,
            "expiry":c.expiry.isoformat(),
            "lot_size":c.lot_size, "tick":c.tick, "timestamp_ms":stamp,
            "days_to_expiry":(c.expiry-self.session_date).days,
            "last_quote_ms":stamp, "peak_bid":D(row["option_bid"]),
            "stop":result["initial_stop"], "target_observed":False,
            "profit_mode":self.policy.profit_mode, "state":"OBSERVING"}
        # Extra metadata is shadow-only, never part of baseline signal identity.
        if "entry_features" in row:
            self.shadow_active[token]["entry_features"] = row["entry_features"]
        if "entry_decision_ms" in row:
            self.shadow_active[token].update(
                entry_decision_ms=row["entry_decision_ms"],
                decision_ask=row["decision_ask"],
                entry_delay_observed_ms=stamp-row["entry_decision_ms"])
        self.shadow_diagnostics["admitted"] += 1
        return sid

    def _skip(self, sid, reason):
        self.shadow_results[sid] = {"signal_id":sid, "state":"NOT_ADMITTED", "reason":reason}
        self.shadow_diagnostics["not_admitted_"+reason.lower()] += 1

    def _close(self, token, state, *, bid=None, stamp=None, reason=None):
        row = self.shadow_active.pop(token, None)
        if row is None:
            return
        result = {**row, "state":state, "reason":reason,
                  "outcome_at_ms":stamp if stamp is not None else row["last_quote_ms"]}
        if bid is not None:
            gross = bid-row["entry"]
            result.update(exit_reference=bid, gross_points=gross,
                          net_points=gross-self.policy.cost_points,
                          net_rupees=(gross-self.policy.cost_points)*row["lot_size"])
        self.shadow_results[row["signal_id"]] = {
            k:str(v) if isinstance(v,D) else v for k,v in result.items()}
        self.shadow_diagnostics[state.lower()] += 1

    def _spot(self, candidate, frame, now_ms):
        # Read only already received underlying observations. Match the
        # baseline causal clock rules without modifying its diagnostics.
        c = candidate.contract
        x = frame.snapshot
        for stock in reversed(self.spots.get(self.stocks[c.underlying], ())):
            try:
                return pair(candidate,x,stock,stock_tokens=self.stocks,
                            active_epoch=x.epoch,now_ms=x.received_ms,
                            now_unix_ms=now_ms,max_spot_age_ms=MAX_AGE_MS,
                            max_exchange_age_ms=MAX_EXCHANGE_AGE_MS).underlying_price
            except (ValueError, TypeError, ArithmeticError):
                continue
        return None

    def _sample(self, token, stamp, bid, spot):
        h = self.samples.setdefault(token,deque(maxlen=128))
        if h and (stamp < h[-1].ms or stamp-h[-1].ms > MAX_AGE_MS):
            h.clear()
        # Keep the most recent observation per second; never duplicate time.
        if h and stamp//1000 == h[-1].ms//1000:
            h[-1] = Sample(stamp,bid,spot)
        else:
            h.append(Sample(stamp,bid,spot))
        while h and stamp-h[0].ms > self.policy.window_ms:
            h.popleft()

    def _observe_outcome(self, token, candidate, frame, now_ms):
        super()._observe_outcome(token,candidate,frame,now_ms)
        stamp, bid = frame.received_unix_ms, candidate.depth.worst_sell
        row = self.shadow_active.get(token)
        if row is not None:
            if not 0 <= stamp-row["last_quote_ms"] <= MAX_AGE_MS:
                self._close(token,"COVERAGE_INTERRUPTED",reason="QUOTE_GAP_OR_CLOCK_REGRESSION")
            elif (self.policy.profit_mode == "target_delayed"
                  and "target_first_ms" in row
                  and stamp-row["target_first_ms"] >= self.policy.target_exit_delay_ms):
                # First observed full-lot bid after the decision delay, not a fill.
                # A missing quote is censored rather than filled at the target.
                row["last_quote_ms"] = stamp
                row["peak_bid"] = max(row["peak_bid"],bid)
                self._close(token,"TARGET_DELAYED_EXIT_OBSERVED",bid=bid,stamp=stamp)
            elif bid <= row["stop"]:
                # A valid hard-stop bid is independent of a paired stock quote.
                # Use the observed bid, never an assumed fill at the stop level.
                row["last_quote_ms"] = stamp
                self._close(token,"TRAIL_OBSERVED" if row["stop"] > row["initial_stop"]
                            else "STOP_OBSERVED",bid=bid,stamp=stamp)
        spot = self._spot(candidate,frame,now_ms)
        if spot is None:
            self._clear_option_history(token)
            self._close(token,"COVERAGE_INTERRUPTED",reason="NO_CAUSAL_STOCK_QUOTE")
            return
        self._sample(token,stamp,bid,spot)
        row = self.shadow_active.get(token)
        if row is None:
            return
        row["last_quote_ms"] = stamp
        row["peak_bid"] = max(row["peak_bid"],bid)
        if bid >= row["net_target"] and not row["target_observed"]:
            row["target_observed"] = True
            row["target_first_ms"] = stamp
            row["target_first_bid"] = bid
            self.shadow_diagnostics["target_first_observed"] += 1
        if (row["side"] == "CE" and spot < row["structure_level"] or
              row["side"] == "PE" and spot > row["structure_level"]):
            self._close(token,"STRUCTURE_EXIT_OBSERVED",bid=bid,stamp=stamp)
        elif stamp-row["timestamp_ms"] >= self.policy.horizon_ms:
            self._close(token,"HORIZON_EXIT_OBSERVED",bid=bid,stamp=stamp)
        elif row["target_observed"] and self.policy.profit_mode != "target_delayed":
            # Wide pre-entry stop never changes. Only after target observation
            # may the optional floor tighten protection. No assumed fill at it.
            proposed = ((row["peak_bid"]-row["trail_distance"])/row["tick"]
                        ).to_integral_value(rounding=ROUND_FLOOR)*row["tick"]
            if self.policy.profit_mode == "net_floor":
                proposed = max(proposed,row["net_target"])
            row["stop"] = max(row["stop"],proposed)

    def consume(self, frame, *, now_ms, connected, epoch):
        token = frame.snapshot.tick.get("instrument_token")
        valid_before = self.diagnostics["valid_depth"]
        super().consume(frame, now_ms=now_ms, connected=connected, epoch=epoch)
        # Baseline's depth-exception path calls _finish directly, not
        # _invalidate_instrument. Do not bridge that bad book in the challenger.
        if (token in self.contracts and connected and frame.snapshot.epoch == epoch
                and self.diagnostics["valid_depth"] == valid_before):
            self._clear_option_history(token)
            self._close(token,"COVERAGE_INTERRUPTED",reason="INVALID_OR_REJECTED_OPTION_FRAME")

    def _clear_option_history(self, token):
        self.samples.pop(token,None)

    def _invalidate_instrument(self, token, quote_ms, reason):
        super()._invalidate_instrument(token,quote_ms,reason)
        affected = self.options_by_stock.get(token,()) if token in self.stock_ids else (token,)
        for option in affected:
            self._clear_option_history(option)
            self._close(option,"COVERAGE_INTERRUPTED",reason=reason)

    def reset(self, reason="STREAM_RESET_OR_SHUTDOWN"):
        super().reset(reason=reason)
        self.samples.clear()
        for token in list(self.shadow_active):
            self._close(token,"COVERAGE_INTERRUPTED",reason=reason)

    def advance_clock(self, now_ms):
        super().advance_clock(now_ms)
        for token,row in list(self.shadow_active.items()):
            if now_ms-row["last_quote_ms"] > MAX_AGE_MS:
                self._close(token,"COVERAGE_INTERRUPTED",reason="QUOTE_TIMEOUT")

    def research_report(self):
        for token in list(self.shadow_active):
            self._close(token,"COVERAGE_INTERRUPTED",reason="TAPE_ENDED")
        return {"policy":"ADAPTIVE_STRUCTURE_VOLATILITY_V1",
                "parameters":{k:str(v) if isinstance(v,D) else v
                              for k,v in vars(self.policy).items()},
                "diagnostics":dict(self.shadow_diagnostics),
                "outcomes":list(self.shadow_results.values()),
                "execution":"NOT_MODELED",
                "entry_scope":"MATCHED_BASELINE_SIGNALS_ONLY"}
