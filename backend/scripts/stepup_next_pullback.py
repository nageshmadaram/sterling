"""Predeclared causal pullback entry challenger.

A fresh quote-frame observation must show advance, retracement, then
recovery on distinct underlying timestamps within the same ladder rung.
No hindsight high/low ordering, no PHP input, no live execution.
Existing exhaustion policy is unchanged.
"""
from dataclasses import dataclass
from scripts.evaluate_stepup_standalone import clock, ms, positive
from scripts.stepup_next_exhaustion import ExhaustionPolicy, LANES as BASE_LANES

LANE="exhaustion_pullback_quote_v1"
ARM_PROGRESS=.25
RETRACE_PROGRESS=.10
RECOVERY_PROGRESS=.05
MAX_AGE_MS=180_000
MAX_GAP_MS=30_000


@dataclass
class Pullback:
    identity: tuple
    started: int
    last: int
    peak: float
    trough: float
    phase: str="ADVANCE"

    def observe(self,stamp,progress):
        if stamp<=self.last:
            return False
        self.last=stamp
        if self.phase=="ADVANCE":
            self.peak=max(self.peak,progress)
            if self.peak>=ARM_PROGRESS and self.peak-progress>=RETRACE_PROGRESS:
                self.trough=progress
                self.phase="RETRACE"
        elif self.phase=="RETRACE":
            self.trough=min(self.trough,progress)
            if progress-self.trough>=RECOVERY_PROGRESS:
                self.phase="RECOVERED"
        elif self.phase=="RECOVERED" and progress<self.trough:
            self.phase="RETRACE"
            self.trough=progress
        return self.phase=="RECOVERED"


def observation(row,receipt_ms):
    if not row.get("data_eligible") or row.get("direction") not in ("BUY","SELL") or not row.get("transitions"):
        return None
    if not all(positive(row.get(k)) for k in ("entry","ltp","stop","target")):
        return None
    sign=1 if row["direction"]=="BUY" else -1
    span=sign*(row["target"]-row["entry"])
    if span<=0 or sign*(row["ltp"]-row["stop"])<=0 or sign*(row["target"]-row["ltp"])<=0:
        return None
    progress=sign*(row["ltp"]-row["entry"])/span
    if not 0<=progress<1:
        return None
    try:
        stamp=ms(clock(row["received_at"]))
    except (KeyError,TypeError,ValueError,AttributeError):
        return None
    if not 0<=receipt_ms-stamp<=10_000:
        return None
    ident=(row["symbol"],row["transitions"],row["direction"],row["entry"],row["target"],row["stop"])
    return ident,stamp,progress


class PullbackPolicy(ExhaustionPolicy):
    def __init__(self,capital,bps,emit):
        super().__init__(BASE_LANES[1],capital,bps,lambda e:emit({**e,"policy":LANE}))
        self.lane=LANE
        self.paths={}

    def decide(self,rows,contracts,receipt,*,previous_options=None,options=None):
        ready={}
        now=ms(receipt)
        for sym,row in rows.items():
            obs=observation(row,now)
            if obs is None:
                self.paths.pop(sym,None)
                continue
            ident,stamp,progress=obs
            p=self.paths.get(sym)
            if p is None or p.identity!=ident or stamp-p.last>MAX_GAP_MS or stamp-p.started>MAX_AGE_MS:
                self.paths[sym]=Pullback(ident,stamp,stamp,progress,progress)
                continue
            if stamp<p.last:
                self.paths.pop(sym,None)
                self.audit["nonmonotonic_pullback_observation"]+=1
                continue
            if stamp>p.last:
                p.observe(stamp,progress)
            if p.phase=="RECOVERED" and self.eligible(row):
                ready[sym]=row
            elif self.eligible(row):
                self.audit["pullback_not_confirmed"]+=1
        super().decide(ready,contracts,receipt,previous_options=previous_options,options=options)
