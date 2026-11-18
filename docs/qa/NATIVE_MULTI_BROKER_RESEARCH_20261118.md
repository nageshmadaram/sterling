# Native multi-broker login and research — candidate contract

To-do17e281080535; branch feat/openalgo-research-20261117. Builds on draft717
source12c37086e, retaining only Chain & OI and Positioning from the prior work.
No production deployment, restart, order, credential/grant or risk-control change
is part of this source work. Existing Kite execution and account selection remain.

## Reference and scope

The user requested native broker login inside Sterling. The reference is
OpenAlgo, pinned at a1d539764f0c63bd1aa80ff4f61f9b2472dac3ab:
https://github.com/marketcalls/openalgo/tree/a1d539764f0c63bd1aa80ff4f61f9b2472dac3ab
Its License.md identifies AGPL-3.0. No upstream runtime, plugin source, templates,
logos, assets or order router is vendored, imported or executed. These are
original account-scoped HTTP adapters informed by its protocol implementations
and the providers' public contracts. This does not authorize future source reuse
or independently certify licensing. OpenAlgo remains a reference-only entry in
the licence inventory. A browser setting cannot approve third-party integration.

| Broker | Login in this candidate | Research acquisition |
|---|---|---|
| Zerodha Kite | Existing first-party flow, reachable from the connection center | Existing admitted research remains |
| Upstox | Native broker-hosted OAuth and profile/client-ID verification | Bounded source-time-checked chain, futures curve, contract OI history and screener captures; direct contract-history lookup needs no prior chain/curve |
| FYERS | Native broker-hosted OAuth and profile/client-ID verification | Login only; new market-data acquisitions explicitly unavailable |
| Dhan | Native profile-verified access-token connection/replacement | Verified current-contract lookup and timestamped historical OI; live chain/curve unavailable |

All owned native connections support saved research and official NSE participant
reports. This is not a claim that OpenAlgo's39plugins are integrated or that all
brokers expose identical market data. Real registered apps, profiles, entitlements
and provider/device acceptance remain required. New connections are research-only;
none becomes an active trading account or receives an execution adapter.

## Account/session authority

The new native broker grant is independent from Kite's login grant. It defaults
to denied and is issued/revoked explicitly by the designated administrator for
an active regular user, with optional API expiry, revision checks and an audit
event. Trading-workspace access is also required. Administrators and Simulation
cannot hold native broker login authority. Native and Kite permissions are not
silently widened or migrated. User listings read current persisted identities.

Credentials and session tokens require genuine Fernet with a configured strong
Sterling key. No plaintext/base64/development-key fallback is admitted. Native credentials also
require the existing strict JWT/CORS/encryption posture and a usable designated
Argon2id administrator, irrespective of ENVIRONMENT. Native secret presence joins
startup and anonymous-development authority detection. The encrypted columns use
the shared *_enc convention so startup inspects their integrity too. Responses
never return saved keys or tokens. Credential rotation clears the session and
pending callbacks. Explicit native-grant revocation also clears active tokens and
pending callbacks and increments source revisions; a later regrant cannot revive
an old session or in-flight save. Broker/client identity cannot be reassigned through an edit.
Connection removal clears credential material while preserving its immutable
source identity and owned research; it is an archived connection, not a purge.
Limits:20current saved connections and200current/archived identities per owner.

OAuth begins only through an authenticated/granted POST with the connection's
current revision. State and an independent HttpOnly browser cookie are random;
only their SHA-256 hashes are saved. Both are required, expire after10minutes and
are consumed once. Cookie SameSite=Lax, path=/api/v1/brokers/oauth, Secure on HTTPS.
Another login, edit, disconnect, revoke or suspended account invalidates admission.
Provider identity is checked against the expected client ID before saving a token.
The final save rechecks permission and revision after the network calls.

The public callback carries no Sterling bearer token. Its authority comes solely
from that one-use state/browser binding to an authenticated begin operation.
The return URL is an opaque navigation hint: Sterling rechecks the current signed-in
owner and inventory before selecting it. It never creates a Sterling session,
accepts another tenant, trusts a query-string success flag or switches trading.

Provider endpoints are fixed, TLS-verified,12second timeout,2MB response bound,
no proxies/cookies/redirect following and no arbitrary caller URL. Broker refusal,
transient failure and invalid shape are sanitized. Request-validation errors do not
echo submitted credentials. OAuth query codes/state are redacted from application
access logs; callbacks join the existing body/query-free operator audit. Native
verification attempts are bounded to10per five minutes per owner. Session metadata
includes a local24hour recheck bound, not a claim of actual provider token expiry.
Research acquisition revalidates the broker profile; no background token renewal.

