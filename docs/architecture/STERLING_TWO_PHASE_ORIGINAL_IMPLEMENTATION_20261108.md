# Sterling Phase 1 → Phase 2: original-functionality implementation contract

Date: 8 November 2026 · Workstream: draft PR #567 · Not a deployment or legal clearance

## Product decision

The existing Sterling KITE, mobile, broker, Signals, Terminal, Replay, Watchlist, Echo and Space experiences are the baseline. `Extended Version` defaults OFF. Turning it on reveals only independently authored additional Sterling research and the KITE/Enhanced choice for features that actually have two working implementations.

`Commercial Use` is nested inside Extended Version. The operator asked to defer the licensing/legal approval workflow until later; therefore it is **tracked but is not misrepresented as solved**. The feature implementation remains legally conservative now, not knowingly dependent on unapproved external app code.

### Order of execution

| Sequence | Phase | Deliverable / acceptance | Current evidence |
|---|---|---|---|
| 1A | Sterling baseline | Classic remains default; orders and risk guards untouched; mobile, media, settings and KITE remain functional | Source guards added; E2E unverified |
| 1B | Extended opt-in | Existing left icon bar collapses/expands only in Extended; settings switches persist by owner; search, deep links, Stellar and mobile hide Extended-only destinations when OFF | Source changed; tests authored, not run |
| 1C | Extended research core | All NFO/BFO active futures discovery, verified quote breadth, Cards/Heatmap, filters, temporary pins and exchange-by-exchange observed medians | Source implemented; broker QA unverified |
| 1D | Enhanced option analytics | KITE/Enhanced PCR and OI selection; valid provider data only; per-expiry metrics and dimensional strike chart | Source implemented; sample/coverage gates require end-to-end validation |
| 1E | Futures positioning | Consecutive timestamped price/OI snapshots, four positioning descriptions and quadrant plots, stale sample expiration | Source implemented; tests authored, not executed |
| 1F | Exchange completeness | Research-only BFO reader, explicit exchange provenance and separate NFO-only trading/risk reader | Source implemented; offline tests authored, not executed |
| 1G | Further parity | Authoritative NIFTY 50 and sector membership, time-aligned history, contract roll/basis, sector and flow detail, accurate historical replay, advanced IV rank/percentile/term structure (observed IV strike slice implemented), non-execution payoff/strategy research, broader support features | Not implemented; no claim of reference parity |
| 1H | Acceptance | Green CI on assigned runners, typed frontend, offline tests, mobile/device browser tests, broker auth/cache checks, independent risk review | Not verified; no merge/deploy permitted |
| 2 | Independent Sterling | Replace remaining third-party **application feature implementations** with original components and auditable specifications, build independent adapters, models, tests, UI and user workflows | Future phase, begins only after Phase 1 acceptance |

### Clean-room functional engineering

1. **Requirements boundary:** document user-observable capabilities, input/output behavior, formulas in public mathematical literature, and legitimate broker/exchange API contracts. Do not transcribe third-party source functions, proprietary UI drawings, screenshot artwork, bundle structures, branding, CSS, data fixtures, fonts or app copy.
2. **Independent design:** Sterling's implementation owner writes new state machines, domain models, components, test fixtures and designs against a separate Sterling requirements document. Prefer existing canonical Sterling interfaces over duplicating brokers or security authority.
3. **Provenance:** every feature has an origin classification, a public requirement/specification, a test oracle and the Sterling source/test paths. No unapproved external reference code may be vendored or dynamically fetched.
4. **Verification:** independent review checks source provenance and behavioral correctness, including failure cases, quote freshness, market/exchange isolation, tenant boundaries and incorrect claims of data coverage.
5. **Release:** licences of packages, assets, market-data feeds, broker API contracts and regulatory obligations are separate deployment gates. Rewriting code does not itself remove obligations or guarantee ownership of every dependency.

| Area | Source of authority / permitted implementation | Must not be introduced |
|---|---|---|
| KITE orders and account | Existing authenticated, owner-scoped Sterling broker path and fail-closed risk engine | Second order pipeline, unrestricted SELL, live-entry override, copied broker integration |
| Market quotes | Existing KITE read-only endpoints and source timestamps | Simulated values labeled live, feed redistributions without contractual permission |
| Mathematics | Independently written definitions and fixture-tested formulas | Code copied from the two reference repositories |
| UX and 3D | Original Sterling SVG/CSS and design tokens, accessible controls and reduced-motion fallback | Cloned upstream layout, icons, screenshot artwork or fonts |
| Legal/restricted feature module | Existing deny-by-default `licensePolicy.ts`, reference-only records | Installation of personal/noncommercial restricted application code without grant |
| Business/commercial use | External permissions and deployment approvals, not local UI switch | Claims that Commercial Use mode grants any rights |

