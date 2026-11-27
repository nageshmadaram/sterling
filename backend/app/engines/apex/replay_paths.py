"""Offline reconstruction of policy-independent Apex paths from terminal journals.

Research only. Reuses causal depth and momentum primitives; no live admission,
portfolio counterfactual or execution authority. Conservative gaps truncate
paths instead of inferring quotes across unknown capture health.
"""
from collections import defaultdict, deque
from contextlib import closing
from datetime import date
from decimal import Decimal
import json

from .experiment import require_same

from . import PricePlan
from .entry import continuation, evaluate, parse_rules
from .feed import pair
from .momentum import features
from .paper import Policy, Quote
from .adaptive_trail import parse_trail
from .policy_comparison import Path, compare
from .scanner import Contract, assess
from .ranking import Ranking, validate_window
from .episodes import Episodes
from .capture_window import parse_window
from .regime import parse_regime, Regime, classify, permits


def reconstruct(run, config, signals, frames, *, max_frames=200_000,
                max_signals=1000, max_quotes=4096, boundaries=(), max_total_quotes=1_000_000):
    """Build original signal paths, or independent opportunity onsets if signals=None.

    Inputs are chronological journal rows, not future-selected winners.
    A missing signal frame or conflicting identity rejects the experiment.
    Unknown/false admission, epoch changes, gaps, invalid depth or the
    quote bound end affected paths. An unfinished replay stays unresolved.
    """
    for n, cap in ((max_frames, 200_000), (max_signals, 1000), (max_quotes, 4096)):
        if type(n) is not int or not 1 <= n <= cap:
            raise ValueError("invalid replay bounds")
    if type(max_total_quotes) is not int or not 0 <= max_total_quotes <= 1_000_000:
        raise ValueError("invalid total replay quote bound")
    total_quotes = 0
    boundaries = tuple(boundaries)
    if (len(boundaries)>10000 or any(type(seq) is not int or seq<0 for seq in boundaries)
            or tuple(sorted(set(boundaries))) != boundaries):
        raise ValueError("invalid capture boundaries")
    boundary_index = 0
    independent = signals is None
    s = config["settings"]
    path_limit = s.get("max_path",4096)
    if type(path_limit) is not int or not 1<=path_limit<=4096:
        raise ValueError("invalid configured path limit")
    max_quotes = min(max_quotes,path_limit)
    episode_protocol = config.get("admission_episode_protocol") == 1
    regime_rules = parse_regime(s.get("regime"))
    trail = parse_trail(s.get("volatility_trail"))
    protect = s.get("protect_net_point", False)
    rules = parse_rules(s["rules"]) if independent or "rules" in s else None
    window = s.get("ranking_window_ms")
    validate_window(window,s["max_age_ms"])
    ranking = Ranking(window) if window is not None else None
    if (ranking is not None or regime_rules is not None) and rules is None:
        raise ValueError("ranking requires explicit rules")
    day = date.fromisoformat(s["session_date"])
    capture_window = parse_window(config.get("research_capture_window"))
    entry_cutoff = capture_window.entry_cutoff_ms(day) if capture_window else None
    stocks = dict(config["stock_tokens"])
    contracts = {}
    for raw in config["contracts"]:
        row = dict(raw)
        row["expiry"] = date.fromisoformat(row["expiry"])
        for k in ("tick", "strike"):
            row[k] = Decimal(str(row[k]))
        c = Contract(**row)
        if c.token in contracts:
            raise ValueError("duplicate contract")
        contracts[c.token] = c
    if not contracts or set(contracts) & set(stocks.values()):
        raise ValueError("invalid replay universe")
    expected, paths = {}, {}
    for event in (() if independent else signals):
        seq, token = event["signal_sequence"], event["token"]
        if (type(seq) is not int or seq <= 0 or seq in expected or
                type(token) is not int or token not in contracts):
            raise ValueError("invalid or duplicate signal identity")
        if len(expected) >= max_signals:
            raise ValueError("signal bound exceeded")
        c, snap = contracts[token], dict(event["feature_snapshot"])
        recorded_rank = event.get("opportunity_rank")
        snap["recorded_regime"] = event.get("underlying_regime")
        snap["recorded_rank"] = recorded_rank
        snap["opportunity_rank"] = None
        if (snap["version"] != 1 or snap["session"] != day.isoformat()
                or snap["lot_size"] != c.lot_size or snap["underlying"] != c.underlying
                or snap["option_type"] != c.option_type):
            raise ValueError("signal metadata mismatch")
        plan = PricePlan(Decimal(event["entry_cap"]), c.tick, Decimal(event["initial_stop"]))
        if plan.first_target != Decimal(event["target"]):
            raise ValueError("signal target mismatch")
        p = Policy(c.lot_size, s["entry_delay_ms"], s["exit_delay_ms"],
                   s["horizon_ms"], s["max_gap_ms"], plan.entry,
                   Decimal(str(s["trail_distance"])), Decimal(str(s["adverse_points"])),
                   Decimal(str(s["round_trip_cost_inr"])), s.get("immediate_target", False),
                           trail, protect)
        expected[seq] = (token, snap, plan, p)
    active, histories, spots = defaultdict(list), {}, {}
    prev, epoch = None, None
    seen = set()
    episodes = Episodes()
    spot_tokens = set(stocks.values())
    for count, (frame, admitted) in enumerate(frames, 1):
        if count > max_frames:
            raise ValueError("frame bound exceeded")
        x, seq = frame.snapshot, frame.sequence
        token = x.tick.get("instrument_token")
        if prev is not None and seq <= prev:
            raise ValueError("nonmonotonic replay sequence")
        interrupted = False
        while boundary_index < len(boundaries) and boundaries[boundary_index] < seq:
            interrupted = True
            boundary_index += 1
        if interrupted or (prev is not None and seq != prev + 1) or epoch != x.epoch or admitted is not True:
            active.clear()
            histories.clear()
            spots.clear()
            episodes.clear()
            if ranking is not None:
                ranking.clear()
        prev, epoch = seq, x.epoch
        if seq in expected:
            t, snap, plan, p = expected[seq]
            if (t != token or snap["epoch"] != epoch or snap["receipt_ms"] != x.received_ms
                    or admitted is not True
                    or (entry_cutoff is not None and frame.received_unix_ms >= entry_cutoff)):
                raise ValueError("signal frame mismatch")
            seen.add(seq)
        if admitted is not True:
            continue
        if token in spot_tokens:
            if ranking is not None:
                for underlying, stock_token in stocks.items():
                    if token == stock_token:
                        ranking.invalidate_underlying(underlying)
            spots[token] = x
            continue
        c = contracts.get(token)
        if c is None:
            continue
        if ranking is not None:
            ranking.discard(token)
        # Existing research paths use executable depth without the entry filter.
        # The entry universe and original signal set are fixed by the journal.
        try:
            candidate = assess(c, x, stock_tokens=stocks, session_date=day,
                active_epoch=epoch, now_ms=x.received_ms, now_unix_ms=frame.received_unix_ms,
                max_receipt_age_ms=s["max_age_ms"], max_exchange_age_ms=s["max_exchange_age_ms"],
                capital_limit=Decimal("1e30") if independent or episode_protocol or active.get(token) else Decimal(str(config["capital_inr"])),
                max_friction_points=Decimal("1e30") if independent or episode_protocol or active.get(token) else Decimal(str(s["max_friction"])),
                min_lot=s.get("min_lot", 1000))
        except ValueError:
            histories.pop(token, None)
            episodes.discard(token)
            active.pop(token, None)
            if seq in expected:
                paths[seq] = []
            continue
        m = None
        regime = Regime("UNAVAILABLE") if regime_rules is not None else None
        try:
            o = pair(candidate, x, spots[stocks[c.underlying]], stock_tokens=stocks,
                     active_epoch=epoch, now_ms=x.received_ms, now_unix_ms=frame.received_unix_ms,
                     max_spot_age_ms=s["max_age_ms"], max_exchange_age_ms=s["max_exchange_age_ms"])
            h = histories.setdefault(token, deque(maxlen=regime_rules.window if regime_rules else 3))
            if h and not 0 < o.received_ms - h[-1].received_ms <= s["max_gap_ms"]:
                h.clear()
            h.append(o)
            if len(h) >= 3:
                m = features(tuple(h)[-3:], now_ms=x.received_ms, max_age_ms=s["max_age_ms"],
                             max_gap_ms=s["max_gap_ms"], option_type=c.option_type)
                if regime_rules is not None:
                    regime = classify(h,regime_rules,now_ms=x.received_ms,
                        max_age_ms=s["max_age_ms"],max_gap_ms=s["max_gap_ms"])
        except (KeyError, ValueError):
            histories.pop(token, None)
            m = None
        # Add this quote to every earlier signal on this contract, even if its
        # original execution has closed. Never append the signal quote itself.
        for old in tuple(active.get(token, ())):
            quotes = paths[old]
            last = quotes[-1].time_ms if quotes else expected[old][1]["receipt_ms"]
            if len(quotes) >= max_quotes or not 0 < x.received_ms - last <= s["max_gap_ms"]:
                active[token].remove(old)
                continue
            if total_quotes >= max_total_quotes:
                raise ValueError("total replay quote bound exceeded")
            total_quotes += 1
            quotes.append(Quote(token, epoch, x.received_ms, candidate.depth.buy_vwap,
                                candidate.depth.sell_vwap, continuation(m, rules) if m is not None else None))
        rank_info = None
        decision = None
        if (independent or ranking is not None or regime_rules is not None) and (
                m is not None and candidate.capital <= Decimal(str(config["capital_inr"]))
                and candidate.friction_points <= Decimal(str(s["max_friction"]))):
            decision = evaluate(candidate,m,rules)
        eligible = decision is not None and decision.eligible and permits(regime,c.option_type)
        if ranking is not None and eligible:
            ranking.observe(candidate,m,x.received_ms)
            rank_info = ranking.position(token,x.received_ms)
        if independent:
            # Opportunity onset is independent of open positions, risk halts,
            # execution outcomes and alternative capital budgets. One event per
            # continuous eligible episode avoids treating every tick as a trade.
            # Static experiment entry constraints remain unchanged.
            if episodes.observe(token,eligible) and (entry_cutoff is None or frame.received_unix_ms < entry_cutoff):
                if len(expected) >= max_signals:
                    raise ValueError("signal bound exceeded")
                plan = decision.hypothetical_plan
                p = Policy(c.lot_size, s["entry_delay_ms"], s["exit_delay_ms"],
                           s["horizon_ms"], s["max_gap_ms"], plan.entry,
                           Decimal(str(s["trail_distance"])), Decimal(str(s["adverse_points"])),
                           Decimal(str(s["round_trip_cost_inr"])), s.get("immediate_target", False),
                           trail, protect)
                snap = {"receipt_ms": x.received_ms, "epoch": epoch,
                        "opportunity_rank":rank_info,
                        "underlying_regime":regime.report() if regime is not None else None}
                expected[seq] = (token, snap, plan, p)
                seen.add(seq)
                paths[seq] = []
                active[token].append(seq)
            continue
        if seq in expected:
            paths[seq] = []
            # Missing or mismatching causal features are not silently approved.
            snap = expected[seq][1]
            keys = ("option_bid_change", "underlying_return", "option_velocity",
                    "acceleration", "spread")
            if regime_rules is not None and (not eligible or regime.report()!=snap["recorded_regime"]):
                continue
            if ranking is not None and (rank_info is None or rank_info != snap["recorded_rank"]):
                continue
            if (m is not None and all(getattr(m, k) == Decimal(snap[k]) for k in keys)
                    and m.volume_delta == snap["volume_delta"]):
                # Expose only a reproduced rank, never unverified event metadata.
                snap["opportunity_rank"] = rank_info
                active[token].append(seq)
    if seen != expected.keys():
        raise ValueError("missing originating signal frame")
    return tuple(Path(f"{run}:{seq}", day, plan, token, snap["epoch"],
                      snap["receipt_ms"], tuple(paths[seq]), p, snap.get("opportunity_rank"), seq)
                 for seq, (token, snap, plan, p) in sorted(expected.items()))


