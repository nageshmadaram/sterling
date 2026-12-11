"""Observed, receipt-aligned underlying return correlation for paper exposure.

No interpolation, forward filling or option covariance claim. Correlation is
a concentration proxy; CE/PE direction changes its sign in portfolio admission.
"""
from math import log, sqrt, isfinite
from app.services.stepup_dynamic_book import MAX_AGE_MS, WINDOW_MS


def aligned_correlation(book, key_a, key_b, at, minimum):
    a,b=book.states.get(key_a),book.states.get(key_b)
    if a is None or b is None or not a.valid or not b.valid:
        return None
    if any(not 0<=at-s.receipt_ms<=MAX_AGE_MS or not 0<=at-s.quote_ms<=MAX_AGE_MS
           or not 0<=at-s.trade_ms<=MAX_AGE_MS for s in (a,b)):
        return None
    left={t:p for t,p in a.history if 0<=at-t<=WINDOW_MS}
    right={t:p for t,p in b.history if 0<=at-t<=WINDOW_MS}
    stamps=sorted(left.keys() & right.keys())
    xs,ys=[],[]
    for p,q in zip(stamps,stamps[1:]):
        if 0<q-p<=MAX_AGE_MS:
            xs.append(log(left[q]/left[p]))
            ys.append(log(right[q]/right[p]))
    n=len(xs)
    if n<minimum:
        return None
    mx,my=sum(xs)/n,sum(ys)/n
    vx=sum((x-mx)**2 for x in xs)
    vy=sum((y-my)**2 for y in ys)
    if vx<=0 or vy<=0:
        return None
    corr=sum((x-mx)*(y-my) for x,y in zip(xs,ys))/sqrt(vx*vy)
    return max(-1.,min(1.,corr)) if isfinite(corr) else None
