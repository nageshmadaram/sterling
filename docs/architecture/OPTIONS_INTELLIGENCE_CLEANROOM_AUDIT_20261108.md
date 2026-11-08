# Sterling Options Intelligence: Independent integration architecture and gap audit

Date: 2026-11-08 IST
Status: isolated source branch; not merged, deployed, or approved for live execution.

## 1. Audited source versions and legal boundary

- Sterling baseline: nageshmadaram/sterling at 5c609eb1a99398b7a70246f80c7937c2330eefc3.
- Reference Option Hub: MrChartist/india-s-best-option-hub at 18e1d52cd0ecdb99538fd4ca97b98c045ed89a95.
- Reference Order Flow: MrChartist/order-flow at 767b9db2cfb2bbf2ad4ce87566dc2b83860e6ba6.

Option Hub Personal Use Licence 1.0 prohibits embedding in another product outside permitted personal use without written permission. Order Flow is under PolyForm Noncommercial 1.0.0; commercial derivative use requires a separate licence. No upstream source files, packages, brand assets, fonts, demo datasets, documentation prose, screenshots or CSS are imported. These are architectural feature references, not dependencies. Independently implemented mathematical ideas do not imply a licence to copy source expression.

NSE/BSE data, recorded datasets, company logos, indices and commercial market feeds carry separate rights. Before a commercial release, confirm contracts for storage, processing, publication, derived data, real-time display and non-display use. This document is not legal advice.

## 2. Sterling ownership and execution boundary

Flow:

Authenticated Sterling session -> authorized KITE workspace -> original Sterling navigation (Stellar sidebar or classic expandable icon rail) -> KiteTab -> lazily loaded OptionsIntelligencePane -> existing api.get -> authenticated canonical KITE backend -> existing broker client -> normalized research-only models -> original charts and cards.

No separate credential vault, broker connector, execution route, POST/PUT/PATCH/DELETE call, order ticket, stop/target controller or live-entry switch is introduced. SHADOW mode, Greeks fail-closed gate, kill switch, canonical SELL and the existing order-history safeguards remain untouched. UI module visibility is not permission; server authentication and tenant boundaries are authoritative.

## 3. Repository-by-repository functional register

Status definitions:
- ADDED: independently authored first slice in this branch; untested and undeployed.
- FOUND: an existing Sterling surface was identified but capability parity is not established.
- PENDING: not implemented or evidence absent.
- EXCLUDED: unsafe to transplant into Sterling.

| Source feature | Sterling component or requirement | Status |
|---|---|---|
| Option Hub dashboard/indices | KiteDashboard, StellarDashboard | FOUND |
| Watchlists | SterlingWatchList | FOUND |
| Events calendar and macro events | new licensed event sources | PENDING |
| All F&O, screener, per-expiry chain | OptionsIntelligencePane universe + existing option-chain endpoint | ADDED partial |
| OI analysis, PCR, max pain, OI walls | PcrPane + original visible-strike computations | ADDED partial |
| Expiry day and straddle/strangle analytics | dedicated research and historical snapshots | PENDING |
| IV rank, IV percentile, volatility smile/cone/term structure, VIX | independently verified vol engine | PENDING |
| GEX, DEX, VEX, CEX, gamma flip, dealer walls | independently specified exposure conventions | PENDING |
| Options flow and unusual premiums | authenticated licensed trade/quote ingestion | PENDING |
| FII/DII positioning | official participant data pipeline | PENDING |
| Futures basis, rolls and term structure | historical futures store | PENDING |
| Futures price/OI positioning | FuturesFlowPane timestamped pair comparisons | ADDED partial |
| Strategy builder/payoff | independent payoff chart/model | PENDING |
| Optimizer, historical backtester | UnifiedBacktestPane | FOUND; parity unverified |
| Margin, charges, IV and POP calculators | existing Sterling calculators | FOUND; numerical parity unverified |
| 1Cliq keyboard execution and independent orders | canonical Sterling order pipeline ONLY | EXCLUDED |
| Positions, orders, alerts and paper | existing KITE portfolio/workspace | FOUND; parity unverified |
| Journal and trade analytics | new research-journal module | PENDING |
| Learn, quizzes, simulators | HelpPane / original training content | FOUND partial |
| 41 broker adapters and upstream token vault | existing Zerodha Kite client | EXCLUDED |
| Order Flow all-underlying market-wide trajectories | synchronized timestamped futures aggregation | PENDING |
| Order Flow Nifty 50 vs All F&O | current All F&O filter; verified NIFTY membership pending | ADDED partial |
| Order Flow sector medians and bullish/bearish spread | licensed sector metadata and time-series model | PENDING |
| Order Flow directional flow tunnels/tiles and hover linking | independent canvas/SVG renderer | PENDING |
| Order Flow selected stock 5-minute candles | existing Kite historical API with validation | PENDING |
| Order Flow confidence checks and option-writer zones | explicit evidence inputs, no fabricated conviction | PENDING |
| Order Flow HTTP, archive, recorded, demo, Upstox adapters | canonical Sterling replay/provider service | PENDING |
| Responsive themes, command navigation, collapsible sidebar | Sterling original navigation and CSS | ADDED partial |
| Dimensional charts/visual design | original CSS perspective hero, cards and bar geometry | ADDED partial; GPU 3D models pending |

