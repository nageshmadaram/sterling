"""APEX_V2_FIXED_TIME_1 research-only deterministic arithmetic.

No broker transport, account admission, quote ingestion or implicit cost schedule.
Callers must supply trusted completed-bin provenance, full-lot depth and a frozen
effective-dated fee model. This module does not grant entry permission.
"""
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_FLOOR
from statistics import median
from typing import Callable

POLICY_ID = "APEX_V2_FIXED_TIME_1"
BASELINE_ID = "APEX_MARGINAL_FRICTION_V1"
PREVIEW_ID = "APEX_C5_PREVIEW_V1"
OWNED_LEGACY_CONTRACT = "apex-c5-owned-mis-v1"
BIN_MS = 1000
HISTORY_BINS = 31
HORIZONS = (5, 10, 20)


def _amount(value):
    if not isinstance(value, D) or not value.is_finite():
        raise ValueError("FINITE_DECIMAL_REQUIRED")
    return value


def _floor(value, tick):
    return (value / tick).to_integral_value(rounding=ROUND_FLOOR) * tick


@dataclass(frozen=True)
class CompletedBin:
    boundary_ms: int  # monotonic, same epoch
    epoch: int
    contract_id: str
    quantity: int
    option_receipt_ms: int
    stock_receipt_ms: int
    option_exchange_ms: int
    stock_exchange_ms: int
    boundary_utc_ms: int
    option_source_id: str
    stock_source_id: str
    bid: D  # marginal full-quantity liquidation price
    ask: D  # marginal full-quantity entry price
    stock: D
    volume_units: int
    capture_continuous: bool
    volume_units_verified: bool

    def validate(self, option_tick, stock_tick):
        clocks = (self.boundary_ms, self.epoch, self.option_receipt_ms,
                  self.stock_receipt_ms, self.option_exchange_ms,
                  self.stock_exchange_ms, self.boundary_utc_ms)
        if any(type(x) is not int or x < 0 for x in clocks):
            raise ValueError("INVALID_CLOCK")
        if (self.boundary_ms % BIN_MS
                or not 0 <= self.boundary_ms-self.option_receipt_ms < BIN_MS
                or not 0 <= self.boundary_ms-self.stock_receipt_ms <= BIN_MS
                or not 0 <= self.option_receipt_ms-self.stock_receipt_ms <= BIN_MS
                or not 0 <= self.boundary_utc_ms-self.option_exchange_ms <= 5000
                or not 0 <= self.boundary_utc_ms-self.stock_exchange_ms <= 5000
                or self.stock_exchange_ms > self.option_exchange_ms):
            raise ValueError("STALE_OR_NONCAUSAL_BIN")
        if (not self.contract_id or not self.option_source_id or not self.stock_source_id
                or type(self.quantity) is not int or self.quantity <= 0
                or self.capture_continuous is not True):
            raise ValueError("MISSING_BIN_PROVENANCE")
        if (self.volume_units_verified is not True or type(self.volume_units) is not int
                or self.volume_units < 0):
            raise ValueError("UNKNOWN_VOLUME_UNITS")
        bid, ask, stock = map(_amount, (self.bid, self.ask, self.stock))
        if not 0 < bid < ask or stock <= 0 or bid % option_tick or ask % option_tick or stock % stock_tick:
            raise ValueError("INVALID_EXECUTABLE_PRICE")


@dataclass(frozen=True)
class Features:
    option_moves: tuple
    stock_returns: tuple
    stock_moves: tuple
    option_noise: D
    stock_noise: D
    volume_increment: int
    min_bid_30: D
    min_bid_20: D
    structure: D


def features(bins, *, side, option_tick, stock_tick, lot):
    """No interpolation or packet reuse; reject any incomplete 31-bin window."""
    option_tick, stock_tick = map(_amount, (option_tick, stock_tick))
    if min(option_tick, stock_tick) <= 0 or side not in ("CE", "PE") or type(lot) is not int or lot <= 0:
        raise ValueError("INVALID_CONTRACT")
    bins = tuple(bins)
    if len(bins) != HISTORY_BINS:
        raise ValueError("WARMING")
    if not all(isinstance(b, CompletedBin) for b in bins):
        raise ValueError("INVALID_BIN")
    first = bins[0]
    ids = set()
    for i, b in enumerate(bins):
        b.validate(option_tick, stock_tick)
        if (b.boundary_ms != first.boundary_ms + i*BIN_MS or b.epoch != first.epoch
                or b.contract_id != first.contract_id or b.quantity != lot
                or b.option_source_id in ids
                or (i and (b.boundary_utc_ms < bins[i-1].boundary_utc_ms
                           or b.option_receipt_ms <= bins[i-1].option_receipt_ms
                           or b.volume_units < bins[i-1].volume_units))):
            raise ValueError("DISCONTINUOUS_HISTORY")
        ids.add(b.option_source_id)
    k = bins[-1]
    d = D(1 if side == "CE" else -1)
    nopt = median(abs(b.bid-a.bid) for a,b in zip(bins,bins[1:]))
    nstock = median(abs(b.stock-a.stock) for a,b in zip(bins,bins[1:]))
    recent = bins[-21:]
    buffer = max(nstock, stock_tick)
    structure = (min(b.stock for b in recent)-buffer if side=="CE"
                 else max(b.stock for b in recent)+buffer)
    return Features(
        tuple(k.bid-bins[-1-h].bid for h in HORIZONS),
        tuple(d*(k.stock/bins[-1-h].stock-D(1)) for h in HORIZONS),
        tuple(d*(k.stock-bins[-1-h].stock) for h in HORIZONS),
        nopt, nstock, k.volume_units-bins[-6].volume_units,
        min(b.bid for b in bins), min(b.bid for b in recent), structure)


