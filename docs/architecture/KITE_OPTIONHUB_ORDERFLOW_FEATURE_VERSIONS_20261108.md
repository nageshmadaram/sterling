# Sterling Feature Versions — three-way capability comparison and engineering decisions

Date: 2026-11-08 IST · Target: draft PR #567 · Source-only, not yet build-verified

## Method: what “best” means

Compare three inputs for **every feature**: (A) existing Sterling KITE behavior in main; (B) publicly documented Option Hub feature/interaction design; (C) publicly documented Order Flow feature/interaction design. When available, evaluate actual target code and reference feature boundaries. **Do not copy** either reference repo's original code, UI, datasets, artwork or documentation into Sterling. “Sterling Enhanced” is an independently engineered option, never an embedded third-party build.

Decision hierarchy:

1. **Legal eligibility:** original code, correct attribution if required, permitted data usage, no proprietary third-party redistribution. A disallowed direct transplant is ineligible regardless of perceived quality.
2. **Execution safety / tenant isolation:** preserve KITE canonical execution and fail-closed controls; do not create duplicate brokers, orders, stops or bypassable UI flags.
3. **Mathematical and data quality:** exchange date/time, provenance, completeness, stale state, model conventions, Greeks contract multiplier, correct null behavior, source timestamps and reproducibility.
4. **Functional completeness:** actual working feature surfaces, not promised README feature count.
5. **Efficiency:** bounded exchange data, broker quota, deterministic state, cache invalidation, device responsiveness.
6. **Usability:** screen-reader controls, mobile layout, original dimensional graphics, opt-in settings and familiar Sterling design.
7. **Maintainability:** authoritative configuration, fixtures, unit/E2E coverage, independent review and release evidence.

No numerical ranking is assigned without comparable, reproducible tests. “Reference strength” below means a documented feature concept, **not** verified superiority.

## Per-feature decisions

