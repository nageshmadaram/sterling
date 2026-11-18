# Manual European-option research contract

Todo ID: 7b5e4e3cc48b
Parent handover: 419f106ec867

Original Phase2 research implementation on `feat/manual-option-model-20261116`,
based on main `021e462b7f9bcdf8b1dbfa8b7c340b0d23b07715`. This branch is separate
from PR682 and its concurrent uncommitted changes. It adds an actual mounted
model panel inside the existing authenticated Extended expiry-payoff entry.
It is not deployed or financially/security certified.

## Model, inputs and units

European Black–Scholes–Merton with constant annual volatility, continuously
compounded rate and continuous yield. `T = remaining calendar days /365` is the
explicit ACT/365 fixed convention. All assumptions are entered separately from
payoff-leg identity and are transient, excluded from payoff JSON exports.

The pricing definition and derivative conventions follow the
[OSU Math5632 notes](https://math.osu.edu/~ban.1/5632/black_scholes.pdf).
For `A = S exp(-qT)`, `B = K exp(-rT)`,
`d1 = (log(S/K) + (r-q+sigma²/2)T)/(sigma sqrt(T))`, `d2=d1-sigma sqrt(T)`:
call value is `A N(d1)-B N(d2)`; put value is `B N(-d2)-A N(-d1)`.
Code, quadrature and inverse solver are Sterling-authored, not copied from a
broker engine or third-party strategy application.

- Explicit call/put, spot and strike INR0.01–100,000,000.
- Days0.000001–3650; expiry itself is refused rather than manufacturing Greeks.
- Annual decimal rate/yield -1 through1; UI accepts percentages -100% through100%.
  Zero is accepted only when entered. No assumed risk-free rate or dividend.
- Volatility0.0001–5 as an annual decimal (UI0.01%–500%), or explicit manual premium
  for IV estimation. Missing/zero volatility is never replaced.
- UI uses plain decimals, at most8 places, checked against representable
  eight-decimal text before accepting Number conversion. Signed zero normalizes.
- Prices/Greeks describe one long option unit. No lots or short-position signs.
  Delta is price sensitivity per INR1 spot move; gamma is delta sensitivity per
  INR1; vega/rho are INR per1 percentage point; theta is INR per calendar day.
- Output model identifier is `european-bsm-continuous-yield-act365f-v1` and
  provenance is `manual-model-unverified`. Nothing populates provider IV,
  verified chain metrics, admission or execution Greeks.

## Numerical and inverse contract

Normal probabilities use the
[NIST normal-CDF definition](https://www.itl.nist.gov/div898/handbook/eda/section3/eda3661.htm)
and a Sterling implementation of64-node Gauss–Legendre integration of the
positive tail, with nodes/weights calculated from the Legendre recurrence.
[NIST DLMF quadrature](https://dlmf.nist.gov/3.5#v) supplies the mathematical
reference. No approximation coefficient table or external implementation is copied.
Tail truncation at12 standard deviations omits less than2e-33 probability;
the supported discounted-price magnitudes keep its price effect below the
declared calculation resolution. The OTM side is valued first, with parity
used for the ITM side to reduce cancellation.

Price resolution target is `max(1e-8,64*Number.EPSILON*max(A,B))` INR. It is an
operational tolerance tested against independent reference cases, not a proof
of a uniform floating-point error bound over every possible input.

IV uses a volatility bracket0.0001–5 and at most100 bisections. Premium must lie
strictly inside the model bounds by more than the price tolerance and inside
the supported bracket's prices. Acceptance requires bracket width <=1e-9 and
premium residual within price tolerance. Local numerical IV resolution estimate
is price tolerance/raw vega plus half bracket width; estimates above1e-5 annual
decimal volatility are refused. This is a local numerical conditioning estimate,
not market confidence, quote uncertainty or a rigorous global error certificate.

Invalid/expired inputs, bound premiums, out-of-range volatility, insufficient
sensitivity and nonconvergence return an error with no value/IV/Greeks. No
heuristic fallback or substitution into unavailable market data is allowed.
The finite domains bound CPU/memory use. All model operations are synchronous.

## UI and isolation

All financial inputs start blank, including rates/yield. Explicit Calculate
produces labelled model results. Any assumption, option-side or input-basis edit
clears previous results/errors. Account changes remount the existing workbench
and clear model drafts/results; research-tab switches retain them. No network,
storage, broker/engine import, order path, credential or trading-control change.
Existing Extended/workspace/account/book/licence gates still control entry.
Classic and provider research contracts are unchanged.

Excluded: American/early exercise, discrete dividends, costs/taxes, margin,
physical settlement, changing rates/volatility and actual listing verification.
This model does not establish fit for any particular exchange contract.

## Verification and actual preparation-stage checks

1. Normal login, authorized account, Extended > Options Intelligence > Expiry
   payoff > Manual European option valuation, Greeks and IV.
2. Enter call, spot100, strike100, days365, rate5%, yield0%, volatility20%.
   Approximate value10.45058357; inspect all explicitly labelled Greek units.
3. Set rate0 and premium basis with7.96556746 to estimate approximately20% IV.
   Edit any assumption to clear results. Premium100 is a bound and must return
   no IV/Greeks; missing, expired and excess-precision values must fail clearly.
4. Switch research tabs, then accounts: retain across tabs, clear across accounts.
   Check320/375/768/960/1440, light/dark, keyboard calculation, accessibility,
   containment and zero broker API requests.

At preparation,278 targeted tests passed across8 files. They include104 synthetic
option benchmarks and17 normal-CDF references generated independently with
SciPy1.18.1, analytic identities, finite-difference Greeks/unit conversions,
well-conditioned IV recovery, failure/boundary cases, parsing, stale output and
mounted account clearing.32 seeded parameter sets broaden the selected cases.
An initial signed-zero test and a result-union typecheck failed, were fixed and
retained in evidence; the precommit build subsequently passed.

Reference regeneration is offline, with no application imports or production data:
`python frontend/scripts/generate-european-reference.py` (SciPy required only
for regeneration). Frontend tests use the committed JSON and add no dependency.

Run exact-final-head production build, full frontend and integrated research
browser checks, preserving actual SHA-bound receipts. Keep the PR draft until
independent numerical/security review and release acceptance. Local references
and CI syntax checks do not constitute financial certification, authenticated
production acceptance or a hosted CI/deployment pass.