@dataclass(frozen=True)
class CostScenario:
    version: str
    fees: Callable[[D, D, int], D]
    hurdle_reserve: D  # INR, not premium points
    stop_reserve: D
    target_reserve: D
    zero_reserve: D

    def __post_init__(self):
        if not self.version or not callable(self.fees):
            raise ValueError("UNKNOWN_COST_PROFILE")
        for value in (self.hurdle_reserve, self.stop_reserve, self.target_reserve, self.zero_reserve):
            if _amount(value) < 0:
                raise ValueError("INVALID_COST_RESERVE")

    def charge(self, entry, exit, qty):
        result = _amount(self.fees(entry, exit, qty))
        if result < 0:
            raise ValueError("INVALID_FEES")
        return result


@dataclass(frozen=True)
class ResearchPlan:
    policy_id: str
    cost_version: str
    quantity: int
    entry: D
    bid: D
    stop: D
    target: D
    structure: D
    friction: D
    distance: D
    planned_loss: D
    premium_zero_loss: D
    target_net: D
    motion_cost: D
    motion_risk: D
    failed_gates: tuple


def plan(bins, *, side, option_tick, stock_tick, lot, costs, max_target_price):
    """Return a frozen research plan and all computable market-gate failures.

    Target search is deliberately exhaustive over valid ticks, including
    nonlinear fee rounding. A bounded search refuses instead of guessing.
    max_target_price is a supplied venue limit, not a fabricated constant.
    """
    bins = tuple(bins)
    f = features(bins, side=side, option_tick=option_tick, stock_tick=stock_tick, lot=lot)
    if not isinstance(costs, CostScenario):
        raise ValueError("UNKNOWN_COST_PROFILE")
    limit = _amount(max_target_price)
    k = bins[-1]
    e, b, tick, q = k.ask, k.bid, option_tick, lot
    flat_fees = costs.charge(e, e, q)
    friction = e-b+(flat_fees+costs.hurdle_reserve)/q+tick
    raw = max(4*tick, 2*friction, 3*f.option_noise, e-f.min_bid_30+2*tick)
    stop = _floor(e-raw, tick)
    if not 0 < stop < b < e:
        raise ValueError("NO_VALID_INITIAL_STOP")
    distance = e-stop
    loss = q*distance+costs.charge(e, stop, q)+costs.stop_reserve
    zero_loss = q*e+costs.charge(e, D(0), q)+costs.zero_reserve
    target = e+tick
    net = None
    for _ in range(100_000):
        if target > limit:
            break
        reward = q*(target-e)-costs.charge(e, target, q)-costs.target_reserve
        if reward >= D("1.5")*loss:
            net = reward
            break
        target += tick
    if net is None:
        raise ValueError("TARGET_NOT_FEASIBLE")
    move = median(f.option_moves)
    motion_cost, motion_risk = move/friction, move/(loss/q)
    failed = []
    if f.option_moves[0] <= 0 or f.option_moves[1] <= 0 or motion_cost < D("1.5"):
        failed.append("OPTION_MOMENTUM")
    if (f.stock_returns[0] <= 0 or f.stock_returns[1] <= 0
            or median(f.stock_returns) < D(".0001") or median(f.stock_moves) < 2*stock_tick):
        failed.append("STOCK_CONFIRMATION")
    if f.volume_increment <= 0:
        failed.append("NO_VOLUME_INCREMENT")
    if motion_risk < D(".5"):
        failed.append("MOTION_TO_RISK")
    if b-f.min_bid_20 > 2*distance:
        failed.append("STRETCH_LIMIT")
    if f.structure <= 0 or (side=="CE" and k.stock <= f.structure) or (side=="PE" and k.stock >= f.structure):
        failed.append("INVALID_STOCK_STRUCTURE")
    return ResearchPlan(POLICY_ID, costs.version, q, e, b, stop, target, f.structure,
                        friction, distance, loss, zero_loss, net, motion_cost,
                        motion_risk, tuple(failed))
