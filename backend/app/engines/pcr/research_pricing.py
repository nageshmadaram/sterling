"""Research-only Black-76 implied volatility and sensitivities.
No implicit interest rate, forward, expiry cutoff, or market observation.
Caller must establish synchronized inputs and explicit discount convention.
Not used by order, risk or signal authorization paths.
"""
from dataclasses import dataclass
from math import erf, exp, isfinite, log, pi, sqrt


def _valid(x):
    return type(x) in (float, int) and isfinite(x)


def _cdf(x):
    return 0.5 * (1.0 + erf(x / sqrt(2.0)))


def _pdf(x):
    return exp(-0.5*x*x)/sqrt(2*pi)


@dataclass(frozen=True)
class PricingInputs:
    forward: float
    strike: float
    years: float
    discount: float
    side: str

    def valid(self):
        return (all(_valid(x) and x > 0 for x in (self.forward, self.strike, self.years, self.discount))
                and self.years <= 10 and self.discount <= 2 and self.side in ("CE", "PE")
                and all(1e-9 <= x <= 1e12 for x in (self.forward, self.strike)))


def premium(inputs, sigma):
    if not inputs.valid() or not _valid(sigma) or not 0 <= sigma <= 10:
        return None
    f, k, t, d = inputs.forward, inputs.strike, inputs.years, inputs.discount
    sign = 1 if inputs.side == "CE" else -1
    if sigma == 0:
        return d*max(sign*(f-k), 0)
    v = sigma*sqrt(t)
    if v == 0:
        return None
    d1 = (log(f/k)+0.5*v*v)/v
    d2 = d1-v
    return d*sign*(f*_cdf(sign*d1)-k*_cdf(sign*d2))


def implied_vol(inputs, price):
    if not inputs.valid() or not _valid(price) or price <= 0:
        return None
    lower = premium(inputs, 0)
    upper = inputs.discount*(inputs.forward if inputs.side == "CE" else inputs.strike)
    # No-arbitrage bounds; zero time value and non-identifiable tails are unknown.
    tolerance = max(1e-10, upper*1e-12)
    if not lower+tolerance < price < upper-tolerance:
        return None
    lo, hi = 0.0, 10.0
    if premium(inputs, hi) < price:
        return None
    for _ in range(100):
        mid = (lo+hi)/2
        if premium(inputs, mid) < price:
            lo = mid
        else:
            hi = mid
    sigma = (lo+hi)/2
    if abs(premium(inputs, sigma)-price)>tolerance:
        return None
    return sigma


def quote_iv_band(inputs, bid, ask):
    """Implied IV interval from a valid observed two-sided price, not LTP."""
    if not _valid(bid) or not _valid(ask) or not 0 < bid <= ask:
        return None
    low, high = implied_vol(inputs, bid), implied_vol(inputs, ask)
    if low is None or high is None:
        return None
    mid = implied_vol(inputs, (bid+ask)/2)
    if mid is None:
        return None
    return {"iv_bid":low, "iv_mid":mid, "iv_ask":high}


def sensitivities(inputs, sigma):
    """Forward delta/gamma, vega per vol point; no spot-delta substitution.
    Calendar theta per day at fixed forward and continuously compounded rate.
    """
    if not inputs.valid() or not _valid(sigma) or not 0 < sigma <= 10:
        return None
    f,t,d=inputs.forward,inputs.years,inputs.discount
    v=sigma*sqrt(t)
    if v <= 1e-12:
        return None
    d1=(log(f/inputs.strike)+0.5*v*v)/v
    density=_pdf(d1)
    sign=1 if inputs.side=="CE" else -1
    value=premium(inputs,sigma)
    rate=-log(d)/t
    result={"forward_delta":d*sign*_cdf(sign*d1),
            "forward_gamma":d*density/(f*v),
            "vega_per_vol_point":d*f*density*sqrt(t)/100,
            "theta_per_day_fixed_forward":(rate*value-d*f*density*sigma/(2*sqrt(t)))/365}
    return result if all(isfinite(x) for x in result.values()) else None
