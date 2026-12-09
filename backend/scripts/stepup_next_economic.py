"""Predeclared economic entry challenger for StepUp Next.

The underlying ladder alone does not quantify a long option's executable
reward. Use two synchronized observations to test price transmission into
the premium, and rank on an estimated after-cost reward/risk. This is a
local linear scenario, NOT a forecast, Greek estimate, or proven edge.
"""
from __future__ import annotations

from datetime import datetime, time
from math import isfinite

from scripts.evaluate_stepup_standalone import (
    NO_ENTRY_AFTER, STANDALONE_RISK, clock, depth, fees, ms,
    premium_confirmation, positive,
)
from scripts.stepup_next_paper_session import ConditionalPolicy

LANES = ("economic_raw_v1", "economic_confirmed_v1", "economic_confirmed_extend_v1")
MAX_PAIR_GAP_MS = 30_000
MAX_SYNC_MS = 5_000
MAX_TRIGGER_AGE_SECONDS = 90
MIN_NET_SCENARIO_RR = 1.5


def observation(row, quote, contract, receipt):
    """Match a real underlying observation with a fresh full-lot quote."""
    if not row or not row.get("data_eligible") or not positive(row.get("ltp")):
        return None
    q = depth(quote, contract, receipt)
    if q is None or min(q[2], q[3]) < contract["lot_size"]:
        return None
    try:
        underlying_at = clock(row["received_at"])
        option_at = clock(quote.get("exchange_timestamp") or quote.get("timestamp"))
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    if (underlying_at.date() != receipt.date() or not 0 <= ms(receipt) - ms(underlying_at) <= MAX_SYNC_MS
            or abs(ms(underlying_at) - ms(option_at)) > MAX_SYNC_MS):
        return None
    return {"row": dict(row), "quote": quote, "receipt": receipt, "option_at": option_at,
            "underlying_at": underlying_at, "bid": q[0], "ask": q[1]}


def scenario(previous, current, contract, slippage):
    """Linear favorable-price sensitivity, evaluated with net liquidation.

    Both observed moves must favor the same long option. Estimate reward at
    the current underlying target; charge both modeled transaction fees.
    Use at least the configured premium risk amount as denominator, even
    when the local observed slope would imply a smaller loss.
    """
    if previous is None or current is None:
        return None
    old, row = previous["row"], current["row"]
    if old.get("direction") != row.get("direction") or old.get("transitions") != row.get("transitions"):
        return None
    if (not 0 < ms(current["receipt"]) - ms(previous["receipt"]) <= MAX_PAIR_GAP_MS
            or current["option_at"] <= previous["option_at"]
            or current["underlying_at"] <= previous["underlying_at"]):
        return None
    if not premium_confirmation((previous["quote"], previous["receipt"]), current["quote"],
                                contract, current["receipt"]):
        return None
    direction = row["direction"]
    if direction not in ("BUY", "SELL") or contract["side"] != ("CE" if direction == "BUY" else "PE"):
        return None
    sign = 1 if direction == "BUY" else -1
    move = sign * (row["ltp"] - old["ltp"])
    risk = sign * (row["ltp"] - row["stop"])
    reward = sign * (row["target"] - row["ltp"])
    # Bid minus prior ask is conservative relative to midpoint movement.
    premium_move = current["bid"] - previous["ask"]
    if min(move, risk, reward, premium_move) <= 0:
        return None
    sensitivity = premium_move / move
    if not isfinite(sensitivity) or sensitivity > 1:
        # Do not extrapolate abnormal option-price transmission (>1 premium
        # point per underlying point), e.g. volatility or feed mismatch.
        return None
    qty = contract["lot_size"]
    buy = current["ask"] * (1 + slippage)
    sell = (current["bid"] + sensitivity * reward) * (1 - slippage)
    stop_bid = max(0, current["bid"] - sensitivity * risk) * (1 - slippage)
    buy_fee = fees(contract, "BUY", buy)
    reward_net = (sell - buy) * qty - buy_fee - fees(contract, "SELL", sell)
    # A zero premium has no executable sale; use full premium loss plus fee.
    stop_net = (stop_bid - buy) * qty - buy_fee - (fees(contract, "SELL", stop_bid) if stop_bid > 0 else 0)
    risk_net = max(buy * qty * STANDALONE_RISK, -stop_net)
    if not all(isfinite(v) for v in (reward_net, risk_net)) or reward_net <= 0 or risk_net <= 0:
        return None
    return {"estimated_net_reward": reward_net, "estimated_net_risk": risk_net,
            "scenario_rr": reward_net / risk_net, "observed_sensitivity": sensitivity,
            "scenario_only": True}