## Upstox source admission

Instrument lookup is authenticated, filtered and paginated: at most10pages of30,
consistent page/total counts, distinct instrument keys and exact underlying/type/
segment/expiry identity. This is not a full-market master enumeration. Derivative
aliases preserve exact native keys in recorded metadata. Token identity is
rechecked before requesting historical OI; no browser-supplied provider tokens.

Chain capture selects an explicit requested expiry or the provider's current
weekly/index or monthly/equity expiry, with at most21returned strikes around ATM.
It requires both OI legs, genuine nonnegative integer data and individual current
provider quote timestamps. Every selected quote has the requested instrument key;
future/stale timestamps and batches wider than30seconds are refused. No receipt
time substitution or missing-OI zero filling. Missing lots/premiums/volume remain
unavailable independently. Units stay provider-unspecified unless explicitly chosen
for a model, and contract-OI models require verified lot sizes.

Observed IV is withheld: chain IV responses lack individual source timestamps.
Broker-computed Greeks are not inserted as observed IV or original measured Greeks.
The existing explicit-rate/yield/volatility European models remain available.
GEX/DEX/VEX/CEX and gamma profiles are model proxies, not dealer inventory.
OI walls, max pain, PCR, straddles/strangles and scanner labels refer to returned
coverage, not the full exchange book. Tape/volume studies use actual comparable
recorded captures, not a continuous aggressor or institutional flow claim.

Futures are verified filtered-search contracts with fresh mutually compatible
quotes. Spot failure withholds basis/annualization while admitting verified
calendar spreads. Deferred OI share describes the returned snapshot, not migrated
positions. Historical requests use verified native keys, bounded dates/candles and
actual OI; reordered provider candles retain their timestamps, duplicates/future/
invalid rows are rejected. No IV inference or expired-token guessing.

All native captures reuse the bounded owner/account archive. A guard inside its
write transaction rechecks grant, connection revision and session before even
deduplicating a capture; changed sessions cannot yield a successful saved result.
Existing quotas, source-time checks, keyset paging and no-purge policy remain.
Participant CSV acquisition uses only the fixed official NSE source with date,
category and total reconciliation. It is EOD market-wide OI, not symbol ownership.

## Upstox and Dhan contract-history continuation

Upstox and Dhan now support explicit current-contract discovery and historical
OI acquisition without first capturing a live chain or curve. FYERS remains at
its previous login-only stage, following the user priority for Upstox/Dhan.
The selector binds Sterling owner, native account, provider, underlying, venue,
kind and requested expiry. Changing those inputs clears a prior selection;
responses arriving after a scope change are discarded. Options require an exact
expiry. On save, the server refetches metadata and compares contract ID, expiry,
strike and right; it does not trust browser-supplied security IDs or old masters.
Both workflows use the existing guarded archive and historical replay.

Dhan's fixed public /v2/instrument/NSE_FNO or BSE_FNO segment master supplies
identity only; no token/client header is sent to that download. It is not a user
session proof. The owned Dhan session/profile is checked before lookup/acquisition.
Downloads have20seconds total,12second network timeouts,64MiB and250000row bounds,
strict CSV/column/identity/venue/expiry checks, no persistent cache or redirects.
Lookup returns at most12futures or1000options for an explicit expiry. Invalid or
ambiguous selected rows fail rather than admitting a partial matching set.

Dhan historical requests send the freshly resolved security/instrument/segment,
verified broker client ID, owner token and oi=true. UI dates are inclusive; the
provider's exclusive toDate receives the following day. Daily and5/15/60minute
columns must have matching nonzero lengths, at most5000rows, integer source epoch
seconds, valid OHLC/volume and actual nonnegative integer OI. Duplicate, future,
missing, nonfinite or out-of-range candles are rejected by the shared normalizer.
Provider reordering is sorted while preserving timestamps. No IV inference.

Dhan live REST chain/depth lacks an OI observation timestamp; last_trade_time
cannot establish when OI was observed. Chain/curve capture therefore remains
explicitly unavailable until a source with suitable provenance is admitted.
FYERS research acquisition is not expanded in this continuation. No provider
SDK/source, WebSocket runtime, order router or background sampling is imported.

