"""GTI-Approx default-rule index replay. Research only; no broker or order calls.

Input: complete, ordered, confirmed 5-minute NIFTY spot OHLC with aligned
NIFTY futures volume. Index levels are not option prices or executable fills.
This independent port covers default settings, not proprietary GTI.
"""
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from math import floor, isfinite
from statistics import mean
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
ZONE_NAMES = ("daily_supply", "daily_demand", "weekly_supply", "weekly_demand")


@dataclass(frozen=True)
class Bar:
    time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


def profile(bars, rows):
    """Typical-price histogram; lowest POC on tie, skip empty value-area bins."""
    prices = [(b.high + b.low + b.close) / 3 for b in bars]
    lo, hi = min(prices), max(prices)
    step = max((hi - lo) / rows, .05)
    bins = [0.] * (floor((hi - lo) / step) + 1)
    weighted = sum(b.volume for b in bars) > 0
    for p, b in zip(prices, bars):
        bins[min(len(bins)-1, floor((p-lo)/step))] += b.volume if weighted else 1
    peak = bins.index(max(bins))
    left = right = peak
    total = bins[peak]
    while total < .7 * sum(bins):
        l = next((i for i in range(left-1, -1, -1) if bins[i] > 0), -1)
        r = next((i for i in range(right+1, len(bins)) if bins[i] > 0), len(bins))
        lv = bins[l] if l >= 0 else -1
        rv = bins[r] if r < len(bins) else -1
        if lv == rv == -1:
            break
        if lv >= rv:
            left = l
            total += lv
        if rv >= lv:
            right = r
            total += rv
    return (lo+(peak+.5)*step, lo+left*step, lo+(right+1)*step)


def _minute(b):
    return b.time.hour * 60 + b.time.minute


def _day(b):
    return b.time.date()


def _validate(bars, interval, as_of):
    if interval not in (3, 5) or as_of.tzinfo is None:
        raise ValueError("3m/5m and timezone-aware as_of required")
    previous = None
    days = {}
    for b in bars:
        if b.time.tzinfo is None or b.time.utcoffset() != timedelta(hours=5, minutes=30):
            raise ValueError("timestamps must use IST")
        if previous is not None and b.time <= previous:
            raise ValueError("duplicate or unordered candles")
        if b.time + timedelta(minutes=interval) > as_of:
            raise ValueError("unconfirmed candle")
        if not all(isfinite(v) for v in (b.open,b.high,b.low,b.close,b.volume)):
            raise ValueError("nonfinite data")
        if not (0 < b.low <= min(b.open,b.close) <= max(b.open,b.close) <= b.high and b.volume >= 0):
            raise ValueError("invalid OHLCV")
        m = _minute(b)
        if not 555 <= m < 930 or (m-555)%interval or b.time.second or b.time.microsecond:
            raise ValueError("off-grid candle")
        days.setdefault(_day(b), []).append(b)
        previous = b.time
    for i, day in enumerate(days.values()):
        minutes = [_minute(b) for b in day]
        if minutes != list(range(555, minutes[-1]+1, interval)):
            raise ValueError("missing intraday candles")
        end = day[-1].time.replace(hour=15, minute=30)
        if (i < len(days)-1 or as_of >= end) and minutes[-1]+interval != 930:
            raise ValueError("incomplete prior session")
    return days


def _target(side, entry, stop, zones, pocs, atr):
    risk = abs(entry-stop)
    edges = [z[0] if side == 1 else z[1] for i,z in enumerate(zones)
             if z is not None and i%2 == (0 if side == 1 else 1)]
    distances = [(p-entry)*side for p in edges+list(pocs)]
    valid = [d for d in distances if d > max(.05,.05*risk) and d <= 2*atr]
    nearest = min(valid, default=None)
    if nearest is not None and 1 <= nearest/risk <= 3:
        return entry+side*nearest, "zone"
    return entry+side*1.7*risk, "RR"


def index_exit(b, side, stop, target):
    """Opening gaps precede intrabar ambiguity; otherwise ambiguous bars stop first."""
    through_s=(b.open-stop)*side<=0
    through_t=(b.open-target)*side>=0
    if through_s:
        return "SL", b.open
    if through_t:
        return "TP", b.open
    hit_s=b.low<=stop if side==1 else b.high>=stop
    hit_t=b.high>=target if side==1 else b.low<=target
    if hit_s:
        return "SL", stop
    if hit_t:
        return "TP", target
    return None, None


