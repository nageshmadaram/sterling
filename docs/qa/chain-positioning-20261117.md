# Chain & OI and Positioning — candidate contract

To-do:3359fad06870. Branch:feat/research-completion-20261117.
The user's latest scope replaces the earlier broad research list: retain only
Chain & OI and Positioning from that workstream. Remove the standalone expiry
payoff/strategy builder, leg templates, percentage stress builder, configuration
imports/exports and candidate-only research notebook/custom alerts. Keep the
original European maths library solely to support requested model Greeks and
exposure studies. Existing Sterling trading, orders, operational alerts, trade
journals, broker credentials, trading history and execution/risk controls are not
removed or rewritten. Historical release/evidence records are preserved.

The candidate locally combines source/account/cache/expiry/storage safeguards
from drafts686/690/716 on main46dc845d. Draft682 and683 were initially combined
under the earlier scope; their removed product surfaces must not be advertised
or subsequently merged back as current scope. No upstream code/assets are copied.
Nothing in this document constitutes independent review, provider certification,
permission to enable live trading, or evidence of deployment.

## Data and access

Every new route uses the existing authenticated UserContext. Archive ownership
is the authenticated owner plus registered broker account; a Simulation context
is rejected. Provider acquisitions also use the existing active-account-bound
_run helper. Captures accept scope only, never browser-supplied observations.
The new archive table in the existing application database stores normalized,
bounded observations. Explicit archive writes are not broker order writes.
Storage failures propagate visibly; they never become successful saves. No
credentials enter archive rows. Hash-based deduplication and keyset pagination
preserve source times and distinct observations. There is no interpolation,
automatic purge, background sampler, synthetic fallback or market-wide coverage
claim. The per-account archive limit is10000 records, at most500kB each; page size
is200. Aggregate research payload quotas are128MiB globally and32MiB per owner/account; hitting them refuses new writes and never purges existing data. Saved screener rows cover up to200 underlying/venue combinations.

A chain capture admits account/venue/adapter identity, fresh provider timestamps,
valid expiry/strikes and both OI legs. Missing IV, premium, volume or authenticated
lot/token metadata stays unavailable independently. Exact option metadata comes
from authenticated broker master rows; contract/expiry/strike/type/segment must
agree. OI units are not assumed. Historical candles request oi=true and
continuous=false with an explicit range up to31calendar days, bounded5000rows.
Token identity is resolved from the authenticated live master for futures, or
from an owned archived option-master observation. Candle timestamps, OHLC,
volume and OI are checked; missing OI is not replaced with zero. Archived option
history requests cannot extend beyond that contract's expiry. Provider-token
identity, expired-contract availability and entitlement remain acceptance gates.

## Chain & OI

- Returned-strike option inspection, ATM focus and strike range.
- PCR/OI history from actual captures, selectable reported IV strike history,
  dots at actual source times and accessible value lists. Absent IV is not solved
  into the observed-IV series.
- Max-pain curve over returned settlement-strike candidates. Its ordinate is
  OI-weighted intrinsic, not a rupee liability without verified OI units.
- Source-time and contract-specific LB/SB/SC/LU descriptions, using the existing
  same-session comparison rules. They do not identify a buyer, seller or dealer.
- Volume-change screen requires three same-session captures, consecutive
  intervals within10% duration and no longer than5minutes. Counters cannot reset
  or decrease; a zero baseline does not yield infinity. Thresholds are explicit.
- Expiry-day study uses the declared15:30IST research clock convention at the
  captured observation, not independent settlement certification or live routing.
- Straddle/strangle sums use available positive reported leg prices, with explicit
  strike ordering and asynchronous-quote/executability limitations. The chart is
  a view of discrete returned strikes. A separate strangle curve varies the call
  strike above the explicitly selected fixed put strike; absent premiums are omitted.
- Owned saved-observation screener plus bounded manual batches of up to3 distinct
  authenticated F&O underlyings. Each result reports saved/unavailable; no partial
  batch may imply complete-market enumeration.
- Per-contract historical OI requests and recorded candle navigation, with explicit
  absence of historical IV from Kite's candle endpoint.

## Positioning

Futures curves join authenticated contracts for a single underlying and venue.
Missing futures quotes reject the curve; source times must agree within30seconds.
Spot basis is withheld if spot is absent or temporally incompatible. Raw basis
is futures minus spot; simple annualized basis is basis/spot *100 *365/calendar
DTE, unavailable at zero DTE. Adjacent-expiry spread is far minus near. These are
research comparisons, not financing costs, predictions or roll instructions.
Deferred-contract OI share is (total returned curve OI minus nearest-expiry OI) /
total returned OI *100. It is unavailable for a single contract, zero/invalid OI
or unsafe aggregate. This snapshot share is not a measured migration/rollover rate;
it does not prove the same positions moved between expiries.

Exposure studies are explicit European BSM model proxies. Rate, continuous yield,
OI unit convention, assumed position direction and volatility basis are required.
Reported-IV, manual common volatility and model-IV inversion of recorded premiums
are separate choices. Never silently populate observed Greeks/IV or infer dealer
ownership from OI. Whole-expiry inputs fail closed if any required leg is missing.

For signed assumed quantity Q (OI, times verified lot size only when the user
explicitly selects contract OI):

- GEX = gamma *Q *spot² *0.01, delta-notional change in rupees per1% spot move.
- DEX = delta *Q *spot, assumed delta-notional in rupees.
- VEX = d(delta)/d(sigma) *0.01 *Q *spot, per1volatility percentage point.
- CEX = change of delta per calendar day passing *Q *spot.

VEX uses bounded central volatility differences h=0.0001 annual decimal; CEX uses
calendar-day differences min(0.001,remaining_days/4). Unavailable boundary estimates
stay null. Gamma-profile roots are sign-change estimates within explicit user
spot bounds under frozen IV and assumed positions. All-zero/underflowed tails do
not establish flips. Values/aggregates outside supported finite domains fail.
These conventions need independent numerical/security/financial review and do
not claim actual dealer GEX, aggressor flow or participant attribution.

Participant positioning fetches only the fixed NSE public archive origin/path
for an explicit date: no supplied URLs, cookies, credentials, proxies or redirects.
The response is bounded to1MB; date, columns, four categories plusTOTAL, nonnegative
integers, row totals and category totals must reconcile. Failures save no substitute.
The record is dated EOD market-wide participant OI in reported contracts, never
symbol-specific ownership, cash-market flow or intraday institutional activity.

## Sources and validation boundaries

Public contracts used for original implementation:
- https://kite.trade/docs/connect/v3/historical/
- https://kite.trade/docs/connect/v3/market-quotes/
- https://www.nseindia.com/all-reports-derivatives
- https://archives.nseindia.com/content/press/EOD_FAO.pdf (schema reference only;
  historical scheduling in this older document is not assumed current).
- Standard European BSM definitions and original numerical references already
  recorded in docs/qa/MANUAL_EUROPEAN_MODEL_20261116.md.

The isolated browser harness runs actual research routes and disposable SQLite
with synthetic broker and official-download transports. It does not import
production main, load operator dotenv, authenticate to a broker, or certify a real
NFO/BFO/NSE source. Only ports8017/5197 are used. No test success can waive the
actual hosted checks, independent review, entitlement, provider/device or release
acceptance. Final executed results belong in the PR and external evidence.