| Functional feature | Existing Sterling / KITE | Option Hub reference | Order Flow reference | Sterling selection | User-selectable now? |
|---|---|---|---|---|---|
| Overall application shell | Existing KITE/Stellar workspace, access/tenant controls | Route registry, page cards | Focused single-board shell | **KEEP KITE** authority/navigation | No |
| Expand/collapse left menu | Existing Stellar and classic rail | Sidebar + command palette | Single-board nav | **UPGRADE KITE** original rail | No separate app fork |
| Dashboard and index cards | KITE dashboard, market and account context | Dashboard with index summary | Sector-wide board | **KEEP KITE**; optional independent market research board later | Not yet |
| Watchlist persistence | KITE account/watchlist tools | Watchlist overview | Stock pinning | **KEEP KITE** persistence/identity | Not yet |
| Market/earnings calendar | No equivalent verified | Events calendar | None documented | **DESIGN NEW** licensed event service | No; pending |
| Option chain | KITE instrument/chain view | Strike/Greek filters, 0DTE | Per-stock options panel | **KEEP KITE** broker data; enhance research display | **Yes**: KITE OI view / Enhanced |
| OI totals and call/put walls | KITE OIView, PCR desk | OI analysis, walls | Per-name writer zones | **HYBRID** broker data + independent visible-strike math | **Yes**: KITE / Enhanced chain |
| PCR | KITE PCR desk (session grid) | Per-expiry PCR and history | Relevant per-stock positioning | **KEEP KITE DEFAULT**, offer Enhanced expiry-specific alternative | **Yes** |
| Max pain | KITE instrument-chain footer | Max-pain curve | Writer zones | **UPGRADE** conservative visible-strike calculation | Within Enhanced chain |
| “All” F&O universe | KITE symbol search, not full-universe certificate | F&O screener | All F&O switch | **ENHANCED DEFAULT** discovery; KITE search remains option | **Yes** (different coverage) |
| Futures price and OI quadrant | Broker futures quotes available | Futures build-up/rollover | Four price/OI classes | **BUILD ORIGINAL** timestamp-validated flow | Enhanced-only; no KITE equivalent |
| Whole-market flow timeline | Existing individual signals/market data, no verified whole-market tape | Options flow | Synchronized futures curves, tunnels and tiles | **DESIGN NEW** licensed feed + validated history | No; pending |
| Sector medians/split | Existing KITE index context | Dashboard markets | Sector medians, breadth | **DESIGN NEW** licensed metadata and quorum rules | No; pending |
| Stock hover/pin drilldown | KITE chart/instrument detail | Contract detail | Flow detail with source rationale | **KEEP KITE CHART**, enhance from real futures/OI | No; pending |
| Futures roll/basis | Historical data endpoints | Futures rollover | Futures snapshot/day path | **DESIGN NEW** time-aligned rolling series | No; pending |
| Intraday price and OI history | Kite historical and quote; gaps unverified | Option chain history | 1m/5m drilldown | **KEEP KITE PROVIDER** with source freshness, never reconstruct synthetic intraday as genuine | No |
| GEX/DEX/VEX/CEX | Existing KITE Greeks hard gate | Gamma and exposure surfaces | OI zoning, no exposure engine | **RESEARCH NEW** verified sign/multiplier conventions; never alter hard gate | No; pending |
| IV rank/percentile/term curve | KITE quotes and pricing code | Volatility tools | No equivalent | **RESEARCH NEW** Black-76/BSM comparative fixtures, risk-free/dividend inputs | No; pending |
| Straddle/strangle/0DTE | Existing KITE options tickets/charts | Expiry/straddle research | Per-name strike zones | **BUILD ORIGINAL** analytics without broker order actions | No; pending |
| FII/DII positioning | Existing reporting scope unknown | Participant-wise datasets | Sector-weighted sentiment | **RESEARCH NEW** official legally licensed lagged data | No; pending |
| Strategy builder/payoff | KITE order surfaces, trade rules | Multi-leg payoff builder | Not an execution feature | **BUILD ORIGINAL RESEARCH**, separate from canonical SELL | No; pending |
| Optimizer | Existing Sterling strategies, no verified parity | Strategy ranking & budgets | No optimizer | **KEEP KITE RISK ENGINE**, design independent offline-only analyzer | No; pending |
| Backtest/replay | UnifiedBacktest, replay contracts | Historical backtest | Recorded-session replay | **KEEP KITE/STERLING REPLAY**; add rigor, bias controls, source attestations | No; pending |
| Trading/order placement | KITE authenticated canonical order engine | 1Cliq beta, Dhan-specific server | No orders | **KEEP KITE ONLY; EXCLUDE upstream execution** | **Never** by research version |
| Protective SL/TP/kill switch | Sterling fail-closed authority, NO-GO live routing | Beta exit alerts/arming | No orders | **KEEP KITE ONLY**; cannot be changed from Feature Versions | No |
| Broker session and credentials | Sterling existing Zerodha Kite | Multi-broker key vault | Optional Upstox/HTTP provider | **KEEP KITE CANONICAL**, adapters only after independent security review | No |
| Trading fees/margin | KITE broker fields/charges | Calculators | No equivalent | **KEEP KITE** source, benchmark offline models independently | No |
| Positions/orders/P&L | KITE account-scoped and guarded | Positions, journal/paper | No orders | **KEEP KITE** | No |
| Alerts/Telegram | Existing Sterling delivery | Price/IV/OI alerts | Flow names/conviction | **KEEP KITE** delivery; future read-only derived alerts require validated source | No |
| Journal | Existing tracking / unknown journal parity | Trade journal | No equivalent | **DESIGN ORIGINAL** without copying trade records | No; pending |
| Learning | Sterling help | Learning modules/quizzes | In-product guide | **ORIGINAL EDUCATION** using non-copyright material | No; pending |
| Source labels and freshness | Existing KITE statuses; new strict checks | Live/delayed/sample | Demo/recorded/archive annotations | **UPGRADE** explicit original provenance. Never silently use sample prices. | Applies to Enhanced |
| Mobile responsiveness | Sterling existing mobile layouts | Documented mobile screenshots | Documented phone layout | **KEEP STERLING TOKENS**, add responsive native graphics and acceptance | No |
| Dimensional flow charts | Original Sterling styling/plots | Chart-oriented research | Tunnel + scatter visual concept | **BUILD ORIGINAL SVG/CSS**, no copied design assets | Enhanced-only |
| Data licensing | Existing Kite/NSE contractual rights must be verified | Personal Use Licence | PolyForm Noncommercial | **NO DIRECT EMBEDDING**; independently written logic + separate feed rights | Not a toggle |