def replay(bars, *, interval, as_of):
    """Default compression, bias, A-close, B-3attack, capped stop and exits.

    Whole input is validated before replay. Callers must also verify exchange
    calendar coverage and futures contract roll/provenance externally.
    Returns directional research candidates; never authorizes trading.
    """
    days = _validate(bars, interval, as_of)
    prior = None
    week = []
    week_id = None
    week_seen = False
    wp = None
    tr = []
    previous_close = None
    count = 0
    volumes = []
    sessions = []
    for date, day in days.items():
        iso = date.isocalendar()
        key = (iso.year, iso.week)
        if week_id is not None and key != week_id:
            wp = profile(week,50) if week_seen else None
            week = []
            week_seen = True
        week_id = key
        dp = profile(prior,30) if prior else None
        atr = None
        if prior:
            hi,lo = max(b.high for b in prior),min(b.low for b in prior)
            rng = hi-lo
            tr.append(max(rng,abs(hi-previous_close),abs(lo-previous_close)) if previous_close is not None else rng)
            atr = mean(tr[-14:]) if len(tr)>=14 else None
            previous_close = prior[-1].close
            count = count+1 if atr is not None and rng < .8*atr else 0
        zones = []
        for p in (dp,wp):
            zones.extend([(p[2]-15,p[2]+15),(p[1]-15,p[1]+15)] if p else [None,None])
        supplies = [z[0] for i,z in enumerate(zones) if z and i%2==0]
        demands = [z[1] for i,z in enumerate(zones) if z and i%2==1]
        supply = bool(supplies and previous_close is not None and previous_close >= min(supplies))
        demand = bool(demands and previous_close is not None and previous_close <= max(demands))
        bias = int(demand and not supply)-int(supply and not demand)
        used = set()
        attacks = [dict(n=0, extreme=None, ref=None, at=0) for _ in zones]
        ref = None
        ref_zone = None
        skipped = 0
        trades = []
        active = None
        for i,b in enumerate(day):
            highvol = len(volumes)>=20 and b.volume > 1.5*mean(volumes[-20:])
            volumes.append(b.volume)
            if ref is None:
                if abs(b.open-b.high)<=.05 or abs(b.open-b.low)<=.05:
                    skipped += 1
                else:
                    ref = (i,b.high,b.low)
                    ref_zone = next((j for j,z in enumerate(zones) if z and b.high>=z[0] and b.low<=z[1]),None)
                    if ref_zone is None:
                        ref_zone = next((j for j,z in enumerate(zones) if z and z[0]<=day[0].open<=z[1]),None)
            a = None
            allowed = lambda side: bias==0 or bias==side
            if ref and i>ref[0] and ref_zone is not None and ref_zone not in used:
                side = 1 if b.close>ref[1] else -1 if b.close<ref[2] else 0
                if side and allowed(side):
                    a = (side,ref_zone,ref[2] if side==1 else ref[1],"A-close")
            candidate = None
            for j,z in enumerate(zones):
                if z is None:
                    continue
                s = attacks[j]
                dem = j%2==1
                side = 1 if dem else -1
                touch = b.low<=z[1] and b.high>=z[0]
                attack = touch and highvol and (b.close<b.open if dem else b.close>b.open)
                broken = b.close<z[0]-15 if dem else b.close>z[1]+15
                left = b.close>z[1]+15 if dem else b.close<z[0]-15
                if 0<=s["n"]<3:
                    if attack:
                        extreme = b.low if dem else b.high
                        s["extreme"] = extreme if s["n"]==0 else (min(s["extreme"],extreme) if dem else max(s["extreme"],extreme))
                        s["n"]+=1
                        if s["n"]==3:
                            s["ref"]=b.high if dem else b.low
                            s["at"]=i
                    elif left:
                        s["n"]=0
                    if broken:
                        s["n"]=-1
                elif s["n"]==3:
                    confirm = b.close>b.open and b.close>s["ref"] if dem else b.close<b.open and b.close<s["ref"]
                    # Source checks confirmation BEFORE timeout/cancellation.
                    if confirm:
                        if candidate is None:
                            candidate=(side,j,s["extreme"],"B-3attack")
                        s["n"]=-1
                    elif attack or broken or i-s["at"]>6:
                        s["n"]=-1
            if count and _minute(b)<=675 and active is None and len(trades)<2:
                chosen=a
                if chosen is None and candidate and candidate[1] not in used and allowed(candidate[0]):
                    chosen=candidate
                if chosen:
                    side,j,stop,kind=chosen
                    used.add(j)  # source consumes zone even when stop rejected
                    risk=(b.close-stop)*side
                    if risk>=.05:
                        stop=b.close-side*min(risk,90)
                        target,target_kind=_target(side,b.close,stop,zones,[p[0] for p in (dp,wp) if p],atr)
                        active=dict(signal=kind,side="CE" if side==1 else "PE",zone=ZONE_NAMES[j],
                                    entry=b.close,stop=stop,target=target,target_kind=target_kind,
                                    index_risk=abs(b.close-stop),signal_at=(b.time+timedelta(minutes=interval)).isoformat(),
                                    bar_open=b.time.isoformat(),status="OPEN",actionable=False,
                                    entry_i=i,direction=side)
                        trades.append(active)
            if active and i>active["entry_i"]:
                side=active["direction"]
                stop,target=active["stop"],active["target"]
                reason,price=index_exit(b,side,stop,target)
                if reason is None and _minute(b)>=915:
                    reason,price="TIME",b.close
                elif reason is None and _minute(b)+interval>=930:
                    reason,price="EOD",b.close
                if reason:
                    active.update(status="CLOSED",exit_reason=reason,exit_price=price,
                                  exit_bar=b.time.isoformat(),index_r=(price-active["entry"])*side/active["index_risk"])
                    active=None
        for trade in trades:
            trade.pop("entry_i")
            trade.pop("direction")
        sessions.append(dict(date=str(date),atr=atr,compression_count=count,
                             fake_breakout_risk=count>=4,bias=bias,zones=dict(zip(ZONE_NAMES,zones)),
                             daily_profile=dp,weekly_profile=wp,reference=ref,reference_zone=ref_zone,
                             skipped=skipped,signals=trades,no_trade=not bool(count)))
        week.extend(day)
        prior=day
    return dict(strategy="gti_approx",research_only=True,live_execution=False,
                option_economics_verified=False,interval=interval,sessions=sessions)