## Highest-risk failure modes and mitigations

- **Mode contamination:** when Extended is OFF, all Extended-only modules and broker requests must be unreachable through saved views, keyboard command palette, mobile menu and direct events. Tested at route/router level; account/device E2E pending.
- **Source/data contamination:** BFO indices require BFO instrument master and BFO quote keys, with explicit `option_exchange:'BFO'` in the server response. An older/unlabelled backend response is rejected for BFO metrics. Existing NFO strategy/risk method remains NFO-only.
- **Incorrect inference:** no institutional flow, market depth or seller intent is inferred from price+OI quadrant heuristics. Exchange-split breadth is a *sample*, not a sector-wide median.
- **Stale results:** previously valid quotes and positioning classifications disappear once source age exceeds the declared limit; incomplete option chains cannot produce trustworthy aggregate PCR, OI walls or max pain.
- **Excessive broker requests:** manual ≤25-future batches for quote scans, no hidden polling; all instrument-master GET queries are gated behind Extended and an authenticated broker research session.
- **Regression/production confusion:** only draft PR source is modified. Required typecheck, offline tests and mobile/browser verification must actually run before any merge, backend restart or Cloudflare promotion.

## Current gaps (not parity-complete)

Authoritative index membership and sector classification, historical intraday/OI alignment, option writer evidence, options contract-size/exposure Greeks and assumptions, genuine aggregated order flow, advanced multi-leg payoff/breakeven, volatility rank/term statistics (original observed IV strike plot implemented), backtest proof and survivorship-free replay, event/participant data, alternate brokers, trade journals, education and per-feature alternative implementations still require separate original builds and test evidence.

**Stop condition:** no Phase 2 "complete/fully independent" claim until Phase 1 is accepted. Phase 2 cannot eliminate the need for licensed market data, software dependencies or commercial broker API contracts; it can remove reliance on unapproved third-party application implementation code.

**Execution policy:** LIVE broker routing remains NO-GO. SHADOW, Greeks fail-closed, SL/TP gates, tenant isolation and canonical SELL restrictions are preserved.

## Phase 1 checkpoint: Classic/Enhanced research API contract

Classic KITE must continue using `GET /api/v1/kite/option-chain` and its existing auto-updating React Query hook. Only Extended Sterling can call `GET /api/v1/kite/research-option-chain` via a separate account-keyed query. No frontend hook silently changes the Classic request to the research endpoint, and the original Classic endpoint returns only its original six fields. The Extended endpoint reports an explicit exchange and a versioned adapter capability, not independently exchange-certified quote freshness. Source mismatch, missing adapter, no current broker or unsupported BFO underlying must fail closed.

Additional Phase 1 deliverable: independently coded observed call/put IV smile by strike with SVG visual, keyboard-accessible strike inspector and exact missing-data gaps. No external chart source, fitting, demo quotes or implied-volatility rank is imported.

The left KITE rail in Classic remains the original nine destinations at 48px. The full collapsible navigation is exclusive to Extended.

Offline API contract, Classic/Extended navigation, account query isolation and volatility model tests were authored but have not executed. No release acceptance is claimed.


## Post-audit corrective checkpoint: research isolation and unknown Greeks

Source correction checkpoint (8 November 2026), draft PR #567 only:

- Futures Flow's component identity now includes the authenticated account and both NFO/BFO broker-master query update timestamps. Replacing the instrument universe remounts the local quote-comparison state instead of retaining comparisons across an updated contract listing.
- Each manual Futures Flow quote request obtains a new generation ID. A slower prior request cannot replace a newer snapshot.
- The Extended option-chain client no longer seeds research delta with the Classic heuristic. IV that is absent, nonfinite, negative or outside the admitted source range cannot be used as a model input. Extended response Greeks are `null` when no model-enriched observation exists; Classic's original response contract and shared trading reader remain unchanged.
- Added an offline regression case checking missing/nonfinite IV and unavailable research Greeks. Its presence in source is **not** evidence that pytest executed.

**Outstanding stop conditions:** Manual TypeScript/build/Vitest, backend tests, real authenticated NFO/BFO source acceptance, account switching, mobile/media E2E, backup-and-restore, independent security/risk and legal/data rights approval, deployed backend compatibility, and Cloudflare publication preflight remain unverified. CI/CD may be bypassed as an automation mechanism only with equivalent recorded manual release evidence. No merge, deploy, publication or live broker execution authorization is established by these source commits.