## Available Settings → Feature Versions controls (draft implementation)

1. **PCR / put-call positioning:** KITE PCR desk (default) vs independent Enhanced per-expiry chain metrics. This toggles the actual PCR navigation, not a cosmetic badge.
2. **OI / chain:** KITE existing OI view vs independent Enhanced chain/OI research. Both use the existing authenticated broker data pipeline. Original KITE view may have an unrelated historical placeholder behavior; the Enhanced wrapper blocks it when the chain has not returned valid expiries.
3. **F&O discovery:** KITE existing instrument-search/quotes/watchlist vs Enhanced full-futures discovery (not identical functionality). Default Enhanced inside Options Intelligence because native KITE has no equivalent certified 'All' roster.
4. **Futures positioning:** Enhanced only. The KITE radio is disabled and accurately explains no equivalent exists.

Preferences are stored in the existing Sterling ExperienceOptions payload, normalized on read and synchronized through the established owner-scoped account preferences mechanism. An invalid or historical selection fails back to a valid version. Research display selection **never** alters live-entry, route authorization, broker credentials or kill-switch state.

## Unverified acceptance gates

- [ ] TypeScript build, Vitest component/model/store suite and Playwright navigation coverage.
- [ ] Account switch/query cache invalidation and service role boundaries for both versions.
- [ ] Confirm KITE OI fallbacks do not display placeholder/synthetic data when chain unavailable in the new research surface.
- [ ] Validate KITE discovery only claims instrument search and Enhanced completeness only after both exchange listings are validated.
- [ ] Test settings persistence through sign-in/sign-out, cross-device preference hydration, no lost outbox writes.
- [ ] Keyboard, collapsed nav, high-contrast theme, mobile 320–1440px, reduced-motion QA.
- [ ] Independent legal and licensed market-data review.
- [ ] Independent reviewer, green required CI and deployment compatibility before merge.
- [ ] Maintain draft PR and NO-GO live execution.

This matrix is a **feature-selection specification**, not a claim that the complete Option Hub or Order Flow apps have been ported or that any trading feature has better predictive performance.

## Continuation correctness checkpoint — 8 November 2026

- Confirmed GitHub Actions CI runner-assignment issue for PR head `2d4ba495...`: CI jobs emitted `runner_id=0` and no executed steps, so those failures cannot be attributed to code/test defects without runner evidence.
- Removed PCR/chain selection coupling by adding an explicit route context: `researchSurface='pcr'` selects the PCR preference, while `chain-oi` and `instrument-oi` select the chain preference. Per-feature choices remain independent when mixed.
- Original KITE PCR **and KITE Open Interest** now remain defaults for existing equivalent features. Enhanced F&O remains default **inside Options Intelligence only**, where no equivalent all-underlying inventory exists.
- Explicitly opted the non-order `InstrumentPane` **Open Interest** tab into a selectable Enhanced view, but left the order-capable **Option chain** and **OI Change** tabs KITE-only. Do not silently remove a trading control or change an execution surface because of a research variant.
- Never infer a valid underlying from an NFO/BFO options/futures contract for Enhanced analytics; no other symbol is substituted. The UI says why it cannot render that alternative.
- Fixed missing-leg arithmetic: a missing call or put leg is unknown, **not zero OI**. Such returned chains cannot produce trusted PCR, walls or max-pain metrics. Explicit zero is still supported.
- The new branch contains unit tests for independent routing, missing-leg rejection and preference-storage persistence, but TypeScript/Vitest/Playwright have not actually run successfully, and browser/server account-sync has not been E2E verified. All merge and release gates remain pending.

