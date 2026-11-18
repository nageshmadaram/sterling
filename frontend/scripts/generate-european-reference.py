"""Offline reference fixtures; no application imports or production data.

Analytic European BSM formula with continuous yield, from OSU Math5632 notes:
https://math.osu.edu/~ban.1/5632/black_scholes.pdf
SciPy supplies independently implemented normal CDF/PDF, not the frontend
quadrature. Fixtures are synthetic mathematical inputs, never broker records.
"""
import json
import math
import random
from pathlib import Path
import scipy
from scipy.stats import norm

cases = [
    (100, 100, 365, .05, 0, .2), (100, 100, 365, .05, .02, .2),
    (20000, 21000, 30, .065, .01, .18), (50000, 48000, 7, .06, 0, .35),
    (100, 130, 90, -.01, .02, .8), (.01, .02, 365, -.02, -.03, .2),
    (1e8, 1e8, 365, .02, .01, .35), (100, 100, .001, 0, 0, .2),
    (100, 100, 3650, -.1, .1, .5), (100, 100, 3650, .1, -.1, .5),
    (1e8, 1e8, 3650, -1, -1, .15), (100, 100, 3650, 1, 1, .15),
    (100, 100, 1, 0, 0, .01), (100, 150, 365, .02, .03, .5),
    (100, 50, 730, -.05, 0, .7), (100, 100, 365, 0, 0, 5),
    (100, 100, 365, 0, 0, .0001), (100, 1000, 1, 0, 0, .2),
    (1e8, .01, 3650, -1, -1, .2), (100, 110, 180, .03, .02, .3),
]
rng = random.Random(20261116)
for _ in range(32):
    spot = round(10**rng.uniform(0, 6), 4)
    cases.append((spot, round(spot*rng.uniform(.5, 2), 4),
                  round(rng.uniform(3, 1095), 4), round(rng.uniform(-.1, .1), 6),
                  round(rng.uniform(-.1, .1), 6), round(rng.uniform(.05, 1.5), 6)))
fixtures = []
for s, k, days, r, q, sigma in cases:
    t = days / 365
    a, b = s * math.exp(-q*t), k * math.exp(-r*t)
    d1 = (math.log(s/k)+(r-q+sigma*sigma/2)*t)/(sigma*math.sqrt(t))
    d2 = d1-sigma*math.sqrt(t)
    density = norm.pdf(d1)
    for right in ("call", "put"):
        call = right == "call"
        price = (a*norm.cdf(d1)-b*norm.cdf(d2)) if call else (b*norm.cdf(-d2)-a*norm.cdf(-d1))
        theta_diffusion = -a*density*sigma/(2*math.sqrt(t))
        expected = {
            "priceInr": float(price),
            "delta": float(math.exp(-q*t)*(norm.cdf(d1) if call else -norm.cdf(-d1))),
            "gamma": float(math.exp(-q*t)*density/(s*sigma*math.sqrt(t))),
            "vegaInrPerVolPoint": float(a*density*math.sqrt(t)/100),
            "thetaInrPerCalendarDay": float((theta_diffusion-r*b*norm.cdf(d2)+q*a*norm.cdf(d1)) /365 if call else (theta_diffusion+r*b*norm.cdf(-d2)-q*a*norm.cdf(-d1))/365),
            "rhoInrPerRatePoint": float((t*b*norm.cdf(d2) if call else -t*b*norm.cdf(-d2))/100),
        }
        lower, upper = max(a-b if call else b-a, 0), a if call else b
        resolution = max(1e-8, 64*2.220446049250313e-16*max(a,b))
        identifiable = (min(price-lower, upper-price) > 100*resolution
                        and expected["vegaInrPerVolPoint"]*100 > resolution/1e-6
                        and .01 <= sigma <= 3)
        fixtures.append({"input":{"right":right,"spot":s,"strike":k,"days":days,"rate":r,"yieldRate":q},"volatility":sigma,"expected":expected,"ivIdentifiable":bool(identifiable)})
normal = [{"x":x,"cdf":float(norm.cdf(x))} for x in [-12,-11,-10,-8,-6,-3,-1,-.1,0,.1,1,3,6,8,10,11,12]]
out = Path(__file__).resolve().parents[2]/"frontend/src/features/independent-research/fixtures/europeanReference.json"
out.write_text(json.dumps({"source":"Synthetic analytic BSM reference using scipy.stats.norm", "scipyVersion":scipy.__version__,"normal":normal,"fixtures":fixtures}, indent=2, allow_nan=False)+"\n")
print(f"Wrote {len(fixtures)} option and {len(normal)} normal-CDF references using SciPy{scipy.__version__}")
