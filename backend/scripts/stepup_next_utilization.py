"""Frozen capital-utilization hypotheses, not optimized on Dec9.

Only completed observations are used. Initial stops and targets always
take precedence. A positive open position is never force-closed by these
experimental stagnation rules; an old profitable trade is not necessarily
a bad use of capital.
"""
from math import isfinite

STAGNATION_SECONDS = 30*60
ROTATION_SECONDS = 60*60
MIN_PROGRESS_R = .5
MIN_NET_PEAK_R = .5
ROTATION_MIN_RR = 2.0


def stagnation_reason(age_seconds, peak_underlying_r, peak_net_r, net_now,
                      *, rotation=False, alternative_rr=None):
    values = (age_seconds, peak_underlying_r, peak_net_r, net_now)
    if not all(type(x) in (int,float) and isfinite(x) for x in values) or age_seconds < 0:
        raise ValueError("invalid observed stagnation evidence")
    if net_now > 0 or peak_underlying_r >= MIN_PROGRESS_R or peak_net_r >= MIN_NET_PEAK_R:
        return None
    if rotation:
        if (age_seconds >= ROTATION_SECONDS and type(alternative_rr) in (float,int)
                and isfinite(alternative_rr) and alternative_rr >= ROTATION_MIN_RR):
            return "stagnant_with_alternative"
    elif age_seconds >= STAGNATION_SECONDS:
        return "stagnant_no_progress"
    return None


def cash_rank(rr, cash, budget):
    """Experimental capital efficiency ranking, not expected return."""
    if not all(type(x) in (float,int) and isfinite(x) and x > 0 for x in (rr,cash,budget)):
        raise ValueError("invalid ranking evidence")
    if cash > budget:
        return None
    # Avoid choosing the cheapest premium solely because it is cheap.
    return rr / (1 + cash/budget)