## Commercial Use and restricted-component isolation — 8 November 2026

**New Settings toggle:** `KITE → Settings → Feature Versions → Commercial Use`.
`commercialUseEnabled` is persisted in Sterling's owner-scoped `sterling.experience.options.v1` alongside existing per-feature KITE/Enhanced preferences.

### Hard engineering distinction

- **Commercial mode enabled** means the application intends commercial use and must disable every *registered feature module* with a third-party licence that lacks recorded commercial integration permission. The requested mode never alters broker/risk controls.
- **Commercial mode disabled** does **not** grant a right to include, rehost, redistribute, modify or commercially exploit either MrChartist reference application. Even personal incorporation must have permission under its actual licence and usage terms; absent a recorded integration grant, modules remain blocked.
- **Independently implemented Sterling Enhanced** features are original local code and have no imported Option Hub/Order Flow source, CSS, fonts, branding or replay data. They remain present in either mode, but **this is not proof that broker/exchange data use, a derivative idea, or all unrelated package/asset rights have been cleared**.
- **All software is licensed** in a technical sense. This switch is specifically designed to restrict incompatible, unapproved or restricted third-party feature integrations, not remove permissively licensed dependencies that lawfully allow the intended use.
- A central `frontend/src/store/licensePolicy.ts` registry has explicit `implemented` versus `reference-only` status, Sterling-original versus third-party origin, and **recorded written personal/commercial integration grants**. Missing record, unknown ID, missing grant or reference-only entry = **DENY**. Both MrChartist bundles are reference-only and denied in **both** modes.
- The PCR entry, Open Interest instrument view and Options Intelligence All/Chain/Futures pages resolve license-eligible implementations before rendering. If a selected variant becomes disallowed, the router uses a permitted counterpart; if neither is permitted, it displays an explicit block instead of silently using forbidden software. Feature preference is preserved for restoration if eligible later.
- The frontend check is **not a security boundary**: any future protected backend feature must also enforce licensing and role checks on the server and on non-UI consumers. No new third-party licensed runtime is permitted to ship until independent legal review and explicit grant evidence.

### Newly implemented All F&O slice (original Sterling)

- `marketSnapshot.ts` derives strictly *observed* futures price change from current Kite provider-timestamped last price and explicit previous close; quote OI must be a nonnegative safe integer. No arbitrary simulated prices.
- `AllFuturesBoard.tsx` adds an interactive responsive **All F&O breadth board** with observed advancers, decliners, flat count, median percentage move, top/bottom *observed* names and market tiles. Quote fetches are manual batches of ≤25 instruments, reusing canonical authenticated KITE GET. Freshness bound is 5 minutes, and missing/stale values remain excluded.
- Coverage is marked **partial** unless instrument listings pass the established list checks **and** every listed future was attempted and returned a current validated observation. This is a snapshot, not a continuous feed or actual trade-side order-flow tape.
- Original module source and responsive CSS were committed. The linked unit tests were authored but have **not** executed; no validated end-to-end parity with either upstream's All view is claimed.
- Neither the user-selected licence mode nor the new breadth board creates broker order routing, background polling, exchange-data redistribution or automation.

### Additional independent approval gates