def journal_paths(journal, run, owner, account, *, all_opportunities=False, max_total_quotes=1_000_000):
    """Owner/account-scoped terminal run; no sampling or legacy admission inference."""
    with closing(journal.connect()) as db:
        db.execute("BEGIN")
        if journal.authorize(db, run, owner, account) != "CLOSED":
            raise ValueError("comparison requires a normally closed run")
        raw = db.execute("SELECT config FROM runs WHERE id=?", (run,)).fetchone()[0]
        config = json.loads(raw)
        if type(all_opportunities) is not bool:
            raise ValueError("invalid opportunity cohort mode")
        signals = None
        if not all_opportunities:
            events = db.execute("SELECT payload FROM events WHERE run=? ORDER BY rowid LIMIT 10001",
                                (run,)).fetchall()
            if len(events) > 10000:
                raise ValueError("event bound exceeded")
            signals = [e for (v,) in events if (e := json.loads(v)).get("kind") == "PAPER_SIGNAL"]
    markers = journal.replay_boundaries(run,owner,account)
    boundaries = tuple(sorted({seq for seq,_ in markers})) if markers is not None else ()
    def pages():
        after = 0
        while True:
            page = journal.replay_frames(run, owner, account, after_sequence=after, limit=1000)
            if not page:
                break
            yield from page
            after = page[-1][0].sequence
    return reconstruct(run, config, signals, pages(), boundaries=boundaries,
                       max_total_quotes=max_total_quotes)


def compare_runs(journal, runs, owner, account, scenarios, *, first_test_day, min_test_sessions):
    """Compare fixed policies on original signal cohorts, not a portfolio simulation."""
    runs = tuple(runs)
    if not 1 <= len(runs) <= 30 or len(set(runs)) != len(runs):
        raise ValueError("distinct bounded research runs required")
    paths = []
    experiment = None
    for run in runs:
        with closing(journal.connect()) as db:
            journal.authorize(db, run, owner, account)
            cfg = json.loads(db.execute("SELECT config FROM runs WHERE id=?", (run,)).fetchone()[0])
        experiment = require_same(experiment, cfg)
        paths.extend(journal_paths(journal, run, owner, account))
        if len(paths) > 3000:
            raise ValueError("comparison signal bound exceeded")
    return compare(paths, scenarios, first_test_day=first_test_day,
                   min_test_sessions=min_test_sessions)
