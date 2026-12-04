"""Quote-only Apex baseline. No orders, simulated fills or capital reservations."""
from collections import Counter, deque
from decimal import Decimal, ROUND_FLOOR

from . import PricePlan, ceil_tick
from .episodes import Episodes
from .feed import pair
from .momentum import features
from .scanner import assess, _decimal
from . import trailing_reference

# Explicit uncalibrated strategy baseline; not a profitability claim.
MIN_LOT = 1  # No preference filter; exchange lots must still be positive.
MAX_AGE_MS = 5000
MAX_EXCHANGE_AGE_MS = 5000
MAX_GAP_MS = 5000
MAX_FRICTION = Decimal("0.50")
MIN_VELOCITY = Decimal("0.50")
MIN_SPOT_RETURN = Decimal("0.0001")
MAX_CHASE = Decimal("2")
STOP_POINTS = Decimal("1")
SIGNAL_TTL_MS = 15000
# Prospective sensitivity scenario only; not an empirical latency estimate.
ENTRY_REFERENCE_DELAY_MS = 1000
ENTRY_REFERENCE_DEADLINE_MS = 5000
SPOT_HISTORY_LIMIT = 128
# Separate entry freshness from the provisional quote-observation horizon.
OBSERVATION_HORIZON_MS = 15 * 60 * 1000
# Persist observation clocks even if no target or stop changes, at a bounded rate.
PROGRESS_CHECKPOINT_MS = 2000

# Fixed categories only; never persist arbitrary exception text.
_REJECTION_REASONS = {
    'depth friction limit': 'friction_rejected',
    'worst depth friction limit': 'worst_depth_friction_rejected',
    'insufficient displayed depth': 'insufficient_depth',
    'missing depth': 'missing_depth',
    'missing exchange timestamp': 'missing_exchange_timestamp',
    'future or stale exchange timestamp': 'option_exchange_time_rejected',
    'not a matching full tradable tick': 'option_full_quote_required',
    'locked or crossed book': 'locked_or_crossed_book',
    'invalid or off-tick price': 'invalid_depth_price',
    'lot size below minimum': 'lot_preference_rejected',
}



def _optional_price(value):
    try:
        price = _decimal(value)
        return str(price) if price > 0 else None
    except (ValueError, TypeError, ArithmeticError):
        return None