1. Verify every third-party installed dependency, icon, font, image, data feed, dataset and bundled asset against commercial-usage terms, including existing Sterling code outside this research module. Store provenance, licence version and written grants in a reviewable SBOM.
2. Confirm actual distribution/hosting model and vendor agreements (Zerodha Kite Connect, NSE/BSE, other broker feeds) before commercial exposure or redistribution; this toggle does not change provider contracts.
3. Introduce server-authoritative access-denial for any future protected backend integration. Do not rely on localStorage or hiding a tab.
4. Validate per-owner persisted toggle across login/account changes and different devices without losing unrelated settings.
5. Run actual TypeScript/Vitest/browser/mobile accessibility and functional tests on assigned runners. No-runner GitHub Action check failures are not application-test results.
6. Legal counsel must approve integration, commercial operation and intended target jurisdiction before representation of legal compliance.

**Delivery status:** Draft PR #567 only. Source implementation is not merged, deployed or legally certified; live broker order execution remains NO-GO.

## Follow-up deep-audit admission gap: BFO option-chain support — 8 November 2026

Audited `backend/app/api/v1/endpoints/kite.py` and `backend/app/services/exchanges/kite/client.py` in the existing main branch. The option-chain API resolves some BFO index metadata but `KiteClient.get_option_chain` **always loads the NFO instrument master, selects only `NFO-OPT`, and requests `NFO:` quotes**. Consequently, SENSEX/BANKEX BFO-only futures discovered by the All F&O listing cannot be represented as BFO option-chain, PCR, wall or max-pain coverage under this adapter. That is a **confirmed backend capability gap**, not a reason to synthesize results.

Source-only mitigation committed in this draft:
- `model.ts:isBfoOnlyResearchUnderlying` detects independently verified BFO-only futures underlyings in the loaded universe.
- `OptionsIntelligencePane` suppresses its otherwise misleading broker option-chain request and displays an explicit unsupported-BFO explanation. BFO futures breadth and original quote sampling remain available.
- Unit test documents the guard. This does **not** implement BFO chain parity. It will require a separately reviewed canonical client/server extension with exchange-correct instrument lookup, expiry and quote naming, proper test fixtures, and preservation of execution/Greeks hard gates.

The original All F&O board also now supports retrying only failed or expired sampled futures quotes; valid observations are preserved. CSS/accessibility for tile list items was corrected. Tests were authored but not run.

**Current evidence:** no assigned GitHub Actions runners for tested PR heads; TypeScript, Vitest, broker validation and device E2E remain UNVERIFIED. PR remains DRAFT, unmerged, undeployed, unpublished.

## Extended Version parent switch — 8 November 2026

The operator clarified that **Classic Sterling is the unconditional default** and that commercial-use configuration belongs **inside Extended Version**, never beside it when the extended layer is off.

- `extendedVersionEnabled=false` by default. Existing trading flows, KITE research views and Classic 48px left rail remain authoritative. Extended-only Options Intelligence navigation is excluded from the rail, Stellar/mobile navigation, command palette, homepage/default selection and deep-link admission.
- `KITE → Settings → Feature Versions` always exposes the **Extended Version** parent checkbox so the operator can enable the additional research layer.
- **Only when Extended Version is on** does React mount the **Commercial Use** checkbox, restricted-reference inventory, independent KITE/Enhanced radio choices, Futures Flow details and reset controls. This is not merely CSS hiding. The account preference status remains visible in both modes.
- Turning Extended Version off does **not clear** a previously selected Commercial Use restriction or stored KITE/Enhanced choice. They are dormant for extended research while Classic remains active; re-enabling Extended restores both preferences. Unapproved third-party modules remain unavailable regardless of mode.
- Original Sterling view selection is resolved centrally when Extended is off, even if an earlier saved preference requested Enhanced. No broker execution permissions or data-distribution rights are changed.
- Regression sources added for initial hidden Commercial Use controls, visibility after opt-in, persistence across opt-out/re-enable, original research routing, and Classic navigation settings visibility. CI and browser/mobile execution remain unverified.

**Legal qualification:** The extended switch does not authorize embedding personal-use or PolyForm Noncommercial code. A commercial-use restriction is not a blanket commercial clearance for Sterling's broker/data/other dependency obligations.

