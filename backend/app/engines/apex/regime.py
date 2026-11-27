"""Causal, contract-sampled underlying regime filter; not a market forecast."""
from dataclasses import dataclass
from decimal import Decimal

from . import _positive


@dataclass(frozen=True)
class RegimeRules:
    window: int
    min_span_ms: int
    max_span_ms: int
    min_return: Decimal
    min_efficiency: Decimal
    max_travel: Decimal

    def __post_init__(self):
        if type(self.window) is not int or not 3 <= self.window <= 64:
            raise ValueError("invalid regime window")
        if (type(self.min_span_ms) is not int or type(self.max_span_ms) is not int
                or not 0 < self.min_span_ms <= self.max_span_ms <= 60000):
            raise ValueError("invalid regime span")
        for value in (self.min_return,self.min_efficiency,self.max_travel):
            _positive(value)
        if not 0 < self.min_efficiency <= 1 or self.min_return > self.max_travel:
            raise ValueError("invalid regime thresholds")


def parse_regime(raw):
    if raw is None:
        return None
    if not isinstance(raw,dict) or set(raw)!={"window","min_span_ms","max_span_ms",
                                             "min_return","min_efficiency","max_travel"}:
        raise ValueError("invalid regime configuration")
    row = dict(raw)
    for k in ("min_return","min_efficiency","max_travel"):
        try:
            row[k] = Decimal(str(row[k]))
        except ArithmeticError as exc:
            raise ValueError("invalid regime threshold") from exc
    return RegimeRules(**row)


@dataclass(frozen=True)
class Regime:
    state: str
    net_return: Decimal | None = None
    travel: Decimal | None = None
    efficiency: Decimal | None = None
    span_ms: int | None = None

    def report(self):
        return {"state":self.state,"span_ms":self.span_ms,
                **{k:str(getattr(self,k)) if getattr(self,k) is not None else None
                   for k in ("net_return","travel","efficiency")}}


def classify(rows,rules,*,now_ms,max_age_ms,max_gap_ms):
    if not isinstance(rules,RegimeRules):
        raise ValueError("regime rules required")
    unknown = Regime("UNAVAILABLE")
    rows = tuple(rows)[-rules.window:]
    if len(rows)!=rules.window:
        return unknown
    if any(type(v) is not int or v<0 for v in (now_ms,max_age_ms,max_gap_ms)):
        raise ValueError("invalid regime clocks")
    first,last = rows[0],rows[-1]
    span = last.received_ms-first.received_ms
    if (not rules.min_span_ms<=span<=rules.max_span_ms
            or not 0<=now_ms-last.received_ms<=max_age_ms):
        return unknown
    for i,row in enumerate(rows):
        if (type(row.received_ms) is not int or row.received_ms<0
                or (row.instrument_id,row.epoch)!=(first.instrument_id,first.epoch)
                or (i and not 0<row.received_ms-rows[i-1].received_ms<=max_gap_ms)):
            return unknown
        _positive(row.underlying_price)
    prices = [r.underlying_price for r in rows]
    net = (prices[-1]-prices[0])/prices[0]
    distance = sum((abs(b-a) for a,b in zip(prices,prices[1:])),Decimal(0))
    travel = distance/prices[0]
    efficiency = abs(prices[-1]-prices[0])/distance if distance else Decimal(0)
    if travel>rules.max_travel:
        state = "VOLATILE"
    elif abs(net)<rules.min_return or efficiency<rules.min_efficiency:
        state = "RANGE"
    else:
        state = "UPTREND" if net>0 else "DOWNTREND"
    return Regime(state,net,travel,efficiency,span)


def permits(regime,side):
    return (regime is None or (side=="CE" and regime.state=="UPTREND")
            or (side=="PE" and regime.state=="DOWNTREND"))