class SignalEngine:
    def __init__(self, universe, session_date, on_signal=None, *, min_lot=MIN_LOT, on_progress=None):
        if type(min_lot) is not int or min_lot <= 0:
            raise ValueError("invalid minimum lot preference")
        self.min_lot = min_lot
        self.diagnostics = Counter()
        self.contracts = {c.token:c for c in universe.contracts}
        self.stocks = dict(universe.stock_tokens)
        self.stock_ids = set(self.stocks.values())
        self.options_by_stock = {}
        for c in universe.contracts:
            stock_token = self.stocks[c.underlying]
            self.options_by_stock.setdefault(stock_token, set()).add(c.token)
        self.session_date = session_date
        self.on_signal = on_signal
        self.on_progress = on_progress
        self.tracking = {}
        self.last_persisted_quote = {}
        self.last_clock_ms = None
        self.spots = {}
        # Display-only latest valid observations, bounded by the subscribed
        # universe. They survive signal expiry, not feed invalidation.
        self.display_options = {}
        self.display_stocks = {}
        self.hist = {}
        self.episodes = Episodes()
        self.active = {}
        self.recent = deque(maxlen=100)
        self.epoch = None
        self.sequence = None
        self.frames = 0
        self.signals = 0
        self.rejected = 0

    def _publish_progress(self, row):
        if self.on_progress is not None and row.get("signal_id"):
            progress = {
                key: row[key] for key in ("target_reached", "outcome_state",
                    "last_quote_ms", "option_bid", "last_observed_option_ltp",
                    "outcome_at_ms", "exit_reference", "target_first_observed_ms",
                    "min_observed_bid", "max_observed_bid", "coverage_end_reason",
                    "trailing_reference", "entry_latency_reference") if key in row
            }
            try:
                self.on_progress(row["signal_id"], progress)
                self.last_persisted_quote[row["token"]] = row["last_quote_ms"]
            except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
                # A persistence invariant failure is not a market-data rejection.
                raise OSError("Apex outcome persistence failed") from exc

    def _finish(self, token, state, now_ms, *, exit_reference=None, reason=None):
        row = self.tracking.get(token)
        if row is None:
            return
        if row["outcome_state"] != "OBSERVING":
            # Retry the already observed terminal outcome, never replace it with a censor.
            self.active.pop(token, None)
            self._publish_progress(row)
            self.tracking.pop(token, None)
            self.last_persisted_quote.pop(token, None)
            return
        # Invalid or regressed packet clocks cannot backdate terminal evidence.
        now_ms = max(now_ms, row["last_quote_ms"])
        row = {**row, "outcome_state": state, "outcome_at_ms": now_ms}
        if exit_reference is not None:
            row["exit_reference"] = str(exit_reference)
        if reason is not None:
            row["coverage_end_reason"] = reason
        if "trailing_reference" in row:
            row["trailing_reference"] = trailing_reference.censor(
                row["trailing_reference"], state, now_ms, reason)
        latency = row.get("entry_latency_reference")
        if latency and latency["state"] == "WAITING":
            row["entry_latency_reference"] = {**latency,
                "state": "NO_VALID_DELAYED_QUOTE", "ended_at_ms": now_ms,
                "reason": reason or state}
        self.active.pop(token, None)
        # Retain the observation until its terminal state is durably recorded.
        self.tracking[token] = row
        self._publish_progress(row)
        self.tracking.pop(token, None)
        self.last_persisted_quote.pop(token, None)
        self.diagnostics["outcome_" + state.lower()] += 1
        if reason is not None:
            self.diagnostics["coverage_end_" + reason.lower()] += 1

    def advance_clock(self, now_ms):
        if self.last_clock_ms is not None:
            elapsed = now_ms - self.last_clock_ms
            if elapsed < 0:
                # A backwards wall-clock jump invalidates the freshness boundary.
                self.diagnostics["wall_clock_regression"] += 1
                self.reset(reason="WALL_CLOCK_REGRESSION")
            elif elapsed < 1000:
                return
        self.last_clock_ms = now_ms
        for token, row in list(self.tracking.items()):
            if now_ms - row["last_quote_ms"] > MAX_AGE_MS:
                self._finish(token, "COVERAGE_INTERRUPTED", now_ms, reason="QUOTE_TIMEOUT")
            elif now_ms - row["timestamp_ms"] >= OBSERVATION_HORIZON_MS:
                self._finish(token, "WINDOW_ENDED", now_ms)

    def _observe_outcome(self, token, candidate, frame, now_ms):
        row = self.tracking.get(token)
        if row is None:
            return
        if row["outcome_state"] != "OBSERVING":
            self._finish(token, row["outcome_state"], now_ms)
            return
        quote_ms = frame.received_unix_ms
        if quote_ms < row["last_quote_ms"] or quote_ms - row["last_quote_ms"] > MAX_AGE_MS:
            self._finish(token, "COVERAGE_INTERRUPTED", now_ms, reason="QUOTE_GAP_OR_CLOCK_REGRESSION")
            return
        if quote_ms - row["timestamp_ms"] >= OBSERVATION_HORIZON_MS:
            self._finish(token, "WINDOW_ENDED", now_ms)
            return
        bid = candidate.depth.worst_sell
        previous_latency = row["entry_latency_reference"]
        latency = previous_latency
        if previous_latency["state"] == "WAITING":
            elapsed = quote_ms - row["timestamp_ms"]
            if elapsed > ENTRY_REFERENCE_DEADLINE_MS:
                latency = {**previous_latency, "state": "NO_VALID_DELAYED_QUOTE",
                           "ended_at_ms": quote_ms, "reason": "DEADLINE"}
            elif elapsed >= ENTRY_REFERENCE_DELAY_MS:
                ask = candidate.depth.worst_buy
                # Only a price/depth observation. Momentum, order submission
                # and exchange acceptance are not modeled by this reference.
                supported = ask <= Decimal(row["entry"]) and bid > Decimal(row["stop"])
                latency = {**previous_latency,
                           "state": "PRICE_SUPPORTED" if supported else "PRICE_NOT_SUPPORTED",
                           "observed_at_ms": quote_ms, "elapsed_ms": elapsed,
                           "ask": str(ask), "bid": str(bid),
                           "ask_change_points": str(ask - Decimal(row["entry"]))}
        reached = sum(bid >= Decimal(target) for target in row["targets"])
        previous = row["target_reached"]
        previous_trail = row["trailing_reference"]
        trail = trailing_reference.observe(previous_trail, bid, candidate.contract.tick,
                                           row["targets"], quote_ms)
        first_seen = dict(row["target_first_observed_ms"])
        for level in range(previous + 1, reached + 1):
            first_seen[str(level)] = quote_ms
        row = {**row, "last_quote_ms": quote_ms, "option_bid": str(bid),
               "target_first_observed_ms": first_seen,
               "trailing_reference": trail,
               "entry_latency_reference": latency,
               "min_observed_bid": str(min(bid, Decimal(row["min_observed_bid"]))),
               "max_observed_bid": str(max(bid, Decimal(row["max_observed_bid"]))),
               "last_observed_option_ltp": _optional_price(frame.snapshot.tick.get("last_price")),
               "target_reached": max(previous, reached)}
        self.tracking[token] = row
        if bid <= Decimal(row["stop"]):
            self._finish(token, "STOP_OBSERVED", quote_ms, exit_reference=bid)
        elif reached == len(row["targets"]):
            self._finish(token, "FINAL_TARGET_OBSERVED", quote_ms, exit_reference=bid)
        elif (reached > previous or trail != previous_trail or latency != previous_latency
                or quote_ms - self.last_persisted_quote.get(token, row["timestamp_ms"]) >= PROGRESS_CHECKPOINT_MS):
            self._publish_progress(row)

    def reset(self, reason="STREAM_RESET_OR_SHUTDOWN"):
        for token, row in list(self.tracking.items()):
            # The last observed quote is not a simulated exit.
            self._finish(token, "COVERAGE_INTERRUPTED", row["last_quote_ms"], reason=reason)
        self.spots.clear()
        self.display_options.clear()
        self.display_stocks.clear()
        self.hist.clear()
        self.episodes.clear()
        self.active.clear()

    def _paired_observation(self, candidate, option, *, now_ms, epoch):
        """Use the newest valid already-received causal stock observation.

        A later stock exchange timestamp can precede an older option update
        in arrival order. Never use that future stock observation.
        """
        stock_token = self.stocks[candidate.contract.underlying]
        history = self.spots.get(stock_token)
        if not history:
            raise KeyError(stock_token)
        option_ts = option.tick.get("exchange_timestamp")
        had_future = False
        had_causal = False
        for spot in reversed(history):
            if option.received_ms - spot.received_ms > MAX_AGE_MS:
                break
            ts = spot.tick.get("exchange_timestamp")
            if type(ts) is not int or type(option_ts) is not int:
                continue
            if ts > option_ts:
                had_future = True
                continue
            had_causal = True
            try:
                observation = pair(candidate, option, spot, stock_tokens=self.stocks,
                    active_epoch=epoch, now_ms=option.received_ms, now_unix_ms=now_ms,
                    max_spot_age_ms=MAX_AGE_MS, max_exchange_age_ms=MAX_EXCHANGE_AGE_MS)
            except (ValueError, TypeError, ArithmeticError):
                continue
            if spot is not history[-1]:
                self.diagnostics['causal_spot_fallback'] += 1
            return observation
        if had_future and not had_causal:
            raise ValueError("no causal underlying quote")
        raise ValueError("no valid fresh underlying quote")

    def sync_stream(self, connected, epoch):
        """A real stream discontinuity invalidates all dependent observations."""
        if not connected:
            if self.epoch is not None:
                self.diagnostics["stream_disconnected"] += 1
                self.reset(reason="STREAM_DISCONNECTED")
            self.epoch = self.sequence = None
            return
        if self.epoch != epoch:
            if self.epoch is not None:
                self.diagnostics["epoch_or_sequence_reset"] += 1
                self.diagnostics["epoch_reset"] += 1
                self.reset(reason="STREAM_EPOCH_CHANGED")
            self.epoch, self.sequence = epoch, None

    def _remember_display(self, cache, token, frame, **prices):
        stamp = frame.received_unix_ms
        exchange_ms = frame.snapshot.tick["exchange_timestamp"] * 1000
        previous = cache.get(token)
        if previous and (stamp < previous["quote_ms"] or
                         exchange_ms < previous["exchange_ms"]):
            cache.pop(token, None)
            return
        cache[token] = {"quote_ms":stamp,"exchange_ms":exchange_ms,**prices}

    def _invalidate_instrument(self, token, quote_ms, reason):
        # A bad stock packet invalidates its dependent entry histories, not
        # unrelated contracts or otherwise valid option-only outcome quotes.
        if token in self.stock_ids:
            self.spots.pop(token, None)
            self.display_stocks.pop(token, None)
            for option_token in self.options_by_stock.get(token, ()):
                self.hist.pop(option_token, None)
                self.active.pop(option_token, None)
                self.episodes.discard(option_token)
        elif token in self.contracts:
            self.display_options.pop(token, None)
            self.hist.pop(token, None)
            self.episodes.discard(token)
            self._finish(token, "COVERAGE_INTERRUPTED", quote_ms, reason=reason)
            self.active.pop(token, None)

    def consume(self, frame, *, now_ms, connected, epoch):
        x = frame.snapshot
        self.diagnostics["received"] += 1
        self.sync_stream(connected, epoch)
        if not connected or x.epoch != epoch:
            self.diagnostics["stale_or_disconnected"] += 1
            self.diagnostics["obsolete_epoch_frame" if connected else "disconnected_frame"] += 1
            return
        if self.sequence is not None and frame.sequence <= self.sequence:
            # Reject a replay/regression without moving the sequence high-water mark.
            self.diagnostics["sequence_replay_or_regression"] += 1
            self.reset(reason="STREAM_SEQUENCE_REGRESSION")
            return
        if self.sequence is not None and frame.sequence != self.sequence + 1:
            self.diagnostics["epoch_or_sequence_reset"] += 1
            self.diagnostics["sequence_reset"] += 1
            self.reset(reason="STREAM_SEQUENCE_GAP")
        self.sequence = frame.sequence
        token = x.tick.get("instrument_token")
        if not 0 <= now_ms - frame.received_unix_ms <= MAX_AGE_MS:
            self.diagnostics["stale_or_disconnected"] += 1
            self.diagnostics["invalid_receipt_age"] += 1
            self._invalidate_instrument(token, now_ms, "INVALID_RECEIPT_AGE")
            return
        self.diagnostics["fresh"] += 1
        if x.tick.get("mode") != "full":
            self.diagnostics["partial_quote"] += 1
            if token in self.stock_ids:
                self.diagnostics["partial_stock_quote"] += 1
            elif token in self.contracts:
                self.diagnostics["partial_option_quote"] += 1
            self._invalidate_instrument(token, frame.received_unix_ms, "PARTIAL_OPTION_QUOTE")
            return
        self.frames += 1
        if token in self.stock_ids:
            self.diagnostics['stock_frame'] += 1
            ts = x.tick.get("exchange_timestamp")
            if (x.tick.get("tradable") is not True or type(ts) is not int or ts <= 0
                    or not 0 <= now_ms - ts * 1000 <= MAX_EXCHANGE_AGE_MS
                    or _optional_price(x.tick.get("last_price")) is None):
                self.diagnostics["invalid_stock_quote"] += 1
                self._invalidate_instrument(token, frame.received_unix_ms, "INVALID_STOCK_QUOTE")
                return
            history = self.spots.setdefault(token, deque(maxlen=SPOT_HISTORY_LIMIT))
            if history and x.received_ms < history[-1].received_ms:
                self.diagnostics["stock_receipt_regression"] += 1
                self._invalidate_instrument(token, frame.received_unix_ms, "STOCK_RECEIPT_REGRESSION")
                return
            self.diagnostics["valid_stock_frame"] += 1
            self._remember_display(self.display_stocks,token,frame,
                                   ltp=_optional_price(x.tick.get("last_price")))
            history.append(x)
            while history and x.received_ms - history[0].received_ms > MAX_AGE_MS:
                history.popleft()
            return
        c = self.contracts.get(token)
        if c is None:
            self.diagnostics['unknown_token'] += 1
            return
        self.diagnostics['option_frame'] += 1
        stage = 'depth'
        try:
            candidate = assess(c,x,stock_tokens=self.stocks,session_date=self.session_date,
                active_epoch=epoch,now_ms=x.received_ms,now_unix_ms=now_ms,
                max_receipt_age_ms=MAX_AGE_MS,max_exchange_age_ms=MAX_EXCHANGE_AGE_MS,
                capital_limit=Decimal("1e30"),max_friction_points=Decimal("1e30"),min_lot=self.min_lot)
            self.diagnostics['valid_depth'] += 1
            self._remember_display(self.display_options,token,frame,
                                   ltp=_optional_price(x.tick.get("last_price")),
                                   bid=str(candidate.depth.worst_sell),
                                   ask=str(candidate.depth.worst_buy))
            stage = 'friction'
            # Observe existing signals even when the entry spread is no longer acceptable.
            self._observe_outcome(token, candidate, frame, now_ms)
            if candidate.friction_points > MAX_FRICTION:
                raise ValueError("depth friction limit")
            self.diagnostics["vwap_friction_pass"] += 1
            # Entry and stop are anchored to marginal one-lot prices, not VWAP.
            # Apply the existing friction budget to that same conservative basis.
            worst_spread = candidate.depth.worst_buy - candidate.depth.worst_sell
            if worst_spread > MAX_FRICTION:
                raise ValueError("worst depth friction limit")
            self.diagnostics['depth_pass'] += 1
            self.diagnostics['friction_pass'] += 1
            stage = 'pair'
            obs = self._paired_observation(candidate, x, now_ms=now_ms, epoch=epoch)
            self.diagnostics['pair_pass'] += 1
            if token in self.tracking:
                self.tracking[token] = {**self.tracking[token],
                    "spot_ltp":str(obs.underlying_price),
                    "spot_paired_quote_ms":frame.received_unix_ms}
            stage = 'history'
            h = self.hist.setdefault(token,deque(maxlen=3))
            if h and obs.received_ms == h[-1].received_ms and obs.cumulative_volume >= h[-1].cumulative_volume:
                # Coalesce same-clock ticks; never invent a positive elapsed time.
                h[-1] = obs
                self.diagnostics['same_millisecond_coalesced'] += 1
                # No new elapsed time: do not keep an earlier entry actionable.
                self.active.pop(token, None)
                return
            if h and (not 0 < obs.received_ms-h[-1].received_ms <= MAX_GAP_MS or obs.cumulative_volume < h[-1].cumulative_volume):
                h.clear()
                self.episodes.discard(token)
                self.diagnostics['history_reset'] += 1
            h.append(obs)
            if len(h)<3:
                self.diagnostics['history_warmup'] += 1
                self.active.pop(token,None)
                return
            m = features(tuple(h),now_ms=x.received_ms,max_age_ms=MAX_AGE_MS,
                         max_gap_ms=MAX_GAP_MS,option_type=c.option_type)
        except (KeyError,ValueError,TypeError,ArithmeticError) as exc:
            if stage == 'pair':
                reason = ('missing_spot' if isinstance(exc, KeyError) else
                          'no_causal_spot' if str(exc) == 'no causal underlying quote' else
                          'no_fresh_valid_spot')
            elif stage in ('depth', 'friction'):
                reason = _REJECTION_REASONS.get(str(exc), 'depth_rejected')
                if stage == 'depth':
                    self.display_options.pop(token,None)
                    self._finish(token, 'COVERAGE_INTERRUPTED', frame.received_unix_ms,
                                 reason='INVALID_OPTION_BOOK_OR_TIMESTAMP')
            else:
                reason = 'history_rejected'
            self.diagnostics[reason] += 1
            self.rejected += 1
            # A missing asynchronous stock update is not a feed discontinuity.
            # Preserve earlier valid observations; the next valid observation
            # still enforces max gap, epoch and nondecreasing cumulative volume.
            if stage != 'pair':
                self.hist.pop(token,None)
                self.episodes.discard(token)
            self.active.pop(token,None)
            return
        entry = candidate.depth.worst_buy
        stop = ((entry-STOP_POINTS)/c.tick).to_integral_value(rounding=ROUND_FLOOR)*c.tick
        self.diagnostics['history_pass'] += 1
        gates = (('velocity_rejected', m.option_velocity >= MIN_VELOCITY),
                 ('spot_return_rejected', m.underlying_return >= MIN_SPOT_RETURN),
                 ('volume_rejected', m.volume_delta > 0),
                 ('bid_change_rejected', 0 < m.option_bid_change <= MAX_CHASE))
        failed = next((reason for reason, passed in gates if not passed), None)
        if failed is None:
            self.diagnostics['momentum_pass'] += 1
            if not 0 < stop < candidate.depth.worst_sell:
                failed = 'price_plan_rejected'
            else:
                self.diagnostics['price_plan_pass'] += 1
        eligible = failed is None
        onset = self.episodes.observe(token,eligible)
        # Invalidate on loss of momentum, stale data or price-plan failure.
        if not eligible:
            self.diagnostics[failed] += 1
            self.active.pop(token,None)
            self.rejected += 1
            return
        previous = self.active.get(token)
        if previous:
            bid = candidate.depth.worst_sell
            if (now_ms-previous["timestamp_ms"] > SIGNAL_TTL_MS
                # Do not advertise an old entry when the conservative ask
                # no longer supports that reference price.
                or entry > Decimal(previous["entry"])
                or bid <= Decimal(previous["stop"])
                or bid >= Decimal(previous["target"])):
                self.active.pop(token,None)
            else:
                # Keep immutable emission metadata separate from current observations.
                # The tracking row already contains the current paired bid and clock.
                current = self.tracking.get(token)
                if current is not None and current["outcome_state"] == "OBSERVING":
                    self.active[token] = current
                else:
                    self.active.pop(token, None)
        if not onset or token in self.tracking:
            self.diagnostics['episode_deduplicated'] += 1
            return
        self.diagnostics['episode_onset'] += 1
        # Record causal entry evidence for prospective calibration. Do not fit
        # new momentum gates to the five observed stops in the old cohort.
        a, b, latest = h
        first_leg_velocity = (b.bid_vwap - a.bid_vwap) * 1000 / (b.received_ms - a.received_ms)
        two_rising_legs = a.bid_vwap < b.bid_vwap < latest.bid_vwap
        direction = 1 if c.option_type == "CE" else -1
        stock_continuation = (direction * (b.underlying_price-a.underlying_price) >= 0
                              and direction * (latest.underlying_price-b.underlying_price) >= 0)
        confirmation = two_rising_legs and stock_continuation
        self.diagnostics["confirmation_shadow_pass" if confirmation else
                         "confirmation_shadow_fail"] += 1
        self.diagnostics["emission_two_rising_legs" if two_rising_legs else
                         "emission_without_two_rising_legs"] += 1
        plan = PricePlan(entry,c.tick,stop)
        row = {"symbol":c.symbol,"token":token,"underlying":c.underlying,
               "exchange":c.exchange,
               "side":c.option_type,"lot_size":c.lot_size,"entry":str(entry),
               "strike":str(c.strike),"expiry":c.expiry.isoformat(),
               "spot_at_signal":str(obs.underlying_price),"spot_ltp":str(obs.underlying_price),
               "spot_paired_quote_ms":frame.received_unix_ms,
               "option_ltp":_optional_price(x.tick.get("last_price")),"option_bid":str(candidate.depth.worst_sell),
               "last_observed_option_ltp":_optional_price(x.tick.get("last_price")),
               "target":str(plan.first_target),"stop":str(stop),
               "targets":[str(ceil_tick(entry + Decimal(i), c.tick)) for i in range(1,5)],
               "target_reached":0,"outcome_state":"OBSERVING",
               "outcome_evidence_version":4,"target_first_observed_ms":{},
               "entry_latency_reference":{"policy":"FIRST_VALID_QUOTE_1S_TO_5S_V1",
                                          "state":"WAITING",
                                          "minimum_delay_ms":ENTRY_REFERENCE_DELAY_MS,
                                          "deadline_ms":ENTRY_REFERENCE_DEADLINE_MS},
               "trailing_reference":trailing_reference.initial(stop, candidate.depth.worst_sell),
               "min_observed_bid":str(candidate.depth.worst_sell),
               "max_observed_bid":str(candidate.depth.worst_sell),
               "observation_horizon_ms":OBSERVATION_HORIZON_MS,
               "signal_policy":"APEX_MARGINAL_FRICTION_V1",
               "entry_bid":str(candidate.depth.worst_sell),
               "entry_buy_vwap":str(candidate.depth.buy_vwap),
               "entry_sell_vwap":str(candidate.depth.sell_vwap),
               "entry_worst_spread":str(worst_spread),
               "entry_stop_buffer":str(candidate.depth.worst_sell-stop),
               "entry_history_span_ms":latest.received_ms-a.received_ms,
               "entry_latest_leg_ms":latest.received_ms-b.received_ms,
               "entry_first_leg_velocity":str(first_leg_velocity),
               "entry_acceleration":str(m.acceleration),
               "entry_directional_stock_return":str(m.underlying_return),
               "entry_volume_delta":m.volume_delta,
               "entry_bid_change":str(m.option_bid_change),
               "entry_two_rising_legs":two_rising_legs,
               "entry_stock_continuation":stock_continuation,
               "entry_confirmation_shadow":{"policy":"TWO_RISING_BIDS_NONREVERSING_STOCK_V1",
                                            "passed":confirmation},
               "velocity":str(m.option_velocity),"spread":str(m.spread),
               "timestamp_ms":frame.received_unix_ms,"last_quote_ms":frame.received_unix_ms,"sequence":frame.sequence}
        if self.on_signal is not None:
            try:
                signal_id = self.on_signal(row)
            except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
                raise OSError("Apex emission persistence failed") from exc
            if isinstance(signal_id, str):
                row = {**row, "signal_id": signal_id}
        self.tracking[token] = row
        self.last_persisted_quote[token] = row["timestamp_ms"]
        self.active[token] = row
        self.recent.appendleft(row)
        self.signals += 1
        self.diagnostics['emitted'] += 1

    def snapshot(self, now_ms, connected):
        current = [r for r in self.active.values()
                   if connected and r["outcome_state"] == "OBSERVING"
                   and 0 <= now_ms-r["timestamp_ms"] <= SIGNAL_TTL_MS
                   and 0 <= now_ms-r["last_quote_ms"] <= MAX_AGE_MS
                   and r.get("spot_paired_quote_ms") == r["last_quote_ms"]]
        tracked = [r for r in self.tracking.values() if connected
                   and r["outcome_state"] == "OBSERVING"
                   and 0 <= now_ms-r["last_quote_ms"] <= MAX_AGE_MS]
        def fresh(cache):
            return {str(token):row.copy() for token,row in cache.items()
                    if connected and 0 <= now_ms-row["quote_ms"] <= MAX_AGE_MS
                    and 0 <= now_ms-row["exchange_ms"] <= MAX_EXCHANGE_AGE_MS}
        # These quotes are independent display observations, never paired
        # entry confirmation or evidence that an expired signal reopened.
        stocks = fresh(self.display_stocks)
        return {"display_options":fresh(self.display_options),
                "display_stocks":{name:stocks[str(token)] for name,token in self.stocks.items()
                                  if str(token) in stocks},
                "signals":sorted(current,key=lambda r:r["timestamp_ms"],reverse=True),
                "tracked_signals":sorted(tracked,key=lambda r:r["timestamp_ms"],reverse=True),
                "recent_signals":list(self.recent),"generated":self.signals,
                "frames":self.frames,"rejected":self.rejected,"diagnostics":dict(self.diagnostics),
                "contracts":len(self.contracts),"stocks":len(self.stocks)}
