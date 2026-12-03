"""Automatic, single-session paper strategy over ordered capture frames.

No broker execution authority. The caller supplies a verified universe and
exchange-session admission. Missing quotes censor rather than fabricate fills.
"""
from collections import deque
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .entry import Rules, evaluate, continuation, exhausted
from .adaptive_trail import VolatilityTrail
from .feed import pair
from .momentum import features
from .labels import Mark, first_passage
from .paper import Execution, Policy, Quote
from .risk import Risk
from .scanner import assess
from .ranking import Ranking, validate_window
from .paper_gate import PaperGate
from .episodes import Episodes
from .capture_window import Window
from .regime import RegimeRules, Regime, classify, permits


@dataclass(frozen=True)
class Settings:
    session_date: date
    rules: Rules
    max_age_ms: int
    max_exchange_age_ms: int
    max_gap_ms: int
    max_friction: Decimal
    entry_delay_ms: int
    exit_delay_ms: int
    horizon_ms: int
    trail_distance: Decimal
    adverse_points: Decimal
    round_trip_cost_inr: Decimal
    min_lot: int = 1000
    immediate_target: bool = False
    max_path: int = 4096
    volatility_trail: VolatilityTrail | None = None
    protect_net_point: bool = False
    ranking_window_ms: int | None = None
    regime: RegimeRules | None = None

    def __post_init__(self):
        for v in (self.max_age_ms,self.max_exchange_age_ms,self.max_gap_ms,
                  self.entry_delay_ms,self.exit_delay_ms,self.horizon_ms,
                  self.min_lot,self.max_path):
            if type(v) is not int or v <= 0:
                raise ValueError("invalid runtime limits")
        validate_window(self.ranking_window_ms,self.max_age_ms)
        if self.regime is not None and not isinstance(self.regime,RegimeRules):
            raise ValueError("invalid regime settings")
        if self.max_path > 4096:
            raise ValueError("unbounded replay path")
        Policy(1,self.entry_delay_ms,self.exit_delay_ms,self.horizon_ms,
               self.max_gap_ms,Decimal(1),self.trail_distance,
               self.adverse_points,self.round_trip_cost_inr,self.immediate_target,
               self.volatility_trail,self.protect_net_point)

    def policy(self, quantity, entry):
        return Policy(quantity,self.entry_delay_ms,self.exit_delay_ms,self.horizon_ms,
                      self.max_gap_ms,entry,self.trail_distance,self.adverse_points,
                      self.round_trip_cost_inr,self.immediate_target,
                      self.volatility_trail,self.protect_net_point)


@dataclass
class ActivePath:
    execution: Execution
    sequence: int
    quotes: list[Quote] = field(default_factory=list)


