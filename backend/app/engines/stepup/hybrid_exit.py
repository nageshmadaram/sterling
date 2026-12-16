"""Read-only PHP-entry / Maddy-style exit observation book.

The exit geometry is an explicit observed-rung candidate, not Maddy's undisclosed
formula. Dec16 observations support adjacent-rung targets and entry-anchored
static stops but also show changing rung values; parity is unverified. Neither
publisher rows nor inferred OHLC paths are accepted as strategy inputs.
"""
from collections import Counter, deque
from dataclasses import asdict, dataclass
from decimal import Decimal, ROUND_HALF_UP
from .engine import StepUpState, V4_FACTORS, level_label, _to_decimal, _validate_clock

POLICY = 'php_entry_maddy_style_v2'
LEGACY_EXIT_GEOMETRY = 'legacy_v4_candidate'
EXIT_GEOMETRY = 'observed_rung_grid_v2'
# Explicit globally shared candidate, constrained by post-refresh Dec16
# displayed targets. Not a time switch, per-symbol fit or publisher input.
EXIT_GEOMETRIES = {LEGACY_EXIT_GEOMETRY: {kind: dict(values) for kind, values in V4_FACTORS.items()}}
_observed = {kind: dict(values) for kind, values in V4_FACTORS.items()}
_observed['stock'].update({2: Decimal('0.0187'), -2: Decimal('-0.0186')})
_observed['index'][-4] = Decimal('-0.01195')
EXIT_GEOMETRIES[EXIT_GEOMETRY] = _observed
QUALIFICATION = 'Observed-grid candidate constrained by December 16 displays; initialization-grid, future-session parity and profitability unverified. Price observations are not trade fills.'


