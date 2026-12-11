"""Prospective StepUp option replay using only recorded Kite ticker and depth snapshots.

Compares raw ladder, confirmation, liquidity, premium confirmation and
adaptive protection. No orders, historical backfills or PHP signal input.
Paper fills are top-of-book proxies; this is not broker-fill or profit proof.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time
import json
from math import isfinite
from pathlib import Path
from types import SimpleNamespace

from app.services.stepup_research_book import StepUpNextBook, IST
from app.services.stepup_adaptive import UnderlyingProtection, LongPremiumProtection, POLICY as EXIT_POLICY
from app.services.snapback_costs_v2 import COST_SCHEDULE_VERSION_V2, statutory_charges_v2
from app.engines.stepup import STEPUP_UNIVERSE_42

POLICIES = ("raw_ticks", "confirmed", "confirmed_liquidity", "confirmed_premium", "confirmed_adaptive",
            "standalone_raw_5", "standalone_confirmed_5", "standalone_premium_5",
            "php_observed_fixed", "php_observed_5")
REFERENCE_POLICIES = frozenset(("php_observed_fixed", "php_observed_5"))
STANDALONE_POLICIES = frozenset(("standalone_raw_5", "standalone_confirmed_5", "standalone_premium_5"))
ADAPTIVE_5_POLICIES = STANDALONE_POLICIES | {"php_observed_5"}
STANDALONE_RISK = 0.05
MAX_INITIAL_FRICTION_FRACTION_OF_RISK = 0.5
MAX_QUOTE_AGE_MS = 15_000
MAX_PROTECTION_GAP_MS = 30_000
MAX_SPREAD_PCT = 0.02
NO_ENTRY_AFTER = time(15, 0)
FORCE_EXIT_AT = time(15, 20)


def policies_for_input(kite_only: bool):
    """Choose comparators explicitly; no PHP-derived policy in Kite-only mode."""
    return tuple(p for p in POLICIES if not kite_only or p not in REFERENCE_POLICIES)


def clock(value):
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return dt.astimezone(IST) if dt.tzinfo else dt.replace(tzinfo=IST)


def ms(dt):
    return int(dt.timestamp() * 1000)


def positive(v):
    return type(v) in (float, int) and isfinite(v) and v > 0


def depth(quote, contract, receipt):
    """Reject stale/unknown, crossed or one-sided depth; no synthetic premiums."""
    if not isinstance(quote, dict) or quote.get("instrument_token") != contract["instrument_token"]:
        return None
    try:
        stamp = clock(quote.get("exchange_timestamp") or quote.get("timestamp"))
        bid, ask = quote["bid"]["price"], quote["ask"]["price"]
        bq, aq = quote["bid"]["quantity"], quote["ask"]["quantity"]
    except (KeyError, ValueError, TypeError, AttributeError):
        return None
    if (stamp.date() != receipt.date() or not 0 <= ms(receipt) - ms(stamp) <= MAX_QUOTE_AGE_MS
            or not all(positive(v) for v in (bid, ask, bq, aq)) or bid > ask):
        return None
    return float(bid), float(ask), int(bq), int(aq)


def premium_confirmation(previous, current, contract, receipt):
    """Require fresh successive full-lot observations and bid above prior ask.

    Experimental price-strength filter, not a demonstrated trading edge.
    """
    if previous is None or current is None:
        return False
    previous_quote, previous_receipt = previous
    gap = ms(receipt) - ms(previous_receipt)
    if not 0 < gap <= MAX_PROTECTION_GAP_MS:
        return False
    old, new = depth(previous_quote, contract, previous_receipt), depth(current, contract, receipt)
    if old is None or new is None:
        return False
    try:
        old_stamp = clock(previous_quote.get("exchange_timestamp") or previous_quote.get("timestamp"))
        new_stamp = clock(current.get("exchange_timestamp") or current.get("timestamp"))
    except (ValueError, TypeError, AttributeError):
        return False
    if new_stamp <= old_stamp:
        return False
    lot = contract["lot_size"]
    return (min(old[2], old[3], new[2], new[3]) >= lot
            and (old[1] - old[0]) / old[1] <= MAX_SPREAD_PCT
            and (new[1] - new[0]) / new[1] <= MAX_SPREAD_PCT
            and new[0] > old[1])


def ticks(path, day, audit, *, symbols=STEPUP_UNIVERSE_42):
    allowed = frozenset(symbols)
    if not allowed:
        raise ValueError("empty replay universe")
    prior_receipt = -1
    ids = set()
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
                if rec.get("kind") != "tick" or rec.get("schema") != 3 or rec.get("source") != "ticker":
                    continue
                receipt, epoch = rec["received_ms"], rec["ts_s"]
                sym, ident = rec["sym"], rec["observation_id"]
                if (type(receipt) is not int or type(epoch) is not int or receipt < epoch * 1000
                        or sym not in allowed or not isinstance(ident, str)
                        or not ident or not positive(rec["ltp"])):
                    raise ValueError("Invalid tick")
                observed = datetime.fromtimestamp(receipt / 1000, IST)
                if observed.date().isoformat() != day:
                    raise ValueError("Wrong session")
                if receipt < prior_receipt or ident in ids:
                    audit["nonmonotonic_or_duplicate_tape_rows"] += 1
                    continue
                prior_receipt = receipt
                ids.add(ident)
                audit["ticker_rows"] += 1
                yield sym, SimpleNamespace(
                    source="ticker", from_post_close_feed=rec.get("post_close_feed") is True,
                    received_ms=receipt, ts_s=epoch, ltp=float(rec["ltp"]),
                    hms=rec["hms"], session_open=rec.get("open"))
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError, OSError):
                audit["invalid_tape_rows"] += 1


def fees(contract, side, premium):
    return statutory_charges_v2(exchange=contract["key"].split(":")[0],
                                segment="OPTIONS", side=side, price=premium,
                                quantity=contract["lot_size"])["total"]


class FreshTickerBook:
    """Benchmark price monitor independent of either candidate ladder state.

    A reference strategy needs an observed fresh underlying, not the
    challenger's opening seed or its directional eligibility.
    """
    def __init__(self, day):
        self.day = day
        self.symbols = {}
        self.invalid = {}
        self.overflow = False

    def observe(self, sym, sample):
        if (sample.source != "ticker" or sample.from_post_close_feed
                or sym not in STEPUP_UNIVERSE_42 or not positive(sample.ltp)
                or not 0 <= sample.received_ms - sample.ts_s * 1000 <= 5000):
            return
        stamp = datetime.fromtimestamp(sample.ts_s, IST)
        receipt = datetime.fromtimestamp(sample.received_ms / 1000, IST)
        if (stamp.date() != self.day or receipt.date() != self.day
                or stamp.strftime("%H:%M:%S") != sample.hms
                or not time(9, 15) <= stamp.time() < time(15, 30)
                or receipt.time() >= time(15, 30)):
            return
        prior = self.symbols.get(sym)
        if prior and (sample.received_ms < prior.last_receipt or sample.ts_s < prior.last_epoch):
            return
        gap = bool(prior and sample.received_ms - prior.last_receipt > 75000)
        self.symbols[sym] = SimpleNamespace(price=float(sample.ltp),
            last_receipt=sample.received_ms, last_epoch=sample.ts_s, unavailable=gap)

    def rows(self, now):
        out = {}
        for sym in STEPUP_UNIVERSE_42:
            e = self.symbols.get(sym)
            fresh = bool(e and not e.unavailable and
                         0 <= ms(now) - e.last_receipt <= 10000
                         and now.date() == self.day and time(9, 15) <= now.time() < time(15, 30))
            out[sym] = {"symbol": sym, "status": "WAIT", "ltp": e.price if e else None,
                        "data_eligible": fresh, "direction": None,
                        "trigger_time": None, "transitions": 0}
        return out


class ReferenceBook:
    """Observed PHP output for benchmark ONLY, never used by standalone policies.

    Require changed preopen baseline and receipt-clock admission. Source labels
    are not exchange timestamps. No trade is reconstructed from a closing page.
    """
    def __init__(self, day):
        self.day = day
        self.baseline = {}
        self.latest = {}
        self.seq = Counter()
        self.last = {}
        self.receipt = None
        self.stats = Counter()

    @staticmethod
    def core(row):
        return tuple(row.get(k) for k in ("direction", "entry", "exit", "stoploss"))

    def observe(self, source):
        if not isinstance(source, dict) or source.get("complete") is not True:
            return
        receipt = clock(source["response_received"])
        if receipt.date() != self.day or (self.receipt and receipt < self.receipt):
            raise ValueError("Noncausal reference receipt")
        self.receipt = receipt
        rows = source["rows"]
        self.stats["complete_frames"] += 1
        if receipt.time() < time(9, 15):
            self.baseline = {s: (self.core(r), r.get("signal_time")) for s, r in rows.items()}
            return
        if receipt.time() >= time(15, 30):
            return
        self.latest = {}
        for sym, r in rows.items():
            if sym not in self.baseline:
                continue
            core = self.core(r)
            fp = (core, r.get("signal_time"))
            if fp == self.baseline[sym] and sym not in self.last:
                continue
            try:
                label = time.fromisoformat(r["signal_time"])
            except (KeyError, ValueError, TypeError):
                continue
            if not time(9, 15) <= label <= receipt.time() or not all(positive(x) for x in core[1:]):
                continue
            if core[0] not in ("BUY", "SELL"):
                continue
            # Count transitions in levels/direction, not repeated clock rewrites.
            if core != self.last.get(sym):
                self.seq[sym] += 1
                self.last[sym] = core
                self.stats["observed_transitions"] += 1
            self.latest[sym] = r

    def rows(self, underlying, now):
        out = {}
        fresh = self.receipt is not None and 0 <= ms(now) - ms(self.receipt) <= 30_000
        for sym, row in underlying.items():
            ref = self.latest.get(sym) if fresh else None
            if not ref:
                out[sym] = {**row, "data_eligible": False}
                continue
            px = row.get("ltp")
            sign = 1 if ref["direction"] == "BUY" else -1
            risk = sign * (px - ref["stoploss"]) if positive(px) else 0
            reward = sign * (ref["exit"] - px) if positive(px) else 0
            out[sym] = {**row, "direction": ref["direction"], "entry": ref["entry"],
                        "stop": ref["stoploss"], "target": ref["exit"],
                        "trigger_time": ref["signal_time"], "transitions": self.seq[sym],
                        "data_eligible": row.get("data_eligible") is True and risk > 0 and reward > 0,
                        "reward_risk": reward / risk if risk > 0 else None}
        return out


@dataclass
class Position:
    contract: dict
    direction: str
    signal_id: tuple
    entry_receipt: int
    premium: float
    underlying: float
    stop: float
    target: float
    initial_risk: float
    buy_cost: float
    favorable: float
    exit_reason: str | None = None
    exit_decided_ms: int | None = None
    underlying_protection: UnderlyingProtection | None = None
    premium_protection: LongPremiumProtection | None = None
    last_depth_ms: int | None = None


class Policy:
    def __init__(self, name, capital, slippage_bps):
        self.name, self.capital, self.slippage = name, capital, slippage_bps / 10000
        self.used = set()
        self.pending = None
        self.position: Position | None = None
        self.trades = []
        self.audit = Counter()
        self.net = 0.0

    def available_budget(self):
        return min(self.capital, self.capital + self.net)

    def standalone_depth(self, quote, contract, receipt):
        """Real full-lot two-sided depth and affordable, cost-aware risk.
        Reject at both decision and later fill, without forecast premium targets.
        """
        q = depth(quote, contract, receipt)
        if q is None:
            return None
        bid, ask, bq, aq = q
        qty = contract["lot_size"]
        if min(bq, aq) < qty or (ask - bid) / ask > MAX_SPREAD_PCT:
            return None
        buy = ask * (1 + self.slippage)
        sell = bid * (1 - self.slippage)
        buy_fee = fees(contract, "BUY", buy)
        sell_fee = fees(contract, "SELL", sell)
        if buy * qty + buy_fee > self.available_budget():
            return None
        friction = (buy - sell) * qty + buy_fee + sell_fee
        if friction > buy * qty * STANDALONE_RISK * MAX_INITIAL_FRICTION_FRACTION_OF_RISK:
            return None
        return q

    def eligible(self, row):
        if not row.get("data_eligible") or not row["trigger_time"] or not row["transitions"]:
            return False
        if self.name not in ("raw_ticks", "standalone_raw_5", "standalone_premium_5", *REFERENCE_POLICIES) and row["status"] != "WATCH":
            return False
        sign = 1 if row["direction"] == "BUY" else -1
        return sign * (row["ltp"] - row["stop"]) > 0 and sign * (row["target"] - row["ltp"]) > 0

    def decide(self, rows, contracts, receipt, *, previous_options=None, options=None):
        if self.position is not None or self.pending is not None or receipt.time() >= NO_ENTRY_AFTER:
            return
        candidates = []
        for r in rows.values():
            ident = (r["symbol"], r["transitions"])
            side = "CE" if r["direction"] == "BUY" else "PE"
            if ident in self.used or not self.eligible(r) or (r["symbol"], side) not in contracts:
                continue
            contract = contracts[(r["symbol"], side)]
            if self.name in ADAPTIVE_5_POLICIES and self.standalone_depth(
                    (options or {}).get(contract["key"]), contract, receipt) is None:
                self.audit["standalone_economics_rejected"] += 1
                continue
            if self.name in ("confirmed_premium", "standalone_premium_5") and not premium_confirmation(
                    (previous_options or {}).get(contract["key"]),
                    (options or {}).get(contract["key"]), contract, receipt):
                self.audit["premium_confirmation_rejected"] += 1
                continue
            candidates.append((r, ident, contract))
        if not candidates:
            return
        r, ident, contract = min(candidates, key=lambda v: (-(v[0]["reward_risk"] or 0), v[0]["symbol"]))
        self.used.add(ident)
        self.pending = (r, ident, contract, ms(receipt))
        self.audit["entry_decisions"] += 1

    def request_exit(self, reason, stamp):
        if self.position is not None and self.position.exit_reason is None:
            self.position.exit_reason = reason
            self.position.exit_decided_ms = stamp

    def monitor(self, sym, sample, book):
        p = self.position
        if p is None or p.exit_reason or p.contract["symbol"] != sym or sample.received_ms <= p.entry_receipt:
            return
        evidence = book.symbols.get(sym)
        if sym in book.invalid or book.overflow or (evidence and evidence.unavailable):
            self.request_exit("underlying_data_gap", sample.received_ms)
            return
        if (evidence is None or evidence.last_receipt != sample.received_ms
                or sample.from_post_close_feed or evidence.price != sample.ltp):
            return
        px = evidence.price
        sign = 1 if p.direction == "BUY" else -1
        if p.underlying_protection is not None:
            reason = p.underlying_protection.observe(px)
            p.stop = p.underlying_protection.stop
            if reason:
                self.request_exit(reason, sample.received_ms)
            return
        if sign * (px - p.stop) <= 0:
            self.request_exit("underlying_stop", sample.received_ms)
        elif sign * (p.target - px) <= 0:
            self.request_exit("underlying_target", sample.received_ms)

    def before_frame(self, rows, started):
        if self.position is not None:
            p = self.position
            if started.time() >= FORCE_EXIT_AT:
                self.request_exit("time_exit", ms(started))
            elif not rows[p.contract["symbol"]]["data_eligible"]:
                self.request_exit("stale_underlying", ms(started))
            elif (p.premium_protection is not None and p.last_depth_ms is not None
                  and ms(started) - p.last_depth_ms > MAX_PROTECTION_GAP_MS):
                self.request_exit("option_depth_stale", ms(started))

    def initial_protections(self, p):
        return (UnderlyingProtection.start(p.direction,p.underlying,p.stop,p.target),
                LongPremiumProtection.start(p.premium,p.contract["lot_size"],
                    **({"risk_fraction":STANDALONE_RISK} if self.name in ADAPTIVE_5_POLICIES else {})))

    def fill_frame(self, rows, options, started, receipt):
        p = self.position
        if p is not None:
            q = depth(options.get(p.contract["key"]), p.contract, receipt)
            if p.exit_reason and p.exit_decided_ms < ms(started) and receipt.time() < time(15, 30):
                if q is None or q[2] < p.contract["lot_size"]:
                    self.audit["exit_depth_missing"] += 1
                    return
                px = q[0] * (1 - self.slippage)
                sell_cost = fees(p.contract, "SELL", px)
                gross = (px - p.premium) * p.contract["lot_size"]
                net = gross - p.buy_cost - sell_cost
                self.net += net
                self.trades.append({"contract": p.contract["key"], "symbol": p.contract["symbol"],
                    "side": p.contract["side"], "entry_action": "BUY " + p.contract["side"],
                    "exit_action": "SELL_TO_CLOSE " + p.contract["side"], "quantity": p.contract["lot_size"],
                    "entry_receipt_ms": p.entry_receipt, "exit_receipt_ms": ms(receipt),
                    "buy_price_proxy": p.premium, "sell_price_proxy": px,
                    "gross": gross, "buy_fee": p.buy_cost, "sell_fee": sell_cost,
                    "fees": p.buy_cost + sell_cost, "net": net,
                    "exit_reason": p.exit_reason,
                    "initial_underlying_stop": p.underlying_protection.initial_stop if p.underlying_protection else None,
                    "final_underlying_stop": p.stop,
                    "premium_peak_net_inr": p.premium_protection.peak_net_inr if p.premium_protection else None,
                    "premium_stop_net_inr": p.premium_protection.stop_net_inr if p.premium_protection else None})
                self.position = None
            elif p.premium_protection is not None and not p.exit_reason:
                if q is None or q[2] < p.contract["lot_size"]:
                    self.audit["protection_depth_missing"] += 1
                else:
                    p.last_depth_ms = ms(receipt)
                    bid_proxy = q[0] * (1 - self.slippage)
                    net_liquidation = ((bid_proxy - p.premium) * p.contract["lot_size"]
                                       - p.buy_cost - fees(p.contract, "SELL", bid_proxy))
                    reason = p.premium_protection.observe(net_liquidation)
                    if reason:
                        self.request_exit(reason, ms(receipt))
            return
        if self.pending is None:
            return
        r, ident, contract, decided = self.pending
        if decided >= ms(started):
            return
        self.pending = None
        current = rows[r["symbol"]]
        if (receipt.time() >= NO_ENTRY_AFTER or not self.eligible(current)
                or current["transitions"] != ident[1] or current["direction"] != r["direction"]):
            self.audit["entry_cancelled"] += 1
            return
        q = (self.standalone_depth(options.get(contract["key"]), contract, receipt)
             if self.name in ADAPTIVE_5_POLICIES else
             depth(options.get(contract["key"]), contract, receipt))
        if q is None or q[3] < contract["lot_size"]:
            self.audit["entry_depth_missing"] += 1
            return
        bid, ask, _, _ = q
        if self.name in ("confirmed_liquidity", "confirmed_premium", "confirmed_adaptive") and (ask - bid) / ask > MAX_SPREAD_PCT:
            self.audit["spread_rejected"] += 1
            return
        premium = ask * (1 + self.slippage)
        buy_cost = fees(contract, "BUY", premium)
        budget = self.available_budget()
        if premium * contract["lot_size"] + buy_cost > budget:
            self.audit["capital_rejected"] += 1
            return
        # Use geometry known at the next request, not a future quote or ladder fill.
        self.position = Position(contract, current["direction"], ident, ms(receipt), premium,
                                 current["ltp"], current["stop"], current["target"],
                                 abs(current["ltp"] - current["stop"]), buy_cost, 0)
        if self.name == "confirmed_adaptive" or self.name in ADAPTIVE_5_POLICIES:
            self.position.underlying_protection, self.position.premium_protection = self.initial_protections(self.position)
            self.position.last_depth_ms = ms(receipt)
            if q[2] >= contract["lot_size"]:
                bid_proxy = bid * (1 - self.slippage)
                initial_net = ((bid_proxy - premium) * contract["lot_size"]
                               - buy_cost - fees(contract, "SELL", bid_proxy))
                reason = self.position.premium_protection.observe(initial_net)
                if reason:
                    self.request_exit(reason, ms(receipt))
        self.audit["paper_entries"] += 1

    def result(self):
        equity = peak = drawdown = 0.0
        wins = losses = 0.0
        for trade in self.trades:
            pnl = trade["net"]
            wins += max(pnl, 0)
            losses += max(-pnl, 0)
            equity += pnl
            peak = max(peak, equity)
            drawdown = max(drawdown, peak - equity)
        return {"closed_trades": len(self.trades),
                "unresolved_positions": int(self.position is not None),
                "net_closed_pnl": round(self.net, 2),
                "complete_net_pnl": round(self.net, 2) if self.position is None and self.trades else None,
                "evaluation_status": ("UNRESOLVED" if self.position is not None else
                                      "CLOSED_TRADES" if self.trades else "NO_CLOSED_TRADES"),
                "net_expectancy": round(self.net / len(self.trades), 2) if self.trades else None,
                "profit_factor": round(wins / losses, 4) if losses > 0 else None,
                "win_rate": sum(t["net"] > 0 for t in self.trades) / len(self.trades) if self.trades else None,
                "closed_trade_drawdown": round(drawdown, 2),
                "audit": dict(self.audit), "trades": self.trades}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--paired", type=Path, required=True, help="JSONL Kite frames; optional PHP source observations")
    ap.add_argument("--kite-only", action="store_true", help="Ignore PHP source records and exclude all PHP policies")
    ap.add_argument("--universe", type=Path, required=True)
    ap.add_argument("--tape", type=Path, required=True)
    ap.add_argument("--day", required=True)
    ap.add_argument("--capital", type=float, required=True)
    ap.add_argument("--slippage-bps", type=float, default=10)
    ap.add_argument("--output", type=Path, required=True)
    args = ap.parse_args()
    if not positive(args.capital) or not 0 <= args.slippage_bps <= 100:
        raise ValueError("Invalid research budget/slippage")
    day = date.fromisoformat(args.day)
    universe = json.loads(args.universe.read_text())
    selected = clock(universe["selected_at"])
    if selected.date() != day:
        raise ValueError("Wrong-date contract selection")
    contracts = {}
    for key, contract in universe["contracts"].items():
        assert key == contract["key"] and contract["symbol"] in STEPUP_UNIVERSE_42
        assert contract["side"] in ("CE", "PE") and type(contract["lot_size"]) is int and contract["lot_size"] > 0
        assert date.fromisoformat(contract["expiry"]) > day and key.split(":")[0] in ("NFO", "BFO")
        ident = (contract["symbol"], contract["side"])
        assert ident not in contracts
        contracts[ident] = contract
    if not contracts:
        raise ValueError("No recorded session option universe")
    book = StepUpNextBook(args.day)
    standalone_book = StepUpNextBook(args.day, seed_end=time(9, 16), include_initial=True)
    policies = [Policy(p, args.capital, args.slippage_bps) for p in policies_for_input(args.kite_only)]
    audit = Counter()
    tape = iter(ticks(args.tape, args.day, audit))
    next_tick = next(tape, None)
    prior_frame = -1
    previous_options = {}
    reference = ReferenceBook(day)
    reference_prices = FreshTickerBook(day)
    pending_source = []
    depth_counts = Counter()
    first_frame = last_frame = None
    max_frame_gap_ms = 0

    def consume(until):
        nonlocal next_tick
        while next_tick is not None and next_tick[1].received_ms <= until:
            sym, sample = next_tick
            book.observe(sym, sample)
            standalone_book.observe(sym, sample)
            reference_prices.observe(sym, sample)
            for p in policies:
                p.monitor(sym, sample, reference_prices if p.name in REFERENCE_POLICIES else
                          standalone_book if p.name in STANDALONE_POLICIES else book)
            next_tick = next(tape, None)

    def consume_reference(until):
        nonlocal pending_source
        ready = [s for s in pending_source if clock(s["response_received"]) <= until]
        pending_source = [s for s in pending_source if clock(s["response_received"]) > until]
        for source in sorted(ready, key=lambda s: clock(s["response_received"])):
            reference.observe(source)

    def rows_at(dt, model=book):
        return {r["symbol"]: r for r in model.snapshot(dt, market_open=time(9, 15) <= dt.time() < time(15, 30))["rows"]}

    with args.paired.open(encoding="utf-8") as fh:
        for line in fh:
            pair = json.loads(line)
            source = None if args.kite_only else pair.get("source")
            if isinstance(source, dict) and source.get("complete") is True:
                pending_source.append(source)
            kite = pair.get("kite")
            if not isinstance(kite, dict):
                audit["missing_quote_batches"] += 1
                continue
            started, receipt = clock(kite["request_started"]), clock(kite["response_received"])
            if (started.date() != day or receipt.date() != day
                    or ms(started) < prior_frame or receipt < started):
                raise ValueError("Noncausal quote batch")
            prior_frame = ms(receipt)
            consume_reference(started)
            prior_reference_rows = None
            if receipt <= selected or not time(9, 15) <= receipt.time() < time(15, 30):
                continue
            consume(ms(started))
            prior_rows = rows_at(started)
            prior_standalone_rows = rows_at(started, standalone_book)
            prior_reference_prices = reference_prices.rows(started)
            prior_reference_rows = reference.rows(prior_reference_prices, started)
            for p in policies:
                p.before_frame(prior_reference_prices if p.name in REFERENCE_POLICIES else
                               prior_standalone_rows if p.name in STANDALONE_POLICIES else prior_rows, started)
            options = kite.get("options") or {}
            audit["option_frames"] += 1
            audit["option_quote_rows"] += sum(q is not None for q in options.values())
            if first_frame is None:
                first_frame = receipt
            if last_frame is not None:
                max_frame_gap_ms = max(max_frame_gap_ms, ms(receipt) - ms(last_frame))
            last_frame = receipt
            for contract in contracts.values():
                q = depth(options.get(contract["key"]), contract, receipt)
                if q is not None:
                    audit["fresh_two_sided_quote_rows"] += 1
                    if min(q[2], q[3]) >= contract["lot_size"]:
                        audit["full_lot_quote_rows"] += 1
                        depth_counts[contract["key"]] += 1
            # Apply intervening observations before recording fills at the
            # receipt clock. They may request an exit, but cannot fill on an
            # already-started quote request.
            consume(ms(receipt))
            for p in policies:
                p.fill_frame(prior_reference_rows if p.name in REFERENCE_POLICIES else
                             prior_standalone_rows if p.name in STANDALONE_POLICIES else prior_rows,
                             options, started, receipt)
            current = rows_at(receipt)
            consume_reference(receipt)
            current_standalone_rows = rows_at(receipt, standalone_book)
            current_reference_prices = reference_prices.rows(receipt)
            current_reference_rows = reference.rows(current_reference_prices, receipt)
            for p in policies:
                # A position opened at this receipt cannot retroactively act on
                # intervening ticks, but may request an exit from the current state.
                if p.position is not None and p.position.entry_receipt == ms(receipt):
                    row = (current_reference_prices if p.name in REFERENCE_POLICIES else
                           current_standalone_rows if p.name in STANDALONE_POLICIES else current)[p.position.contract["symbol"]]
                    if not row["data_eligible"]:
                        p.request_exit("stale_underlying_at_fill", ms(receipt))
                    else:
                        px = row["ltp"]
                        sign = 1 if p.position.direction == "BUY" else -1
                        if sign * (px - p.position.stop) <= 0:
                            p.request_exit("underlying_stop_at_fill", ms(receipt))
                        elif sign * (p.position.target - px) <= 0:
                            p.request_exit("underlying_target_at_fill", ms(receipt))
                p.decide(current_reference_rows if p.name in REFERENCE_POLICIES else
                         current_standalone_rows if p.name in STANDALONE_POLICIES else current,
                         contracts, receipt, previous_options=previous_options, options=options)
            previous_options = {key: (quote, receipt) for key, quote in options.items()}

    report = {"day": args.day, "capital_per_policy": args.capital,
              "slippage_bps_each_side": args.slippage_bps,
              "cost_schedule": COST_SCHEDULE_VERSION_V2, "adaptive_exit_policy": EXIT_POLICY,
              "entry_transaction": "BUY CE or BUY PE only",
              "premium_confirmation_policy": "fresh successive full-lot depth, spread <= 2%, current bid > previous ask; fixed exits; experimental",
              "standalone_candidate": {
                  "risk_fraction": STANDALONE_RISK,
                  "initial_friction_fraction_of_risk": MAX_INITIAL_FRICTION_FRACTION_OF_RISK,
                  "entry_modes": sorted(STANDALONE_POLICIES),
                  "opening_seed_end": "09:16:00",
                  "initial_observed_state_candidate": True,
                  "observed_opening_symbols": len(standalone_book.symbols),
                  "invalid_symbols": dict(standalone_book.invalid),
                  "qualification": "Frozen after Dec9 exploratory diagnosis; no PHP signal input or live execution."
              },
              "input_mode": "KITE_ONLY" if args.kite_only else "PAIRED",
              "php_benchmark": None if args.kite_only else {"premarket_baseline_symbols": len(reference.baseline),
                                "session_symbols": len(reference.last),
                                "audit": dict(reference.stats),
                                "qualification": "Observed source transitions at receipt; independent fresh ticker prices, same option universe; no exact PHP source or hidden signals."},
              "contracts": len(contracts), "audit": dict(audit),
              "observed_opening_symbols": len(book.symbols),
              "opening_symbols": sorted(book.symbols),
              "invalid_symbols": dict(book.invalid),
              "capture_coverage": {
                  "first_option_frame": first_frame.isoformat() if first_frame else None,
                  "last_option_frame": last_frame.isoformat() if last_frame else None,
                  "max_frame_gap_ms": max_frame_gap_ms,
                  "full_lot_frames_per_contract": {c["key"]: depth_counts[c["key"]] for c in contracts.values()},
                  "contracts_with_full_lot_depth": len(depth_counts),
              },
              "evidence_status": ("NO_USABLE_MARKET_EVIDENCE" if not book.symbols or not depth_counts
                                  else "PARTIAL_OR_FULL_SESSION_RESEARCH_ONLY"),
              "policies": {p.name: p.result() for p in policies},
              "promotion_eligible": False, "live_execution": False,
              "qualification": "Single-session quote-based paper fill proxies; displayed depth is not a fill guarantee. "
              "Missing/unresolved trades and incomplete capture cannot establish profitability. "
              "Fee schedule modeled, not independently verified against broker bills. No held-out acceptance."}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, allow_nan=False)
    print(json.dumps({**report, "policies": {k: {x: y for x, y in v.items() if x != "trades"}
                                             for k, v in report["policies"].items()}}, indent=2))


if __name__ == "__main__":
    main()
