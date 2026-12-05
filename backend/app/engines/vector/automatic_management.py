"""Automatic lifecycle evidence from the same authoritative bar buffers.

Expansion thresholds and the choice of MA are explicit research parameters.
No broker position, option fill, or intrabar trade tape is inferred. The
managed journal applies live paired books and calendar deadlines separately.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
from . import _aware,_positive
from .structure import valid_series,pivots
from .entry_features import moving_average
from .lifecycle import Expansion
from .position_management import Evidence


@dataclass(frozen=True)
class Policy:
    revision:str
    max_bar_age_seconds:float
    strong_expansion_pct:float
    pivot_radius:int
    intraday_ma_period:int
    exponential:bool


class Provider:
    def __init__(self,buffers,policy:Policy):
        if (not isinstance(policy,Policy) or not policy.revision
                or not _positive(policy.max_bar_age_seconds)
                or not _positive(policy.strong_expansion_pct)
                or type(policy.pivot_radius) is not int or not 1<=policy.pivot_radius<=32
                or type(policy.intraday_ma_period) is not int
                or policy.intraday_ma_period not in (20,50)
                or type(policy.exponential) is not bool):
            raise ValueError("reviewed management evidence policy required")
        self.buffers=dict(buffers)
        self.policy=policy

    def __call__(self,sid,entry,now):
        p=self.policy
        def make(pivot=None,strength=None,expansion=Expansion.UNKNOWN,trail=None):
            return Evidence(now,None,None,False,None,pivot,strength,expansion,
                            False,False,1,trail,trail is not None,expansion is Expansion.STRONG)
        if not _aware(now):
            raise ValueError("management clock unavailable")
        b=self.buffers.get(entry.underlying_token)
        if (b is None or b.binding.symbol!=entry.underlying
                or b.binding.asset!=entry.asset or not _positive(entry.trigger_level)):
            return make()
        s=b.series()
        if s is None or not valid_series(s) or s.as_of>now:
            return make()
        market_end=s.bars[-1].bar.start+s.interval
        if (now-market_end).total_seconds()>p.max_bar_age_seconds:
            return make()
        entered=datetime.fromtimestamp(entry.timestamp_ms/1000,timezone.utc)
        # The entry bar may have closed before admission. Only completed
        # post-entry observations can classify subsequent price action.
        post=tuple(r for r in s.bars if r.bar.start>=entered)
        if not post:
            return make()
        sign=1 if entry.side=="CE" else -1
        close=post[-1].bar.close
        gain=100*sign*(close-entry.trigger_level)/entry.trigger_level
        extreme=max(sign*(r.bar.high if sign==1 else r.bar.low) for r in post)
        max_gain=100*(extreme-sign*entry.trigger_level)/entry.trigger_level
        expansion=Expansion.STRONG if gain>=p.strong_expansion_pct else (
            Expansion.WEAK if max_gain>0 else Expansion.NONE)
        # A normal retest after prior expansion is not automatically a failed
        # pivot. The live structural invalidation still has priority.
        pivot_lost=(gain<=0 and max_gain<p.strong_expansion_pct)
        trail=None
        if entry.horizon=="INTRADAY" and s.interval in (timedelta(minutes=1),timedelta(minutes=3)):
            ma=moving_average(s,p.intraday_ma_period,exponential=p.exponential)
            if expansion is Expansion.STRONG and _positive(ma) and sign*(close-ma)>0:
                trail=ma
        elif entry.horizon in ("BURST","SWING","BTST"):
            kind="LOW" if sign==1 else "HIGH"
            levels=[x.price for x in pivots(s,p.pivot_radius)
                    if x.kind==kind and s.bars[x.index].bar.start>=entered
                    and sign*(x.price-entry.underlying_stop)>0
                    and sign*(close-x.price)>0]
            if levels:
                trail=max(levels) if sign==1 else min(levels)
        strength=expansion is Expansion.STRONG and trail is not None
        return make(pivot_lost,strength,expansion,trail)