class Runtime:
    def __init__(self, contracts, stocks, settings: Settings, risk: Risk, *, probability_gate=None, capture_window=None):
        self.contracts, self.stocks = dict(contracts), dict(stocks)
        if (not self.contracts or any(k != c.token for k,c in self.contracts.items())
                or any(c.underlying not in self.stocks for c in self.contracts.values())
                or set(self.contracts) & set(self.stocks.values())):
            raise ValueError("invalid stock-option universe")
        if probability_gate is not None and (not isinstance(probability_gate,PaperGate)
                or not probability_gate.valid_on(settings.session_date)):
            raise ValueError("invalid or expired forward paper model")
        if capture_window is not None and not isinstance(capture_window,Window):
            raise ValueError("invalid runtime observation window")
        self.entry_cutoff_ms = capture_window.entry_cutoff_ms(settings.session_date) if capture_window else None
        self.probability_gate = probability_gate
        self.s, self.risk = settings,risk
        self.initial_capital = risk.capital
        self.session_capital_evidence = None
        self.spots, self.hist, self.active = {},{},{}
        self.epoch, self.last_seq = None,None
        self.rejected, self.signals = 0,0
        self.diagnostics = {}
        self.exit_reasons = {}
        self.ranking = Ranking(settings.ranking_window_ms) if settings.ranking_window_ms is not None else None
        self.rank_clock = None
        self.episodes = Episodes()
        self.last_settlement_ms = None
        self.regime_counts = {}

    def _count(self, reason):
        self.diagnostics[reason] = self.diagnostics.get(reason,0)+1

    def _settle(self, token, result):
        path = self.active.pop(token)
        ex = path.execution
        self.risk.settle(token,result)
        if ex.terminal_ms is not None:
            self.last_settlement_ms = max(ex.terminal_ms,self.last_settlement_ms
                if self.last_settlement_ms is not None else ex.terminal_ms)
        self.exit_reasons[result.reason] = self.exit_reasons.get(result.reason,0)+1
        label = first_passage(ex.plan, marks=[Mark(q.time_ms,q.sell_vwap,q.epoch) for q in path.quotes],
                              entry_ms=ex.signal_ms, horizon_ms=ex.policy.horizon_ms,
                              max_gap_ms=ex.policy.max_gap_ms, epoch=ex.epoch)
        # Bid excursions over observed post-entry quotes only. These are not
        # exchange-wide extrema or actual fills; missing coverage stays unknown.
        observed = [q.sell_vwap for q in path.quotes
                    if ex.entry_ms is not None and ex.terminal_ms is not None
                    and ex.entry_ms <= q.time_ms <= ex.terminal_ms
                    and q.epoch == ex.epoch and q.sell_vwap.is_finite()
                    and q.sell_vwap > 0]
        excursion = None
        if result.status.value == "CLOSED" and result.entry is not None and observed:
            excursion = {"version": 1, "samples": len(observed),
                         "mae_points": str(max(Decimal(0), result.entry-min(observed))),
                         "mfe_points": str(max(Decimal(0), max(observed)-result.entry))}
        return {"kind":"PAPER_RESULT","token":token,"signal_sequence":path.sequence,
                "observed_bid_excursion":excursion,
                "status":result.status.value,"reason":result.reason,
                "target_observation":{"version":1,"outcome":label.outcome.value,
                    "elapsed_ms":label.elapsed_ms,
                    "observed_points":str(label.observed_points) if label.observed_points is not None else None},
                **{k:str(getattr(result,k)) if getattr(result,k) is not None else None
                   for k in ("entry","exit","gross_points","net_inr")}}

    def interrupt(self, reason):
        events = []
        for token in list(self.active):
            events.append(self._settle(token,self.active[token].execution.finish(reason)))
        self.hist.clear()
        self.spots.clear()
        self.episodes.clear()
        if self.ranking is not None:
            self.ranking.clear()
            self.rank_clock = None
        return events

    def consume(self, frame, *, admit_entries: bool):
        if type(admit_entries) is not bool:
            raise ValueError("explicit session admission required")
        x = frame.snapshot
        token = x.tick.get("instrument_token")
        events = []
        if self.last_seq is not None and frame.sequence <= self.last_seq:
            raise ValueError("nonmonotonic capture sequence")
        if self.epoch != x.epoch or (self.last_seq is not None and frame.sequence != self.last_seq+1):
            events.extend(self.interrupt("feed_discontinuity"))
        self.epoch,self.last_seq = x.epoch,frame.sequence
        # A rejected capture frame cannot prove a simulated fill. Match the
        # conservative offline replay boundary, including spot/history reset.
        if not admit_entries:
            self._count("CAPTURE_NOT_ADMITTED")
            events.extend(self.interrupt("capture_not_admitted"))
            return events
        if self.ranking is not None:
            self.rank_clock = x.received_ms
        if token in self.stocks.values():
            if self.ranking is not None:
                for underlying, stock_token in self.stocks.items():
                    if token == stock_token:
                        self.ranking.invalidate_underlying(underlying)
            self.spots[token] = x
            return events
        c = self.contracts.get(token)
        if c is None:
            return events
        s = self.s
        held = token in self.active
        if self.ranking is not None:
            self.ranking.discard(token)
        try:
            candidate = assess(c,x,stock_tokens=self.stocks,
                session_date=s.session_date,active_epoch=x.epoch,
                now_ms=x.received_ms,now_unix_ms=frame.received_unix_ms,
                max_receipt_age_ms=s.max_age_ms,max_exchange_age_ms=s.max_exchange_age_ms,
                capital_limit=Decimal("1e30"),
                max_friction_points=Decimal("1e30"),
                min_lot=s.min_lot)
        except ValueError:
            self.rejected += 1
            self._count("SCANNER_REJECTED")
            self.hist.pop(token,None)
            self.episodes.discard(token)
            if held:
                events.extend(self.interrupt("unexecutable_depth"))
            return events
        m = None
        regime = Regime("UNAVAILABLE") if s.regime is not None else None
        try:
            o = pair(candidate,x,self.spots[self.stocks[c.underlying]],
                     stock_tokens=self.stocks,active_epoch=x.epoch,
                     now_ms=x.received_ms,now_unix_ms=frame.received_unix_ms,
                     max_spot_age_ms=s.max_age_ms,max_exchange_age_ms=s.max_exchange_age_ms)
            h = self.hist.setdefault(token,deque(maxlen=s.regime.window if s.regime else 3))
            if h and not 0 < o.received_ms-h[-1].received_ms <= s.max_gap_ms:
                h.clear()
            h.append(o)
            if len(h) >= 3:
                m = features(tuple(h)[-3:],now_ms=x.received_ms,max_age_ms=s.max_age_ms,
                             max_gap_ms=s.max_gap_ms,option_type=c.option_type)
                if s.regime is not None:
                    regime = classify(h,s.regime,now_ms=x.received_ms,
                        max_age_ms=s.max_age_ms,max_gap_ms=s.max_gap_ms)
        except (KeyError,ValueError):
            self.hist.pop(token,None)
            m = None
        if regime is not None:
            self.regime_counts[regime.state] = self.regime_counts.get(regime.state,0)+1
        static_valid = (m is not None and candidate.capital <= self.initial_capital
                        and candidate.friction_points <= s.max_friction)
        decision = evaluate(candidate,m,s.rules) if static_valid else None
        eligible = decision is not None and decision.eligible and permits(regime,c.option_type)
        onset = self.episodes.observe(token,eligible)
        rank_info = None
        if self.ranking is not None and eligible:
            self.ranking.observe(candidate,m,x.received_ms)
            rank_info = self.ranking.position(token,x.received_ms)
        if held:
            path = self.active[token]
            if len(path.quotes) >= s.max_path:
                return events+self.interrupt("path_limit")
            if m is not None and exhausted(m, s.rules):
                self._count("HELD_MOMENTUM_EXHAUSTION")
            quote = Quote(token,x.epoch,x.received_ms,candidate.depth.buy_vwap,
                          candidate.depth.sell_vwap,
                          continuation(m, s.rules) if m is not None else None)
            path.quotes.append(quote)
            r = path.execution.advance(quote)
            if r is not None:
                events.append(self._settle(token,r))
            return events
        if self.entry_cutoff_ms is not None and frame.received_unix_ms >= self.entry_cutoff_ms:
            self._count("EXIT_OBSERVATION_ONLY")
            return events
        if m is None:
            self._count("FEATURES_UNAVAILABLE")
            return events
        if self.risk.halted:
            self._count("RISK_HALTED")
            return events
        if decision is None:
            self._count("STATIC_CAPITAL_OR_FRICTION")
            self.rejected += 1
            return events
        if not decision.eligible:
            self.rejected += 1
            for reason in decision.reasons:
                self._count(reason)
            return events
        if not permits(regime,c.option_type):
            self._count("REGIME_"+regime.state)
            self.rejected += 1
            return events
        if not onset:
            self._count("CONTINUOUS_ELIGIBLE_EPISODE")
            return events
        if rank_info is not None and rank_info["rank"] != 1:
            self._count("LOWER_RECENT_RANK")
            self.rejected += 1
            return events
        if self.probability_gate is not None:
            rejection = self.probability_gate.decision(c.option_type,s.session_date)
            if rejection is not None:
                self._count(rejection)
                self.rejected += 1
                return events
        # Portfolio replay defers settlement until after all admissions at
        # that receipt millisecond. Never recycle capacity on the same clock.
        if self.last_settlement_ms is not None and x.received_ms <= self.last_settlement_ms:
            self._count("SETTLEMENT_CLOCK_FENCE")
            self.rejected += 1
            return events
        plan = decision.hypothetical_plan
        p = s.policy(c.lot_size,plan.entry)
        reserve = plan.entry*c.lot_size+s.round_trip_cost_inr
        if not self.risk.admit(token,c.underlying,reserve):
            self.rejected += 1
            self._count("PORTFOLIO_REJECTED")
            return events
        self.active[token] = ActivePath(
            Execution(plan,token=token,epoch=x.epoch,signal_ms=x.received_ms,policy=p),
            frame.sequence)
        self.signals += 1
        events.append({"kind":"PAPER_SIGNAL","token":token,"symbol":c.symbol,
                       "signal_sequence":frame.sequence,"entry_cap":str(plan.entry),
                       "initial_stop":str(plan.initial_stop),"target":str(plan.first_target),
                       "opportunity_rank":rank_info,
                       "underlying_regime":regime.report() if regime is not None else None,
                       "paper_probability":self.probability_gate.report() if self.probability_gate else None,
                       "feature_snapshot":{"version":1,"session":s.session_date.isoformat(),
                           "epoch":x.epoch,"receipt_ms":x.received_ms,
                           "option_type":c.option_type,"underlying":c.underlying,
                           "lot_size":c.lot_size,"option_bid_change":str(m.option_bid_change),
                           "underlying_return":str(m.underlying_return),
                           "option_velocity":str(m.option_velocity),
                           "acceleration":str(m.acceleration),"volume_delta":m.volume_delta,
                           "spread":str(m.spread)}})
        return events

    def status(self):
        return {"signals":self.signals,"rejected":self.rejected,
                "active_paths":len(self.active),"reserved_positions":len(self.risk.reservations),
                "net_inr":str(self.risk.realized),"halted":self.risk.halted,
                "session_capital":self.session_capital_evidence,
                "regime":{"window":self.s.regime.window,"observations":dict(self.regime_counts)}
                    if self.s.regime is not None else None,
                "admissions":self.risk.trades,"last_sequence":self.last_seq,
                "policy":{"mode":"IMMEDIATE_TARGET" if self.s.immediate_target else
                          "VOLATILITY_TRAIL" if self.s.volatility_trail else "FIXED_TRAIL",
                          "protect_net_point":self.s.protect_net_point,
                          "max_deceleration":str(self.s.rules.max_deceleration)
                              if self.s.rules.max_deceleration is not None else None},
                "diagnostics":dict(self.diagnostics),"exit_reasons":dict(self.exit_reasons),
                "paper_probability":self.probability_gate.report() if self.probability_gate else None,
                "ranking":{"window_ms":self.s.ranking_window_ms,
                    "recent_candidates":[{"token":r.token,"symbol":self.contracts[r.token].symbol,
                        "score":str(r.score),"age_ms":self.rank_clock-r.received_ms}
                        for r in self.ranking.snapshot(self.rank_clock)[:10]]}
                    if self.ranking is not None and self.rank_clock is not None else None,
                "positions":[{"token":token,"symbol":self.contracts[token].symbol,
                              "signal_sequence":path.sequence,
                              **path.execution.snapshot()}
                             for token,path in self.active.items()]}