def exit_plan(state: StepUpState, geometry=EXIT_GEOMETRY) -> dict:
    """Keep the PHP entry/stop; replace only the adjacent target's geometry.

    No outer-rung extrapolation and no target on the wrong side of the PHP
    entry. Unsupported levels remain unavailable instead of inventing a price.
    """
    if geometry != 'php' and geometry not in EXIT_GEOMETRIES:
        raise ValueError('Unknown exit geometry')
    sign = 1 if state.direction == 'BUY' else -1
    index = state.entry_index + sign
    factors = EXIT_GEOMETRIES[geometry] if geometry != 'php' else V4_FACTORS
    factor = factors[state.instrument_type].get(index)
    target = state.session_open if index == 0 else (
        (state.session_open * (1 + factor)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        if factor is not None else None)
    if geometry == 'php':
        target = state.target_price
    elif geometry not in EXIT_GEOMETRIES:
        raise ValueError('Unknown exit geometry')
    valid = (state.active and target is not None and target > 0
             and sign * (target - state.entry_price) > 0
             and sign * (state.entry_price - state.initial_stop) > 0)
    return {'entry': float(state.entry_price), 'entry_level': state.entry_label,
            'target': float(target) if valid else None, 'target_level': level_label(index),
            'stop': float(state.initial_stop), 'available': bool(valid),
            'reason': None if valid else 'Unsupported or incompatible exit rung',
            'entry_policy': 'unchanged_php', 'exit_geometry': geometry}


@dataclass
class Observation:
    symbol: str
    exchange: str
    signal_id: int
    direction: str
    entry_time: str
    entry: float
    target: float
    stop: float
    target_level: str
    evidence: str
    last_time: str
    last_price: float
    status: str = 'OPEN'
    exit_time: str | None = None
    exit_price: float | None = None
    reason: str | None = None


class HybridExitBook:
    """One independent observation per PHP signal; exits never create entries."""
    def __init__(self, day, *, geometry=EXIT_GEOMETRY):
        if geometry != 'php' and geometry not in EXIT_GEOMETRIES:
            raise ValueError('Unknown exit geometry')
        self.geometry = geometry
        self.day = day
        self.current = {}
        self.counts = Counter()
        self.recent = deque(maxlen=128)
        self.last_clock = {}
        self.sequence = Counter()
        self.symbol_counts = {}

    def _count(self, symbol, name):
        self.counts[name] += 1
        self.symbol_counts.setdefault(symbol, Counter())[name] += 1

    def import_symbol(self, symbol, other):
        # Hydration is a replacement of the same symbol's replay, not a second
        # entry stream. Preserve other account symbols and avoid double counts.
        self.counts.subtract(self.symbol_counts.get(symbol, {}))
        self.symbol_counts[symbol] = other.symbol_counts.get(symbol, Counter()).copy()
        self.counts.update(self.symbol_counts[symbol])
        self.current.pop(symbol, None)
        if symbol in other.current:
            self.current[symbol] = other.current[symbol]
        if symbol in other.last_clock:
            self.last_clock[symbol] = other.last_clock[symbol]
        self.sequence[symbol] = other.sequence[symbol]
        self.recent = deque([x for x in self.recent if x['symbol'] != symbol] +
                            [x for x in other.recent if x['symbol'] == symbol], maxlen=128)

    def _close(self, pos, ts, price, reason, *, unresolved=False):
        if pos.status != 'OPEN':
            return
        pos.status = 'UNRESOLVED' if unresolved else 'CLOSED'
        pos.reason = reason
        if not unresolved:
            pos.exit_time, pos.exit_price = ts, float(price)
        self._count(pos.symbol, pos.status.lower())
        self._count(pos.symbol, reason)
        self.recent.append(asdict(pos))

    def invalidate(self, symbol, reason):
        pos = self.current.get(symbol)
        if pos:
            self._close(pos, pos.last_time, pos.last_price, reason, unresolved=True)

    def observe(self, state, events, price, ts, *, evidence='ticker', seed=False, exchange='NSE'):
        """Consume an already computed PHP state and its actual transitions.

        A candle proxy can never settle an observed exit. A >75s observation
        gap makes the existing lifecycle unresolved. A replacement PHP signal
        also ends the prior unresolved lifecycle unless its target/stop was
        actually observed first. No retrospective fills or immediate flips.
        """
        _validate_clock(self.day, ts)
        px = _to_decimal(price, 'price')
        if state is None or state.session_date != self.day:
            return
        sym = state.symbol
        prior = self.last_clock.get(sym)
        seconds = sum(int(v) * m for v, m in zip(ts.split(':'), (3600, 60, 1)))
        if prior is not None and seconds < prior:
            raise ValueError('Out-of-order hybrid observation')
        if not '09:15:00' <= ts <= '15:30:00':
            return
        if evidence in ('ticker', 'quote'):
            self.last_clock[sym] = seconds
        pos = self.current.get(sym)
        if pos and pos.status == 'OPEN':
            if not state.active:
                self.invalidate(sym, 'PHP_STATE_UNAVAILABLE')
            elif evidence not in ('ticker', 'quote'):
                pass
            elif prior is not None and seconds - prior > 75:
                self.invalidate(sym, 'OBSERVATION_GAP')
            else:
                sign = 1 if pos.direction == 'BUY' else -1
                if sign * (px - Decimal(str(pos.stop))) <= 0:
                    self._close(pos, ts, px, 'STATIC_STOP_OBSERVED')
                elif sign * (px - Decimal(str(pos.target))) >= 0:
                    self._close(pos, ts, px, 'RUNG_TARGET_OBSERVED')
            if evidence in ('ticker', 'quote'):
                pos.last_time, pos.last_price = ts, float(px)
        # Signal opportunities are copied from PHP, never reconstructed from
        # Maddy's labels. Every event is counted, including multi-rung ticks.
        signals = list(events)
        if seed:
            signals = [None] + signals
        for event in signals:
            self._count(sym, 'php_signals')
            self.sequence[sym] += 1
            if event is not None:
                from dataclasses import replace
                candidate = replace(state, direction=event.direction, entry_index=event.entry_index,
                                    entry_price=event.entry_price, initial_stop=event.initial_stop,
                                    target_price=event.target_price,
                                    target_index=event.entry_index+(1 if event.direction == 'BUY' else -1),
                                    signal_time=event.ts)
            else:
                candidate = state
            pos = self.current.get(sym)
            if pos and pos.status == 'OPEN':
                self.invalidate(sym, 'PHP_SIGNAL_REPLACED_BEFORE_OBSERVED_EXIT')
            plan = exit_plan(candidate, self.geometry)
            reason = plan['reason']
            sign = 1 if candidate.direction == 'BUY' else -1
            if evidence not in ('ticker', 'quote'):
                reason = 'ENTRY_IS_CANDLE_PROXY'
            elif not candidate.active:
                reason = 'PHP_STATE_UNAVAILABLE'
            elif plan['available'] and (sign * (px - Decimal(str(plan['target']))) >= 0
                                        or sign * (px - Decimal(str(plan['stop']))) <= 0):
                reason = 'ENTRY_OBSERVATION_OUTSIDE_EXIT_RANGE'
            if reason:
                self._count(sym, 'skipped')
                self.recent.append({'symbol': sym, 'exchange': exchange, 'signal_id': self.sequence[sym],
                                    'status': 'SKIPPED', 'reason': reason, 'entry_time': ts,
                                    'entry': plan['entry'], 'direction': candidate.direction, 'evidence': evidence})
                continue
            self.current[sym] = Observation(sym, exchange, self.sequence[sym], candidate.direction,
                ts, plan['entry'], plan['target'], plan['stop'], plan['target_level'],
                evidence, ts, float(px))
            self._count(sym, 'opened')
        if ts == '15:30:00':
            # Session boundaries are not a recorded market fill.
            self.invalidate(sym, 'REGULAR_SESSION_ENDED')

    def snapshot(self, *, feed_blocked=False, session_ended=False, as_of=None):
        rows = []
        for sym, pos in sorted(self.current.items()):
            row = asdict(pos)
            if pos.status == 'OPEN' and (feed_blocked or session_ended):
                row.update(status='UNRESOLVED', reason='FEED_UNAVAILABLE' if feed_blocked else 'REGULAR_SESSION_ENDED')
            if pos.status == 'OPEN' and not session_ended and not feed_blocked and as_of is not None:
                seconds = sum(int(v) * m for v, m in zip(as_of.split(':'), (3600, 60, 1)))
                if seconds-self.last_clock.get(sym, -100000)>75:
                    row.update(status='UNRESOLVED', reason='OBSERVATION_STALE')
            rows.append(row)
        return {'policy': POLICY, 'exit_geometry': self.geometry, 'entry_policy': 'unchanged_php',
                'publisher_parity_verified': False, 'profitability_verified': False,
                'live_execution': False, 'research_only': True, 'qualification': QUALIFICATION,
                'counts': {**dict(self.counts), 'unresolved_at_session_end': sum(
                    pos.status == 'OPEN' for pos in self.current.values()) if session_ended else 0},
                'rows': rows, 'recent': list(self.recent),
                'history_bounded': True, 'feed_blocked': bool(feed_blocked)}
