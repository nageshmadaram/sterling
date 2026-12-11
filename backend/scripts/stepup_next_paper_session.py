"""StepUp Next paper-only causal execution adapter.

Uses independent ticker evidence and later Kite quote requests. Does not
consume PHP signals, connect to a broker, or modify production strategy state.
The policy is a new challenger, not a replacement for the frozen evaluator.
"""
from __future__ import annotations

from datetime import date, datetime, time
from math import isfinite
from typing import Callable

from app.services.stepup_research_book import StepUpNextBook, IST
from scripts.evaluate_stepup_standalone import (
    Policy, STANDALONE_POLICIES, NO_ENTRY_AFTER, clock, ms, positive, depth,
)

VERSION = "stepup-next-conditional-paper-v1"


class ConditionalPolicy(Policy):
    """Cancel a paper intent when its observed state is invalidated.

    Conditional fills are modeled at quote receipt, not an order submitted at
    request start. This is a separate policy hypothesis, not broker execution.
    """

    def __init__(self, name, capital, slippage_bps, emit):
        super().__init__(name, capital, slippage_bps)
        self.emit = emit
        self.last_option_stamp = {}
        self._deferred_exit_event = None
        self._opening = False

    def _event(self, kind, at, **fields):
        self.emit({"policy": self.name, "kind": kind, "receipt_ms": at,
                   "live_execution": False, **fields})

    @staticmethod
    def _contract(contract):
        return {k: contract.get(k) for k in ("key", "symbol", "side", "strike",
                                              "expiry", "lot_size", "instrument_token")}

    def cancel(self, stamp, reason):
        if self.pending is None:
            return
        _, ident, contract, decided = self.pending
        self.pending = None
        self.audit["conditional_entry_cancelled"] += 1
        self._event("ENTRY_CANCELLED", stamp, contract=self._contract(contract),
                    signal_id=list(ident), decided_ms=decided, reason=reason)

    def check_intent(self, rows, stamp, reason):
        if self.pending is None:
            return
        original, ident, contract, _ = self.pending
        row = rows.get(contract["symbol"])
        if (not row or not self.eligible(row)
                or row["transitions"] != ident[1]
                or row["direction"] != original["direction"]
                or datetime.fromtimestamp(stamp / 1000, IST).time() >= NO_ENTRY_AFTER):
            self.cancel(stamp, reason)

    def decide(self, rows, contracts, receipt, *, previous_options=None, options=None):
        old = self.pending
        super().decide(rows, contracts, receipt, previous_options=previous_options, options=options)
        if old is None and self.pending is not None:
            row, ident, contract, decided = self.pending
            self._event("ENTRY_INTENT", decided, contract=self._contract(contract),
                        signal_id=list(ident), underlying=row["ltp"],
                        underlying_stop=row["stop"], underlying_target=row["target"],
                        reward_risk=row["reward_risk"])

    def request_exit(self, reason, stamp):
        p = self.position
        was_pending = p is not None and p.exit_reason is not None
        super().request_exit(reason, stamp)
        if p is not None and not was_pending and p.exit_reason is not None:
            fields = dict(contract=self._contract(p.contract),signal_id=list(p.signal_id),reason=reason)
            if self._opening:
                self._deferred_exit_event = (stamp,fields)
            else:
                self._event("EXIT_INTENT",stamp,**fields)

    def _fresh_for_action(self, quote, contract, receipt, after_ms):
        if depth(quote, contract, receipt) is None:
            return False
        try:
            stamp = ms(clock(quote.get("exchange_timestamp") or quote.get("timestamp")))
        except (TypeError, ValueError, AttributeError):
            return False
        return stamp > after_ms

    def receive(self, request_rows, receipt_rows, options, started, receipt):
        """Process fills only on a later request with newer exchange evidence."""
        at = ms(receipt)
        self.check_intent(receipt_rows, at, "state_invalid_at_receipt")
        if self.pending is not None:
            _, _, contract, decided = self.pending
            if decided < ms(started):
                quote = options.get(contract["key"])
                if not self._fresh_for_action(quote, contract, receipt, decided):
                    self.cancel(at, "no_new_executable_depth")
                    return
        before = self.position
        pending = self.pending
        prior_trade_count = len(self.trades)
        effective = options
        if before is not None:
            key = before.contract["key"]
            quote = options.get(key)
            if before.exit_reason and before.exit_decided_ms < ms(started):
                if not self._fresh_for_action(quote, before.contract, receipt, before.exit_decided_ms):
                    effective = {**options, key: None}
            elif not before.exit_reason:
                if not self._fresh_for_action(quote, before.contract, receipt,
                                              self.last_option_stamp.get(key, before.entry_receipt)):
                    # A repeated or pre-entry exchange snapshot cannot tighten
                    # a trail or extend the observed fresh-depth lifetime.
                    effective = {**options, key: None}
        # Conditional fill retains request-start geometry and uses receipt
        # state only as a veto; it never enters on a future ladder level.
        self._opening = before is None
        try:
            super().fill_frame(request_rows, effective, started, receipt)
        finally:
            self._opening = False
        if before is None and self.position is not None:
            p = self.position
            q = options[p.contract["key"]]
            self.last_option_stamp[p.contract["key"]] = ms(clock(q.get("exchange_timestamp") or q.get("timestamp")))
            self._event("PAPER_OPEN", at, contract=self._contract(p.contract), signal_id=list(p.signal_id),
                        premium=p.premium, buy_fee=p.buy_cost, underlying=p.underlying,
                        underlying_stop=p.stop, underlying_target=p.target,
                        premium_risk_inr=p.premium_protection.risk_inr,
                        quote_time_ms=self.last_option_stamp[p.contract["key"]],
                        request_started_ms=ms(started))
            if self._deferred_exit_event is not None:
                stamp, fields = self._deferred_exit_event
                self._deferred_exit_event = None
                self._event("EXIT_INTENT",stamp,**fields)
        elif before is not None and self.position is not None:
            key = before.contract["key"]
            q = effective.get(key)
            if depth(q, before.contract, receipt) is not None:
                self.last_option_stamp[key] = ms(clock(q.get("exchange_timestamp") or q.get("timestamp")))
        if pending is not None and self.pending is None and self.position is None:
            _, ident, contract, decided = pending
            self._event("ENTRY_REJECTED", at, contract=self._contract(contract),
                        signal_id=list(ident), decided_ms=decided, reason="fill_constraints")
        if len(self.trades) > prior_trade_count:
            self._event("PAPER_CLOSED", at, contract=self._contract(before.contract),
                        signal_id=list(before.signal_id), trade=self.trades[-1])

    def finish(self, stamp):
        if self.pending is not None:
            self.cancel(stamp, "session_observations_ended")
        if self.position is not None:
            p = self.position
            self._event("PAPER_UNRESOLVED", stamp, contract=self._contract(p.contract),
                        signal_id=list(p.signal_id), premium=p.premium, reason=p.exit_reason or "no_observed_exit")


