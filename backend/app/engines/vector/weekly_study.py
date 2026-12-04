"""S11 historical weekly breakout study; retrospective evidence, not replay.

Thresholds are explicitly experimental. All reported evidence is known at
the current study time; historical occurrence dates are never fabricated
provider-arrival timestamps. A failed or unresolved case is not discarded
to improve the stock's classification.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from math import fsum
from . import _positive,_aware
from .structure import Series,GeometryPolicy,detect_base,valid_series,_policy_ok
from .context import Nature

WEEK=timedelta(days=7)


@dataclass(frozen=True)
class StudyPolicy:
    revision:str
    base_weeks:int
    follow_weeks:int
    min_episodes:int
    min_continuation_pct:float
    revisit_tolerance_pct:float
    pause_range_pct:float


@dataclass(frozen=True)
class Episode:
    market_week:datetime
    outcome_week:datetime
    pivot:float
    max_gain_pct:float
    min_close_pct:float
    classification:str


@dataclass(frozen=True)
class Study:
    nature:Nature
    episodes:tuple[Episode,...]
    observed_at:datetime
    revision:str
    underlying:str
    token:int
    market_cutoff:datetime
    research_only:bool=True


def weekly_study(stock:Series,breadth:Series,geometry:GeometryPolicy,
                 policy:StudyPolicy,*,coverage_verified:bool,underlying:str,token:int)->Study|None:
    """Scan past weekly base breaks without using subsequent bars in the base.

    Following-week continuation, pivot revisits and pause thresholds are
    study hypotheses, not exact author-defined formulas. Broad weakness is
    measured as a contemporaneous declining breadth close in this baseline.
    The newest incomplete outcomes are reported and never counted as wins.
    """
    p=policy
    if (not isinstance(underlying,str) or not underlying.strip()
            or type(token) is not int or token<=0
            or coverage_verified is not True or not valid_series(stock)
            or not valid_series(breadth) or not _policy_ok(geometry)
            or stock.interval!=WEEK or breadth.interval!=WEEK
            or stock.expected_ends is None or breadth.expected_ends is None
            or stock.expected_starts!=breadth.expected_starts
            or stock.expected_ends!=breadth.expected_ends
            or any(b-a!=WEEK for a,b in zip(stock.expected_starts,stock.expected_starts[1:]))
            or not isinstance(p.revision,str) or not p.revision.strip()
            or type(p.base_weeks) is not int or not 5<=p.base_weeks<=52
            or type(p.follow_weeks) is not int or not 2<=p.follow_weeks<=12
            or type(p.min_episodes) is not int or p.min_episodes not in (2,3)
            or not all(_positive(x) for x in (p.min_continuation_pct,
                    p.revisit_tolerance_pct,p.pause_range_pct))):
        return None
    if len(stock.bars)<p.base_weeks+1:
        return None
    observed=max(stock.as_of,breadth.as_of)
    out=[]; i=p.base_weeks
    while i<len(stock.bars):
        a=i-p.base_weeks
        pre=Series(stock.bars[a:i],WEEK,stock.as_of,
                   stock.expected_starts[a:i],stock.expected_ends[a:i])
        base=detect_base(pre,geometry,"UP")
        b=stock.bars[i].bar
        if base is None:
            i+=1
            continue
        pivot=base.resistance_at_last+base.slope_per_bar
        ranges=[r.bar.high-r.bar.low for r in pre.bars[-max(2,geometry.pivot_radius*2):]]
        mean=fsum(ranges)/len(ranges)
        if (not _positive(pivot) or mean<=0 or base.floor>=pivot
                or 100*(b.close-pivot)/pivot<geometry.min_break_pct
                or b.high-b.low<mean*geometry.min_expansion_range_ratio):
            i+=1
            continue
        end=i+p.follow_weeks
        available=stock.bars[i:min(end+1,len(stock.bars))]
        closes=[r.bar.close for r in available]
        gain=100*(max(closes)/pivot-1)
        minimum=100*(min(closes)/pivot-1)
        label="UNRESOLVED"
        if end<len(stock.bars):
            future=stock.bars[i+1:end+1]
            # A close returning to the pivot zone is a revisit even if it
            # never breaches the original structural floor.
            revisit=any(100*(r.bar.close/pivot-1)<=p.revisit_tolerance_pct
                        for r in future)
            pauses=[]
            previous=b.close
            for j,r in enumerate(future,i+1):
                move=100*(r.bar.close/previous-1)
                if move<=p.pause_range_pct:
                    pauses.append(j)
                previous=r.bar.close
            if revisit:
                label="FAILED"
            elif pauses:
                weak=all(breadth.bars[j].bar.close<breadth.bars[j-1].bar.close for j in pauses)
                label="MARKET_PAUSE" if weak else "FAILED"
            elif gain>=p.min_continuation_pct:
                label="CLEAN"
            else:
                label="FAILED"
        out.append(Episode(b.start,stock.expected_ends[min(end,len(stock.bars)-1)],
                           pivot,gain,minimum,label))
        # Disjoint base and outcome windows: repeated measurements of the
        # same consolidation cannot count as multiple historical episodes.
        i=end+1+p.base_weeks
    clean=sum(e.classification=="CLEAN" for e in out)
    failed=sum(e.classification=="FAILED" for e in out)
    pause=sum(e.classification=="MARKET_PAUSE" for e in out)
    resolved=clean+failed+pause
    label="UNKNOWN"
    if clean+failed>=p.min_episodes:
        label="LINEAR" if not failed else "CHOPPY" if not clean else "MIXED"
    return Study(Nature(label,resolved,clean,pause,failed),tuple(out),observed,p.revision,
                 underlying,token,stock.expected_ends[-1])