Primary Dhan contracts: https://dhanhq.co/docs/v2/instruments/ ,
https://dhanhq.co/docs/v2/historical-data/ ,
https://dhanhq.co/docs/v2/market-quote/ . Public segment CSV headers/schema were
inspected read-only on18November2026; no user credentials were involved.

## Historical charts and futures comparisons

Upstox/Dhan direct contract-history captures now retain explicit verified contract
kind, expiry, right and strike. New Upstox curve-selected futures histories retain
the same metadata. Older records without this proof are still readable but cannot
enter the historical futures comparison; they must be fetched again.

Close, OI and candle volume use separate source-time charts. Single candles have
finite centered markers, and line segments break across absent intervals. Gaps
are not interpolated. Candle timestamps describe the provider's candle period;
they are not independent live OI-tick observation clocks.

Futures comparisons require different contracts and distinct verified expiries,
the same provider/underlying/venue/interval, explicit future/right metadata,
ordered valid candles and exact timestamp intersections. They identify near/far
by expiry and calculate far-minus-near close and its percent of near close.
Unmatched candles are counted, not filled. No spot basis or annualized financing
estimate is fabricated. Optional deferred OI share uses only the two raw reported
OI counts; zero total is unavailable. It is not proof of migrated positions or
independently certified unit comparability. Tables page100 matched rows.

The Dhan streaming formats were checked again on18November2026:
https://dhanhq.co/docs/v2/live-market-feed/ . Standalone OI packets have no clock;
full packets supply LTT, not an OI observation timestamp. Full-depth packets also
lack a qualifying OI clock. These formats do not close the live admission gap.
No WebSocket runtime or credential-bearing connection was introduced.

## User experience and setup

Research → Brokers & sources opens the connection center independently of Kite
connectivity. Accounts have clear saved/pending/verified/recheck/reconnect/archived
states, owned OAuth handoff, token replacement, credential editing and explicit
disconnect/removal. The existing Kite account flow remains reachable. Source
selection affects research only and is reset on view/authentication changes.

The new research desk includes source coverage, account identity, captured OI-wall
summaries, model/recorded-data separation, improved chart marks, readable phone
tables, keyboard scroll regions and light/dark styles using existing palette tokens.
No third-party visual assets or new raw colour literals. No hidden automatic
provider sampling, orders, journal/custom alerts or reintroduced payoff/stress UI.

Before real OAuth use, configure STERLING_BROKER_PUBLIC_ORIGIN to the canonical
same-origin Sterling frontend/API proxy origin, or use the already configured
STERLING_CLOUDFLARE_HOSTNAME for a named deployment. The dedicated broker setting
takes precedence. Request Host and forwarded headers are never trusted for this
choice. Non-loopback origins require HTTPS.
Register these exact callbacks in the corresponding broker developer apps:
/api/v1/brokers/oauth/upstox/callback and /api/v1/brokers/oauth/fyers/callback.
The provider authorization/token exchange uses this configured URI, never a
browser-supplied origin or forwarded Host header. Broker login depends on the
first-party HttpOnly cookie; this contract is for a same-origin deployment.
Users enter their own app credentials and expected broker client ID. Dhan token
login uses the provider-issued token and verifies its live profile; no PIN/TOTP
seed is stored. Real credentials must not enter tests, screenshots or PR bodies.

## Validation and release boundary

Tests use disposable SQLite, synthetic grants and fixed provider transports.
The dedicated loopback browser harness exercises actual native routes, Fernet,
one-use callbacks, archive and parsers at8018/5198. Its synthetic broker consent
pages and test-only callback landing are not provider certification or a full
production startup/release test. Production does not import these fixtures/configs.

Executed results and screenshots belong to exact committed heads in external
evidence and the PR, with all failures preserved. No independent review is claimed
from the author's checks. Required before release: independent security/numerical/
financial/licensing review, actual broker app/entitlement/device acceptance, accepted
hosted checks, regression repair and normal coordinated backend/rollback gates.
Frontend-only promotion must not bypass backend compatibility. No waiver inferred.

Primary protocol sources:
- https://upstox.com/developer/api-documentation/authentication/
- https://upstox.com/developer/api-documentation/get-profile/
- https://upstox.com/developer/api-documentation/instrument-search/
- https://upstox.com/developer/api-documentation/get-option-contracts/
- https://upstox.com/developer/api-documentation/get-full-market-quote/
- https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/
- https://myapi.fyers.in/ and pinned OpenAlgo broker/fyers/api/auth_api.py
- https://dhanhq.co/docs/v2/authentication/