The referenced products' capabilities are not certified or necessarily complete merely because a source README lists them.

## 4. Mathematical definitions, provenance and failure behavior

All F&O:
Enumerate only active FUT instruments from both NFO and BFO. Deduplicate exchange + underlying; retain the nearest valid expiry. Missing exchange listing, result cap, count mismatch or disabled exchange is incomplete coverage. Never claim a historical or exchange-authoritative roster from a single broker snapshot. Existing generic instrument endpoint currently returns option contracts as well; an optimized, paginated, read-only backend future-underlying endpoint is proposed, not implemented.

Chain:
PCR is aggregate returned put open interest divided by aggregate returned call open interest; zero denominator is unavailable. Walls are maximum OI among observed strikes. Visible-strike max pain is the candidate settlement strike minimizing calculated intrinsic payout over the strikes actually returned. The existing API may restrict expiries and strike ranges. Do not label this complete-market max pain or support/resistance certainty.

Futures Flow:
Two observations must have the same exchange + exact futures contract, strictly increasing broker-provided timestamps, finite positive prices and nonnegative integer OI. Four cases are price and OI both up (long build-up), price down OI up (short build-up), price up OI down (short covering), price and OI both down (long unwinding). Zero direction is indeterminate; missing/stale quotes are rejected. These are explanatory heuristics, not actual aggressor-side trade flow or evidence of future returns.

Do not imply GEX, DEX, VEX, CEX, unusual option prints, 5-point conviction or forward-looking alpha from the current data. Those require extra price, size, interest, sign-convention, time synchronization and statistical evidence. Indian contract multipliers, expiry clock IST, Greeks model choice, dividend/rates assumptions, cash/forward basis and exchange rule changes must be verified before exposure analytics ship.

## 5. UI and operator flows

Navigation:
KITE -> Research -> Options Intelligence, with one canonical app shell. Classic left icon rail has expansion/collapse and scrollable full navigation; Stellar uses its existing persisted expanded/collapsed state. Both must stay keyboard accessible without introducing a second side rail.

All F&O:
Manual load -> authenticated NFO/BFO instrument lists -> coverage label -> filters -> select underlying -> Chain & OI -> select expiry -> metrics and strike bars.

Futures Flow:
Manual universe load -> filter/batch of up to 25 nearest futures -> capture timestamped baseline -> wait for new broker quote -> capture next snapshot -> show only comparable records. Reload clears ephemeral baseline; no automatic polling or fake price changes.

Visual:
Original Sterling CSS perspective illustration, responsive cards, calibrated bar geometry and clear labels. Graphics are presentational and must preserve real numeric values, source staleness and reduced-motion accessibility. Fully interactive GPU 3D models and whole-market animation remain pending.

## 6. Threat and performance register