class EconomicPolicy(ConditionalPolicy):
    """New hypotheses, preserving the three original conditional comparators."""

    def __init__(self, lane, capital, slippage_bps, emit):
        if lane not in LANES:
            raise ValueError("unregistered economic lane")
        self.lane = lane
        # Keep base adaptive 5% exit mechanics exactly the same.
        super().__init__("standalone_raw_5", capital, slippage_bps,
                         lambda event: emit({**event, "policy": lane}))
        self.previous = {}
        self.intent_scenario = None

    def eligible(self, row):
        if not super().eligible(row):
            return False
        if self.lane != "economic_raw_v1" and row.get("status") != "WATCH":
            return False
        return True

    def decide(self, rows, contracts, receipt, *, previous_options=None, options=None):
        # Always advance observation history, including while holding a trade.
        current = {}
        for (symbol, side), contract in contracts.items():
            sample = observation(rows.get(symbol), (options or {}).get(contract["key"]), contract, receipt)
            if sample is not None:
                current[contract["key"]] = sample
        previous, self.previous = self.previous, current
        if self.pending is not None or self.position is not None or receipt.time() >= NO_ENTRY_AFTER:
            return
        candidates = []
        for row in rows.values():
            if not self.eligible(row):
                continue
            ident = (row["symbol"], row["transitions"])
            if ident in self.used:
                continue
            try:
                age = (receipt - datetime.combine(receipt.date(), time.fromisoformat(row["trigger_time"]),
                                                  tzinfo=receipt.tzinfo)).total_seconds()
            except (ValueError, TypeError):
                continue
            if not 0 <= age <= MAX_TRIGGER_AGE_SECONDS:
                self.audit["old_transition_rejected"] += 1
                continue
            side = "CE" if row["direction"] == "BUY" else "PE"
            contract = contracts.get((row["symbol"], side))
            if not contract:
                continue
            key = contract["key"]
            if self.standalone_depth((options or {}).get(key), contract, receipt) is None:
                self.audit["economic_depth_rejected"] += 1
                continue
            estimate = scenario(previous.get(key), current.get(key), contract, self.slippage)
            if not estimate or estimate["scenario_rr"] < MIN_NET_SCENARIO_RR:
                self.audit["economic_scenario_rejected"] += 1
                continue
            candidates.append((row, ident, contract, estimate))
        if not candidates:
            return
        row, ident, contract, estimate = min(candidates, key=lambda c: (-c[3]["scenario_rr"], c[0]["symbol"]))
        self.used.add(ident)
        self.pending = (row, ident, contract, ms(receipt))
        self.intent_scenario = estimate
        self.audit["entry_decisions"] += 1
        self._event("ENTRY_INTENT", ms(receipt), contract=self._contract(contract), signal_id=list(ident),
                    underlying=row["ltp"], underlying_stop=row["stop"], underlying_target=row["target"],
                    reward_risk=row["reward_risk"], **estimate)

    def receive(self, request_rows, receipt_rows, options, started, receipt):
        # Reprice the original sensitivity at actual later quote. No chase if
        # the remaining net scenario has deteriorated before conditional fill.
        if self.pending is not None and self.pending[3] < ms(started):
            row, ident, contract, _ = self.pending
            current = receipt_rows.get(contract["symbol"])
            quote = options.get(contract["key"])
            q = depth(quote, contract, receipt)
            if q is not None and current and self.eligible(current) and current["transitions"] == ident[1]:
                if observation(current, quote, contract, receipt) is None:
                    self.cancel(ms(receipt), "economic_observations_unsynchronized")
                    return
                sign = 1 if row["direction"] == "BUY" else -1
                reward = sign * (current["target"] - current["ltp"])
                risk = sign * (current["ltp"] - current["stop"])
                slope = self.intent_scenario["observed_sensitivity"]
                qty = contract["lot_size"]
                buy = q[1] * (1 + self.slippage)
                sell = (q[0] + max(0, reward) * slope) * (1 - self.slippage)
                stop_bid = max(0, q[0] - max(0, risk) * slope) * (1 - self.slippage)
                cost = fees(contract, "BUY", buy)
                net_reward = (sell - buy) * qty - cost - fees(contract, "SELL", sell)
                net_risk = max(buy * qty * STANDALONE_RISK,
                               (buy - stop_bid) * qty + cost + (fees(contract, "SELL", stop_bid) if stop_bid else 0))
                if reward <= 0 or risk <= 0 or net_reward < MIN_NET_SCENARIO_RR * net_risk:
                    self.cancel(ms(receipt), "economic_reward_eroded")
        super().receive(request_rows, receipt_rows, options, started, receipt)


    def monitor(self, sym, sample, book):
        p = self.position
        if self.lane != "economic_confirmed_extend_v1" or p is None or p.contract["symbol"] != sym:
            return super().monitor(sym, sample, book)
        # Preserve all existing evidence guards and stale-data exits.
        evidence = book.symbols.get(sym)
        if p.exit_reason or sample.received_ms <= p.entry_receipt:
            return
        if sym in book.invalid or book.overflow or (evidence and evidence.unavailable):
            self.request_exit("underlying_data_gap", sample.received_ms)
            return
        if (evidence is None or evidence.last_receipt != sample.received_ms
                or sample.from_post_close_feed or evidence.price != sample.ltp):
            return
        from scripts.stepup_next_followthrough import FollowThroughProtection
        if not isinstance(p.underlying_protection, FollowThroughProtection):
            p.underlying_protection = FollowThroughProtection(**vars(p.underlying_protection))
        protection = p.underlying_protection
        premium = p.premium_protection
        # Require prior observed net profit trail AND fresh option evidence.
        premium_trailing = bool(premium and premium.stage == "TRAILING" and p.last_depth_ms is not None
                                and 0 <= sample.received_ms - p.last_depth_ms <= MAX_PAIR_GAP_MS)
        was_extended = protection.extended
        reason = protection.observe_with_premium(evidence.price, premium_trailing=premium_trailing)
        p.stop = protection.stop
        if protection.extended and not was_extended:
            self._event("TARGET_EXTENSION", sample.received_ms, contract=self._contract(p.contract),
                        signal_id=list(p.signal_id), underlying=evidence.price,
                        underlying_stop=p.stop, premium_stop_net_inr=premium.stop_net_inr)
        if reason:
            self.request_exit(reason, sample.received_ms)