**Release state:** Draft PR only. TypeScript, Vitest, Playwright, authenticated account preference round-trip, security review, and legal validation must pass before merge or publication.


## All F&O market-board continuation and flow freshness — 8 November 2026

Engineering changes committed to draft PR #567 in this continuation:

1. **Scope-consistent All F&O:** The existing exchange/search filters now feed both the futures list and the quote-breadth scanner. A BFO-only view no longer scans NFO quote keys or publishes a cross-market denominator. Scanned observations are retained across scope switches, with progress and medians recalculated for the selected scope.
2. **Original visual market analysis:** Cards/Heatmap switch, observed exchange-split NFO/BFO medians and up/flat/down bars, per-symbol temporary pin/unpin and Pinned-only focus. Pins are held only in the account-remounted research component, never written into another account or broker watchlist. Each heatmap tile is sourced from the same verified broker future quote and prior close as its corresponding card; color does not imply institutional flows.
3. **Data coverage:** Filtered scope never claims complete exchange-wide coverage. The full-market completeness indicator is gated on receiving both validated exchange listings, observing all selected full-list contracts and having fresh usable provider timestamps. Missing/expired quotes remain excluded.
4. **Account and mode boundaries:** Both NFO and BFO instrument master queries now require Extended Version, an authenticated broker research view, and the user-selected Enhanced F&O version. Original broker order paths and Classic Sterling remain unchanged.
5. **Freshness of positioning:** `FuturesFlowPane` removes displayed quadrant/table classifications after the last source-timestamped quote exceeds the existing freshness window (within the periodic clock refresh). `isVisibleFlowComparison` also requires the displayed comparison's end timestamp to equal the latest accepted source quote's timestamp. No stale classification may remain labeled current.
6. **Tests authored:** `AllFuturesBoard.test.tsx` covers exchange-scoped quote URLs, Cards/Heatmap switching, temporary pins, filter switching without stale count leakage and no demo observation. `marketSnapshot.test.ts` covers observed exchange grouping; `futuresFlow.test.ts` covers expiring classifications and timestamp identity. Source was committed but no successful local or CI execution occurred.

Known restrictions deliberately not represented as completed: authoritative NIFTY 50 index membership, sector taxonomy and medians, participant/order-side flows, broker-native option writer conviction, historical replay, BFO option-chain adapter, paid/hosted market-data use, and all upstream app capabilities. These require independent source and acceptance evidence before claims of parity.

Implementation remains frontend GET-only, in Extended Version opt-in, with broker live execution NO-GO and draft source unmerged. Third-party licensing review is **deferred by user** and remains an unresolved release prerequisite rather than a blocker to original offline research development.


## Phase 1 → Phase 2 decision and BFO source-only adapter (8 November 2026)

The latest user priority is **complete Classic Sterling and Extended Sterling first; only then begin full independent Sterling feature implementation**. See `docs/architecture/STERLING_TWO_PHASE_ORIGINAL_IMPLEMENTATION_20261108.md` for explicit acceptance gates and gaps.

**Clean-room rule:** no copied Option Hub or Order Flow source, UI assets, fonts, logos, fixtures or commercial software bundles. Original Sterling calculations and visuals are implemented using existing authorised KITE data paths and their own tests. External software and market-data permissions remain separate release gates. A rewrite does not guarantee that every use is legally cleared.

**BFO historical audit superseded for this draft only:** an earlier checkpoint correctly found that the deployed/current main broker adapter is NFO-only. The new *unreleased* draft now introduces `KiteClient.get_research_option_chain` with an exchange-correct BFO instrument master and quote key path, while `KiteClient.get_option_chain` remains NFO-only for existing risk/trading callers. The original `GET /api/v1/kite/option-chain` endpoint now retains the **exact Classic response shape and NFO-only reader**. A separate authenticated `GET /api/v1/kite/research-option-chain` endpoint exclusively uses the exchange-correct research reader, returning `option_exchange` plus `research_adapter_version: 1`; this is adapter capability metadata, not proof that every quote is fresh. The Extended research UI rejects BFO data from unlabelled/old or contradictory backend responses; the original KITE OI view remains unverified for BFO. BFO research rejects missing/invalid OI rather than converting it to zero. No new broker write endpoint or trading authority was added.

