"""Causal, synchronized one-minute underlying return correlation.

Sample only the first observed fresh quote-frame snapshot per minute,
within the first 20 seconds. No forward filling, interpolation or future
prices. A signed underlying correlation is a concentration proxy, not
option return correlation or proof of hedging.
"""
from collections import defaultdict
from math import log,sqrt,isfinite
from scripts.evaluate_stepup_standalone import clock,ms,positive

MIN_PAIRS=30
WINDOW_MINUTES=60
MAX_SIGNED_CORRELATION=.70


class ReturnCorrelation:
    def __init__(self):
        self.samples=defaultdict(dict)

    def observe(self,rows,receipt):
        minute=ms(receipt)//60000
        if receipt.second>=20:
            return
        for sym,row in rows.items():
            px=row.get("ltp")
            if not row.get("data_eligible") or not positive(px):
                continue
            try:
                stamp=ms(clock(row["received_at"]))
            except (KeyError,TypeError,ValueError,AttributeError):
                continue
            if not 0<=ms(receipt)-stamp<=10000 or stamp//60000!=minute:
                continue
            samples=self.samples[sym]
            samples.setdefault(minute,float(px))
            for k in list(samples):
                if k<minute-WINDOW_MINUTES:
                    del samples[k]

    def estimate(self,a,b,receipt):
        minute=ms(receipt)//60000
        x,y=self.samples.get(a,{}),self.samples.get(b,{})
        common=sorted(k for k in x.keys() & y.keys()
                      if minute-WINDOW_MINUTES<k<=minute and k-1 in x and k-1 in y)
        pairs=[(log(x[k]/x[k-1]),log(y[k]/y[k-1])) for k in common]
        if len(pairs)<MIN_PAIRS:
            return None,len(pairs)
        n=len(pairs)
        mx=sum(p[0] for p in pairs)/n
        my=sum(p[1] for p in pairs)/n
        xx=sum((p[0]-mx)**2 for p in pairs)
        yy=sum((p[1]-my)**2 for p in pairs)
        if xx<=1e-15 or yy<=1e-15:
            return None,n
        r=sum((p[0]-mx)*(p[1]-my) for p in pairs)/sqrt(xx*yy)
        return max(-1.,min(1.,r)) if isfinite(r) else None,n

    def admitted(self,a,b,receipt):
        r,n=self.estimate(a["symbol"],b["symbol"],receipt)
        if r is None:
            return False,None,n
        signed=r if a["side"]==b["side"] else -r
        return signed<=MAX_SIGNED_CORRELATION,signed,n
