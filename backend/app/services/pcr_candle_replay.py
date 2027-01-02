"""Preliminary minute screens only. Never infer spread, available size or fills."""
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_DOWN, ROUND_UP

from app.services.historical_replay import candle_crossing


def simulate(mode, times, contracts, bars, plan=None):
    legs = [bars[c["instrument_token"]] for c in contracts]
    prices = [sum(leg[t][4] for leg in legs) for t in times]
    entry = prices[-1]
    close = times[-1] + timedelta(minutes=1)
    tick = max(c.get("tick_size") or 0 for c in contracts)
    result = dict(mode=mode, close=close.isoformat(), entry=entry,
                  symbol=" + ".join(c["tradingsymbol"] for c in contracts))
    risk = abs(entry-prices[-2]) if mode == "Scalp" else max(prices)-min(prices)
    if not 0 < risk < entry or tick <= 0:
        return dict(result, status="levels_unavailable")

    def align(value, direction):
        step = Decimal(str(tick))
        return float((Decimal(str(round(value, 9))) / step).to_integral_value(rounding=direction)*step)

    stop = align(entry-risk, ROUND_DOWN)
    if stop <= 0:
        return dict(result, status="levels_unavailable")
    target = align(entry+2*(entry-stop), ROUND_UP)
    start, end = close, close.replace(hour=15, minute=30)
    if mode == "BTST":
        start, end = (datetime.fromtimestamp(plan[k]/1000, close.tzinfo)
                      for k in ("exit_start_ms", "exit_cutoff_ms"))
    elif mode == "Scalp":
        end = start + timedelta(seconds=5)
    elif mode in ("Expiry", "Dual"):
        end = end.replace(minute=25)
    outcome = (candle_crossing(legs, start, end, stop, target)
               if start < end else dict(status="outside_window"))
    return dict(result, stop=stop, target=target, **outcome)


def screen_window(times, spot, chain, bars, result, index, expires):
    """Use only observations through the close. Missing book gates remain unverified."""
    a, b, c = times
    pair = chain[result["strike"]]
    def prices(side):
        series = bars[pair[side]["instrument_token"]]
        return [series[t][4] for t in times]
    if expires:
        if not index or a.hour*60+a.minute < 750 or c.hour*60+c.minute+1 >= 915:
            return
        move = result["spot_returns_bps"][-1]
        side = "call" if move >= 1 else "put" if move <= -1 else None
        if side and directional_gate(times, spot, chain, bars, side, result) and prices(side)[2] > prices(side)[1]:
            yield simulate("Expiry", times, [pair[side]], bars)
        if sum(prices(s)[2] for s in pair) > sum(prices(s)[1] for s in pair):
            yield simulate("Dual", times, [pair["call"], pair["put"]], bars)
        return
    if result["challenger_candidate"]:
        yield simulate("Intraday", times, [pair[result["side"]]], bars)
    if not index:
        x, y, z = (spot[t][4] for t in times)
        side = "call" if x < y < z else "put" if x > y > z else None
        if side:
            p, q, r = prices(side)
            if 0 < q-p <= r-q and (r-q)/60 >= .05:
                yield simulate("Scalp", times, [pair[side]], bars)

def directional_gate(times, spot, chain, bars, side, result):
    """Mirror the expiry wall failure and OI filters available from complete bars."""
    _, b, c = times
    sign = 1 if side == "call" else -1
    for key in ("addition_imbalance", "reduction_imbalance"):
        if result[key] is None or sign*result[key] < .1:
            return False
    strikes = sorted(chain, key=lambda k:(abs(k-spot[times[0]][4]), k))[:5]
    series = {k:bars[chain[k][side]["instrument_token"]] for k in strikes}
    peak = max(leg[b][6] for leg in series.values())
    return peak > 0 and any(
        leg[b][6] == peak and (peak-leg[c][6])/peak >= .1
        and (spot[b][4] <= k < spot[c][4] if sign == 1 else spot[c][4] < k <= spot[b][4])
        for k, leg in series.items())