**Offline regression sources** `backend/tests/test_kite_option_chain_research_exchange.py` verify correct BFO and NFO quote/master selection, unchanged NFO trading API, missing/invalid OI, and endpoint routing. Frontend model tests verify BFO exchange metadata is required. **These tests have not executed on a functioning CI runner and do not establish live BFO availability or broker/exchange permission.** Add authenticated session, actual BFO provider data, Greeks/multiplier, role/tenant and UI E2E verification before acceptance.

**Project release guard:** this PR stays draft, unmerged, unpublished, and live execution remains NO-GO. Deferred licensing review must be revisited before commercial release or distribution; it cannot be satisfied by the Commercial Use checkbox alone.

## Latest Phase 1 segregation and original volatility feature — 8 November 2026

**Classic/Extended regression corrected:** the research introduction previously modified the same `/option-chain` endpoint consumed by native KITE views. That violates the explicit "Classic as is" requirement. The latest draft isolates Enhanced research in `/research-option-chain`, restores the Classic endpoint's original 6-key response shape and unchanged `useKiteOptionChain` hook, and adds a dedicated `useKiteResearchOptionChain` client with broker-account-scoped query keys, no automatic quote polling, and fail-closed adapter/venue validation. The reader `get_option_chain` remains NFO-only for strategy and risk callers. A missing research adapter produces HTTP 503 rather than falling back to unverified Classic data. Response `research_adapter_version: 1` confirms the server contract, **not real-time validity of every market quote**. SENSEX direct entry expects BFO based on Sterling's existing index configuration, even before loading the F&O master.

**Original researched capability:** `volatilitySmile.ts` and `VolatilitySmilePane.tsx` visualize the returned strike-level call and put IV for an authenticated Enhanced chain expiry. Values must be positive finite IV percentage points; zero, missing, implausible or invalid values remain unavailable. The original SVG plot breaks at missing points rather than interpolating/fitting data; a keyboard-accessible strike selector exposes exact reported observations. This is **not** IV rank, percentile, an implied-volatility surface, Black–Scholes price invention or trading advice. CSS is responsive; model tests are authored.

**Classic navigation regression corrected:** the main branch's original nine-item 48px activity rail was being replaced by the complete navigation list even while Extended was OFF. Classic now uses the exact original nine nav IDs and labels. Only Extended enables the complete nav and its collapsible 230px option. A dedicated test covers both states and restoring the stored expanded choice when Extended is re-enabled.

**Evidence still pending:** Python backend and frontend typecheck/Vitest (including newly added API, research hook, IV model and rail tests), mobile/device browser QA, actual NFO/BFO broker quote results, owner/account switch and independent review. No changes have been merged, deployed or published and broker execution remains blocked. This update supersedes earlier historical statements suggesting BFO support was added to the shared Classic endpoint.


## Full broker-master enumeration and source-time correction — 8 November 2026

**Root-cause / corrected path:** `GET /api/v1/kite/instruments?query=FUT&limit=10000` is *text search*, and `count=len(rows)` reflects only returned records, not the number of eligible contracts in the master. A response below its cap could still be incomplete. Enhanced now uses the separately authenticated `GET /api/v1/kite/research-futures?exchange=NFO|BFO` backed by `KiteClient.get_research_futures_universe`; each response enumerates all FUT segment rows from a cached broker instrument master without text-search ordering or truncation, and exposes explicit `exchange`, `source`, `listing_scope`, `master_rows`, `count`, `instruments`. The client refuses the full-snapshot label unless both venue responses match that contract and all returned FUT rows validate. This establishes coverage **relative only to the returned broker instrument master**, not an independently verified NSE/BSE census. Existing Classic instrument search remains unchanged. Both venue caches are keyed by the selected broker account.