class NextPaperSession:
    """One session, three independently budgeted challenger lanes.

    Caller must serialize events in receipt order and provide complete input
    through each quote response. No automatic resume, order route, or PHP.
    """

    def __init__(self, day: str, contracts: dict, capital: float, slippage_bps: float,
                 sink: Callable[[dict], None], *, economic=False, quality_research=False, exhaustion_research=False, utilization_research=False, pullback_research=False, strike_research=False, account_risk_research=False, portfolio_research=False, alternatives=None, instrument_types=None, context_spec=None, context_settings=None):
        self.day = date.fromisoformat(day)
        if not positive(capital) or not isfinite(slippage_bps) or not 0 <= slippage_bps <= 100:
            raise ValueError("invalid research budget")
        if not contracts:
            raise ValueError("missing observed contracts")
        self.book = StepUpNextBook(day, seed_end=time(9, 16), include_initial=True,
                                  instrument_types=instrument_types)
        self.contracts = contracts
        self.sequence = 0
        self.sink = sink
        self.last_receipt = -1
        self.request = None
        self.previous_options = {}
        self.finished = False
        self.policies = [ConditionalPolicy(p, capital, slippage_bps, self.emit)
                         for p in sorted(STANDALONE_POLICIES)]
        self.context = None
        if (context_spec is None) != (context_settings is None):
            raise ValueError('context requires both dated universe and frozen settings')
        if context_spec is not None:
            from scripts.stepup_unified_context_replay import RecordedContext, ContextPolicy, POLICIES
            self.context = RecordedContext(context_spec, context_settings)
            self.policies.extend(ContextPolicy(p,self.context,capital,slippage_bps,self.emit) for p in POLICIES)
            self.policies.append(ContextPolicy('adaptive',self.context,capital,slippage_bps,self.emit,mode='sectoral'))
        if economic:
            from scripts.stepup_next_economic import EconomicPolicy, LANES
            self.policies.extend(EconomicPolicy(lane, capital, slippage_bps, self.emit) for lane in LANES)
        if quality_research:
            from scripts.stepup_next_quality import QualityPolicy, LANES as QUALITY_LANES
            self.policies.extend(QualityPolicy(lane, capital, slippage_bps, self.emit) for lane in QUALITY_LANES)
        if exhaustion_research:
            from scripts.stepup_next_exhaustion import ExhaustionPolicy, LANES as EXHAUSTION_LANES
            self.policies.extend(ExhaustionPolicy(lane, capital, slippage_bps, self.emit) for lane in EXHAUSTION_LANES)
        if utilization_research:
            from scripts.stepup_next_utilization_quotes import UtilizationPolicy, LANES as UTILIZATION_LANES
            self.policies.extend(UtilizationPolicy(lane, capital, slippage_bps, self.emit) for lane in UTILIZATION_LANES)
        if pullback_research:
            from scripts.stepup_next_pullback import PullbackPolicy
            self.policies.append(PullbackPolicy(capital,slippage_bps,self.emit))
        if strike_research or account_risk_research:
            from scripts.stepup_next_strikes import StrikePolicy, LANES as STRIKE_LANES
            if strike_research and (not alternatives or not any(len(v)>1 for v in alternatives.values())):
                raise ValueError("adjacent-strike evidence required for strike research")
            lanes = STRIKE_LANES if strike_research else (STRIKE_LANES[1],)
            self.policies.extend(StrikePolicy(lane,capital,slippage_bps,self.emit,alternatives or {})
                                 for lane in lanes)
        if portfolio_research:
            from scripts.stepup_next_portfolio import PortfolioPolicy, LANES as PORTFOLIO_LANES
            self.policies.extend(PortfolioPolicy(lane,capital,slippage_bps,self.emit) for lane in PORTFOLIO_LANES)

    def emit(self, event):
        self.sequence += 1
        self.sink({"schema": 1, "version": VERSION, "day": self.day.isoformat(),
                   "sequence": self.sequence, **event})

    def _advance(self, stamp):
        if self.finished or type(stamp) is not int or stamp < self.last_receipt:
            raise ValueError("noncausal or finished paper session")
        if datetime.fromtimestamp(stamp / 1000, IST).date() != self.day:
            raise ValueError("wrong paper session day")
        self.last_receipt = stamp

    def rows(self, stamp, symbols=None):
        dt = datetime.fromtimestamp(stamp / 1000, IST)
        kwargs = {} if symbols is None else {"symbols": symbols}
        return {r["symbol"]: r for r in self.book.snapshot(
            dt, market_open=time(9, 15) <= dt.time() < time(15, 30), **kwargs)["rows"]}

    def tick(self, symbol, sample):
        self._advance(sample.received_ms)
        if self.context is not None:
            self.context.observe(symbol,sample)
        self.book.observe(symbol, sample)
        for p in self.policies:
            p.monitor(symbol, sample, self.book)
            if p.pending is not None and p.pending[2]["symbol"] == symbol:
                p.check_intent(self.rows(sample.received_ms, (symbol,)), sample.received_ms,
                               "intervening_underlying_invalidated")

    def begin_request(self, started):
        if self.request is not None:
            raise ValueError("overlapping quote requests")
        if started.date() != self.day:
            raise ValueError("wrong quote date")
        self._advance(ms(started))
        rows = self.rows(ms(started))
        self.request = (started, rows)
        for p in self.policies:
            p.check_intent(rows, ms(started), "state_invalid_at_request")
            p.before_frame(rows, started)

    def end_request(self, receipt, options):
        if self.request is None:
            raise ValueError("quote response without request")
        self._advance(ms(receipt))
        started, request_rows = self.request
        self.request = None
        rows = self.rows(ms(receipt))
        for p in self.policies:
            p.receive(request_rows, rows, options, started, receipt)
            if time(9, 15) <= receipt.time() < NO_ENTRY_AFTER:
                p.decide(rows, self.contracts, receipt,
                         previous_options=self.previous_options, options=options)
        self.previous_options = {key: (quote, receipt) for key, quote in options.items()}

    def finish(self):
        if self.finished or self.request is not None:
            raise ValueError("unfinished or already finalized quote session")
        if self.last_receipt < 0:
            raise ValueError("no session observations")
        for p in self.policies:
            p.finish(self.last_receipt)
        self.finished = True
        return {"version": VERSION, "day": self.day.isoformat(), "live_execution": False,
                "promotion_eligible": False, "ledger_events": self.sequence,
                "invalid_symbols": dict(self.book.invalid),
                "observed_symbols": len(self.book.symbols),
                "policies": {getattr(p, "lane", p.name): p.result() for p in self.policies},
                "qualification": "Conditional paper quote proxies, not actual fills or verified profitable strategy."}
