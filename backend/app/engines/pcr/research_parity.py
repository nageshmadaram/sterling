"""Conditional option valuation using a quote-implied forward interval.
Discount and expiry instant are explicit research assumptions, never broker fields.
No signal, execution, or default risk-free rate is produced here.
"""
from math import isfinite
from .research_pricing import PricingInputs, implied_vol, quote_iv_band, sensitivities


def positive(x):
    return type(x) in (int, float) and isfinite(x) and 0 < x <= 2**53-1


def stamp(x):
    return type(x) is int and 0 < x <= 2**53-1


def parity_scenario(rows, *, discount, expiry_ms, max_skew_ms=2000):
    """Use C-P = D(F-K). Intersect bid/ask parity intervals at >=2 strikes.
    Returns None when the requested inputs cannot support the model.
    Input rows must be pre-bound to one provider, underlying and expiry.
    """
    if (not positive(discount) or discount > 2 or not stamp(expiry_ms)
            or type(max_skew_ms) is not int or not 0 <= max_skew_ms <= 2000
            or not isinstance(rows, list) or not 2 <= len(rows) <= 12):
        return None
    times, strikes, symbols, intervals = [], set(), set(), []
    for row in rows:
        if not isinstance(row, dict) or not positive(row.get('strike')) or row['strike'] in strikes:
            return None
        k = row['strike']
        strikes.add(k)
        for side in ('call', 'put'):
            name, token, t = (row.get(side+'_'+field) for field in ('symbol', 'token', 'asof_ms'))
            bid, ask = row.get(side+'_bid'), row.get(side+'_ask')
            if (not isinstance(name, str) or not name or name in symbols or not stamp(token)
                    or not stamp(t) or not positive(bid) or not positive(ask) or bid > ask):
                return None
            symbols.add(name)
            times.append(t)
        lo = k+(row['call_bid']-row['put_ask'])/discount
        hi = k+(row['call_ask']-row['put_bid'])/discount
        intervals.append((lo, hi))
    observed_at = max(times)
    if observed_at-min(times) > max_skew_ms or expiry_ms <= observed_at:
        return None
    low, high = max(x[0] for x in intervals), min(x[1] for x in intervals)
    if not positive(low) or not positive(high) or low > high:
        return None
    forward = (low+high)/2
    years = (expiry_ms-observed_at)/(365*86_400_000)
    result = []
    for row in rows:
        for side, code in (('call','CE'), ('put','PE')):
            bid, ask = row[side+'_bid'], row[side+'_ask']
            mid_inputs = PricingInputs(forward,row['strike'],years,discount,code)
            band = quote_iv_band(mid_inputs,bid,ask)
            # IV for a fixed premium is monotonic in F, with opposite signs
            # for calls and puts. Refuse a full interval when an extreme price
            # violates model bounds; do not silently truncate it.
            low_f, high_f = (high,low) if code=='CE' else (low,high)
            iv_low = implied_vol(PricingInputs(low_f,row['strike'],years,discount,code),bid)
            iv_high = implied_vol(PricingInputs(high_f,row['strike'],years,discount,code),ask)
            bounds = [iv_low,iv_high] if iv_low is not None and iv_high is not None and iv_low <= iv_high else None
            result.append({'strike':row['strike'],'side':code,'symbol':row[side+'_symbol'],
                           'iv_at_mid_forward':band,'conditional_iv_bounds':bounds,
                           'forward_greeks_at_mid':sensitivities(mid_inputs,band['iv_mid']) if band else None})
    return {'source':'conditional_put_call_parity','asof_ms':observed_at,'expiry_ms':expiry_ms,
            'discount_assumption':discount,'forward_low':low,'forward_high':high,
            'forward_mid_scenario':forward,'quote_skew_ms':observed_at-min(times),
            'years':years,'contracts':result,'signal_eligible':False}
