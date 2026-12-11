"""Research-only StepUp Next selection over causal, observed context.

No market data generation, execution, signal creation or price interpolation.
The caller supplies a dated universe, sector membership, synchronized return
observations and the existing signal engine's candidates. Parameters must be
frozen before replay. Scores are hypotheses, not probabilities or forecasts.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from statistics import median


def finite(v):
    return type(v) in (int, float) and isfinite(v)


@dataclass(frozen=True)
class Observation:
    start_ms: int
    end_ms: int
    received_ms: int
    start_price: float
    end_price: float

    def observed_return(self, start_ms, end_ms, as_of_ms, max_age_ms=0):
        if (type(self.start_ms) is not int or type(self.end_ms) is not int
                or type(self.received_ms) is not int
                or not 0 <= start_ms - self.start_ms <= max_age_ms
                or not 0 <= end_ms - self.end_ms <= max_age_ms
                or not self.start_ms < self.end_ms <= self.received_ms <= as_of_ms
                or not finite(self.start_price) or not finite(self.end_price)
                or min(self.start_price, self.end_price) <= 0):
            return None
        value = self.end_price / self.start_price - 1
        return value if isfinite(value) else None


@dataclass(frozen=True)
class Config:
    min_market_coverage: float
    min_sector_coverage: float
    min_sector_peers: int
    deadband: float
    breadth_threshold: float
    min_index_coverage: float
    min_relative_strength: float
    max_observation_age_ms: int = 0

    def __post_init__(self):
        if (not all(finite(v) and 0 < v <= 1 for v in
                    (self.min_market_coverage, self.min_sector_coverage, self.min_index_coverage))
                or type(self.min_sector_peers) is not int or self.min_sector_peers < 1
                or not finite(self.deadband) or self.deadband < 0
                or not finite(self.breadth_threshold) or not .5 < self.breadth_threshold <= 1
                or not finite(self.min_relative_strength) or self.min_relative_strength < 0
                or type(self.max_observation_age_ms) is not int or self.max_observation_age_ms < 0):
            raise ValueError("invalid frozen ranking configuration")


def direction(value, deadband):
    if value is None:
        return None
    return 1 if value > deadband else -1 if value < -deadband else 0


def group_context(values, members, coverage, cfg):
    n = len(members)
    seen = [values[s] for s in members if s in values]
    if not n or len(seen) / n < coverage:
        return None
    up = sum(r > cfg.deadband for r in seen) / n
    down = sum(r < -cfg.deadband for r in seen) / n
    center = median(seen)
    sign = 1 if up >= cfg.breadth_threshold and center > cfg.deadband else -1 if down >= cfg.breadth_threshold and center < -cfg.deadband else 0
    return {"direction": sign, "median_return": center, "coverage": len(seen) / n,
            "advancing_fraction": up, "declining_fraction": down}


def qualify(*, universe, sector_by_symbol, index_symbols, observations, candidates,
            start_ms, end_ms, as_of_ms, cfg, policy="adaptive", mode="unified", limit=5):
    """Return ranked candidates plus explicit rejection reasons.

    Each candidate is an existing signal with symbol, side, received_ms,
    expires_ms, reward_risk, and execution_eligible (validated by the caller).
    Observation query windows are identical. Actual observed endpoint times may
    precede those boundaries by at most the frozen freshness limit; no prices
    are interpolated and no observation received after as_of_ms is consumed.
    Universe contains stock names only; index_symbols is independently dated.
    Sectoral mode returns up to limit per sector; Unified up to limit overall.
    No claim of execution eligibility is independently established by this module.
    """
    if policy not in {"unfiltered", "majority", "market", "sector", "stock", "strict", "adaptive"} or mode not in {"unified", "sectoral"}:
        raise ValueError("unknown selection policy")
    if type(limit) is not int or limit < 1 or not all(type(v) is int for v in (start_ms,end_ms,as_of_ms)) or not start_ms < end_ms <= as_of_ms:
        raise ValueError("invalid decision clock or limit")
    universe, index_symbols = tuple(universe), tuple(index_symbols)
    stocks, indices = set(universe), set(index_symbols)
    if (not stocks or not indices or stocks & indices or len(stocks) != len(universe)
            or len(indices) != len(index_symbols) or set(sector_by_symbol) != stocks
            or any(not isinstance(v, str) or not v for v in sector_by_symbol.values())):
        raise ValueError("dated stock, index and sector memberships required")
    returns = {}
    for symbol in stocks | indices:
        obs = observations.get(symbol)
        if isinstance(obs, Observation):
            value = obs.observed_return(start_ms,end_ms,as_of_ms,cfg.max_observation_age_ms)
            if value is not None:
                returns[symbol] = value
    breadth = group_context(returns, stocks, cfg.min_market_coverage, cfg)
    index_context = group_context(returns, indices, cfg.min_index_coverage, cfg)
    bd = breadth["direction"] if breadth is not None else None
    ix = index_context["direction"] if index_context is not None else None
    if bd is None or ix is None:
        regime, market = "UNKNOWN", None
    elif bd == ix and bd:
        regime, market = "TRENDING", bd
    elif bd == ix == 0:
        regime, market = "SIDEWAYS_OR_MIXED", 0
    else:
        regime, market = "DIVERGENT", 0
    groups = {}
    for symbol, sector in sector_by_symbol.items():
        groups.setdefault(sector, set()).add(symbol)
    output, rejected = [], []
    seen = set()
    for row in candidates:
        sym, side = row.get("symbol"), row.get("side")
        key = (sym, side)
        def reject(reason):
            rejected.append({"symbol":sym,"side":side,"reason":reason})
        if sym not in stocks | indices or side not in ("CE","PE"):
            reject("unknown_instrument_or_side"); continue
        if key in seen:
            raise ValueError("duplicate candidate in decision snapshot")
        seen.add(key)
        received, expires, rr = row.get("received_ms"), row.get("expires_ms"), row.get("reward_risk")
        if (type(received) is not int or type(expires) is not int
                or not received <= as_of_ms < expires or not finite(rr) or rr <= 0
                or row.get("execution_eligible") is not True):
            reject("stale_or_unexecutable_signal"); continue
        sign = 1 if side == "CE" else -1
        own = returns.get(sym)
        own_dir = direction(own, cfg.deadband)
        sector = sector_by_symbol.get(sym)
        peers = groups.get(sector,set()) - {sym}
        sc = group_context(returns, peers, cfg.min_sector_coverage, cfg) if len(peers) >= cfg.min_sector_peers else None
        sd = sc["direction"] if sc is not None else None
        benchmark = sc["median_return"] if sc is not None else (breadth["median_return"] if sym in indices and breadth is not None else None)
        relative = sign*(own-benchmark) if own is not None and benchmark is not None else None
        if mode == "sectoral" and (sector is None or sd != sign):
            reject("sector_not_directionally_qualified"); continue
        checks = {"unfiltered": True, "majority": bd == sign, "market": market == sign,
                  "sector": sd == sign, "stock": own_dir == sign,
                  "strict": own_dir == sign and market == sign and (sym in indices or sd == sign)}
        if policy == "adaptive":
            if regime == "UNKNOWN" or own_dir is None or (sym in stocks and sd is None):
                reject("insufficient_context_coverage"); continue
            if own_dir != sign:
                reject("underlying_not_aligned"); continue
            # Do not hide an opposing broad-market leg inside a divergent regime.
            market_conflict = bd == -sign or ix == -sign
            conflicts = int(market_conflict) + int(sd == -sign)
            # Explicit research hypothesis: one conflict may qualify if
            # independent relative strength passes the frozen threshold.
            if conflicts == 2 or (conflicts and (relative is None or relative < cfg.min_relative_strength)):
                reject("opposing_context"); continue
        elif not checks[policy]:
            reject("policy_alignment"); continue
        alignment = int(market == sign) + int(sd == sign)
        # Lexicographic ranking avoids arbitrary mixing of incompatible units.
        # Baselines share reward/risk ranking only.
        strength = relative if relative is not None else float('-inf')
        # Regime-specific ranking is a frozen hypothesis. No calibrated weights.
        if policy != 'adaptive':
            rank = (rr, 0, 0)
        elif regime == 'TRENDING':
            rank = (alignment, rr, strength)
        elif regime == 'DIVERGENT':
            rank = (int(sd == sign), strength, rr)
        else:
            rank = (strength, rr, alignment)
        output.append((rank, {**row,"sector":sector,"market_regime":regime,
                             "market_direction":market,"sector_direction":sd,
                             "stock_direction":own_dir,"relative_strength":relative,
                             "directional_alignment":alignment}))
    output.sort(key=lambda item: (-item[0][0],-item[0][1],-item[0][2],item[1]["symbol"],item[1]["side"]))
    ranked, counts = [], {}
    for _, row in output:
        group = row["sector"] if mode == "sectoral" else "unified"
        if counts.get(group,0) >= limit:
            rejected.append({"symbol":row["symbol"],"side":row["side"],"reason":"ranking_capacity"})
            continue
        counts[group] = counts.get(group,0)+1
        ranked.append(row)
    return {"policy":policy,"mode":mode,"as_of_ms":as_of_ms,"regime":regime,
            "market":breadth,"index_context":index_context,"ranked":ranked,
            "rejected":rejected,"live_execution":False,"promotion_eligible":False}