**Vendor schema reality:** Zerodha's Kite Connect v3 instrument documentation shows NFO FUT rows may have an empty `name` column. In those cases, Sterling derives an underlying only from a FUT contract symbol whose encoded two-digit year and month agree with the broker's exact expiry (e.g. `NIFTY26NOVFUT` ↔ `2026-11-26`). Unrecognized/mismatched symbols fail validation, not heuristic name substitution. The same official documentation says that the daily instrument-master `last_price` is not real-time; Sterling does **not** use it as a research market quote. Reference: https://kite.trade/docs/connect/v3/market-quotes/.

**Research option quote freshness:** The original KITE option-chain method populated `last_updated_ms` with server receipt time and remains unchanged. The separate Extended reader now requires the documented `GET /quote` source `timestamp`, parses ISO/IST strictly, rejects missing/invalid/older-than-5-minute or future-dated observations, rejects missing/unusable OI and nonpositive LTP, and preserves the provider's actual timestamp in `OptionSummary.last_updated_ms`. The Extended endpoint reports `oldest_quote_timestamp_ms`, and the frontend independently expires the entire Extended OI/IV snapshot after five minutes, with an explicit manual refresh control; React Query cache age alone is not evidence of quote age.

**Implied-volatility qualification:** The current Kite Connect v3 full quote response documents `timestamp`, LTP, `oi`, market depth and OHLC; it does **not** document an `implied_volatility` field. The Sterling original IV-smile component intentionally shows no measured IV when that field is missing or invalid. This chart is an implemented visualization/model but is **not yet a guaranteed populated live IV feature**. A valid independent IV data or transparently calibrated premium-implied model (with rates, dividends, contract conventions and independently tested assumptions) is a remaining Phase 1 gap—not something that may be fabricated.

**Acceptance evidence:** New offline Python tests cover futures enumeration, BFO/NFO venue isolation, missing auth, missing master, invalid exchange and provider source-time rejection. Frontend tests cover the full-master provenance contract, blank futures names/YY-MMM-expiry matching, invalid row scope, source quote expiry, IV missing-data gaps and account selection. Actual pytest, TS/Vitest, browser/mobile, authenticated broker and independent review remain **unexecuted or unverified**. No merge or Cloudflare deployment.


## Broker instrument-name contract audit (8 November 2026)

The official Kite instrument master permits an empty `name` field on options as well as futures. The new **research-only** option-chain reader now uses the provider's name if populated. If it is empty, it accepts an option row only when the *complete monthly* `UNDERLYING + YYMMM + STRIKE + CE/PE` symbol matches the broker instrument expiry, strike and side exactly. It excludes ambiguous prefix matches such as SENSEX/SENSEX50, mismatched expiries/strikes and unknown weekly symbol conventions. No generic substring or ticker-prefix inference is used. The original trading/risk NFO reader is unchanged. Regression tests include empty-name BFO CE/PE, exact symbol identity, expiry mismatch and prefix ambiguity.

This is a deliberately partial **monthly-only** fallback. Additional weekly contracts and historical symbol variants are not claimed supported until their actual broker master format is independently verified with fixtures; missing records still cause metrics to fail closed. Zerodha's published instrument sample contains empty-name option/futures rows: https://kite.trade/docs/connect/v3/market-quotes/.

### Conditional release instruction

The operator requests **merge and deployment only when Phase 1 is complete**. PR #567 remains draft. A release-ready state requires verified tests actually executed by CI runners, authenticated KITE/NFO/BFO fixtures, owner/account/permission checks, Classic/Extended UX and mobile/media acceptance, backend/frontend release compatibility, backup/restore evidence, independent risk/security review and deferred legal/data-distribution checks. Broker live-entry remains OFF/NO-GO. An hourly release-readiness automation watches current PR head and gate evidence; it is not an automatic merge or local Cloudflare publisher.