- Third-party code: no copying; verify authorship and package licence manifests during review.
- Exchange data: do not redistribute upstream snapshots; confirm trading/broker/vendor agreements.
- Auth/tenant: route authorization checked by existing backend; test direct route denial.
- Invalid or stale broker data: no numerical imputation, fabricated demo values or live labels.
- Market completeness: current GET instrument listings can be truncated or filtered by user preference.
- API volume: up to 25 quote contracts per manual request, without background polling. The initial instrument lookup requests a potentially large listing and should be replaced by a dedicated compact server endpoint in a coordinated backend release.
- Broker exposure: no automatic or keyboard trade actions from these research screens.
- Persisted UI settings: nav order and collapsed state must survive reload; stale selections must normalize.
- Scalability: use worker-based aggregation/Canvas at validated scale, preserve source timestamps, and gate updates to quote/market-feed quota.
- Security/operations: maintain CSP, secrets scanning, dependency/SBOM review, exchange entitlement auditing, backup/restore and protected-branch checks.

## 7. Acceptance gate and user checks

1. Build: run TypeScript frontend build on isolated checkout; must succeed.
2. Run focused model and futures-flow tests plus existing navigation, auth, theme and layout suites.
3. Open KITE -> Options Intelligence in Stellar and classic; check nav expands, collapses, scrolls and highlights active page.
4. Test All F&O with two successful source lists, missing BFO, exchange filter excluded, malformed contracts, expired symbols and request-cap saturation. Only proven coverage can display complete.
5. Pick a verified listed symbol and expiry. Compare strike metrics with independent fixture calculations; assert no unsupported Greeks/market-wide claims.
6. Capture two timestamped futures quotes. Verify all four directional quadrants; repeated timestamps, contract rollover and missing OI must not classify.
7. Test 320, 375, 768, 960 and 1440 pixel layouts, keyboard, screen reader labels, high contrast and prefers-reduced-motion.
8. Assert read-only network behavior and no order/account mutations; verify direct backend auth denial and cross-tenant isolation.
9. Obtain independent legal/data-rights and trading safety review; keep live execution blocked until separate approval.
10. If release approved later, verify exact merge SHA, frontend/backend compatibility, real deployment, Cloudflare target, mobile acceptance and no backup/restore regressions.

## 8. Actual validation and delivery status

At document creation, source code and tests were added to an isolated branch using GitHub access. No successful local build, Vitest, Playwright, browser/device QA, end-to-end feed verification, independent review, live tracker write, merge, runtime deployment, published Cloudflare build or restored backup is established. Those remain blockers. Scope is an initial safe research implementation, not end-to-end parity for both upstream applications.


## 9. Additional 2026 compliance research and unresolved legal gates

Official sources checked on 2026-11-08:
- NSE Data Sharing & Usage Policy: https://www.nseindia.com/static/market-data/nse-data-policy
- NSE current algorithm trading service information (updated May 2026): https://betanseapi.nseindia.com/static/trade/platform-services-non-neat-decision-support-tools-algorithm-trading
- Zerodha Kite Connect terms: https://kite.trade/terms/
- Zerodha Kite Connect FAQ: https://support.zerodha.com/category/trading-and-markets/general-kite/kite-api/articles/kite-connect-api-faqs

Facts requiring release review:
1. NSE's policy governs display, dissemination, redistribution and non-display processing; redistribution is not automatically allowed by obtaining a market-data subscription. The actual subscriber agreement and intended end users determine permissions.
2. Kite Connect terms restrict public display, third-party redistribution, API rate limits, and usage of live market data for virtual/mock trading applications. An authenticated Cloudflare URL or a personal API subscription does not automatically authorize public product-wide market data distribution.
3. The broader Sterling application has simulation features. Whether those existing workflows combine real Kite data with virtual trading is a SEPARATE, UNVERIFIED legal risk that needs investigation. This new research module explicitly disables its broker data reads in Sterling's Simulation book; it does not certify other pre-existing modules.
4. NSE/SEBI retail algo framework includes broker/exchange implementation and approval requirements. Read-only analytics are not an algo order service, but later automated orders, shared access, customer-facing advisory functions or vendor operations may change regulatory status. Do not assume that copying an upstream hotkey trading terminal would be permissible.
5. Confirm permissions for each account, number of end users, feed, derivation, live quote display, subscription quota, remote access, retention, and backup before commercial release. The precise licence entitlements are UNKNOWN here.

Release acceptance: qualified legal review of source rights and market data, broker agreement mapping, exchange implementation standard applicability, and independent safety approval. No conclusion that Sterling is legally compliant has been reached.
