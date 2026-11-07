# Phase 2 — Independent Sterling application-feature programme

Date: 2026-11-08  
Source branch: `feature/sterling-independent-research-phase2-20261108`  
Relationship: **parallel development**, independent of draft Sterling Phase 1 PR #567.  
Release status: **not accepted; no production integration or broker order authority**.

## Exact interpretation of the two workstreams

| Workstream | Development | Merge and release authority |
|---|---|---|
| Phase 1 — Classic + Extended Sterling | Complete functional parity and acceptance of the opt-in Extended research features without changing Classic behavior | PR #567 stays draft until running CI, independent safety review, real broker QA, mobile/browser acceptance, release compatibility and relevant permissions are independently verified |
| Phase 2 — Fully independent Sterling feature implementations | Build original application-level models, UIs, tests and documentation **now**, in a separate branch based on main | Phase 2 code stays isolated until Phase 1 contracts are accepted and the Phase 2 module has its own execution evidence, security review and source provenance |

These workstreams can **develop concurrently**. They cannot be **released concurrently merely because code was written**. Phase 2 cannot silently cherry-pick or depend on unaccepted PR #567 internals. Rebase/reconcile only after Phase 1 approval, and rerun all tests on the integrated immutable SHA.

"Independent Sterling-owned functionality" means original implementation of features and user workflows. It does **not** mean Sterling owns the mathematical facts, external market data, broker API, npm/Python dependencies, third-party trademarks, exchanges, or rights to copied third-party code. Feature specifications may be written from public behavior and first-principles formulas; restricted source, UI artwork, CSS, demo data and assets are not imported. Legal/data review remains a release condition, deferred in engineering prioritization but not waived.

## Module implemented in this parallel branch

### Independent multi-leg expiry-payoff laboratory

Paths:
- `frontend/src/features/independent-research/expiryPayoff.ts`
- `frontend/src/features/independent-research/expiryPayoff.test.ts`
- `frontend/src/features/independent-research/IndependentExpiryPayoffWorkbench.tsx`
- `frontend/src/features/independent-research/IndependentExpiryPayoffWorkbench.test.tsx`
- `frontend/src/features/independent-research/expiryPayoff.css`
- `frontend/src/features/independent-research/scenarioGrid.ts`
- `frontend/src/features/independent-research/scenarioGrid.test.ts`

**Inputs:** one user-entered underlying/expiry for all legs, explicit long/short call/put direction, strike, premium per underlying unit, integer contracts, units/contract, INR entry fee for every leg; optional scenario expiry price and separately specified finite chart maximum. Input is manually supplied, not authenticated or exchange-verified.

**Pure expiry model:** for underlying expiry price `S >= 0`, strike `K`, premium `P`, units `Q = contracts * unitsPerContract`, and explicitly entered total fees `F`:
- call intrinsic `max(S-K,0)`; put intrinsic `max(K-S,0)`
- long-leg P&L `Q*(intrinsic-P)-F`; short-leg P&L `Q*(P-intrinsic)-F`
- portfolio P&L is the exact finite sum of those leg P&Ls
- analyse piecewise-affine function on `[0, every distinct strike, +infinity)` for isolated roots and constant-zero intervals, best/worst expiry P&L and asymptotically positive/negative call-side slope; therefore **short naked calls show unlimited downside even if a finite chart is positive**
- user-specified chart range samples the pure model; never substitutes a finite plot boundary for an analytical loss bound

**Scope checks:** 1–16 legs, unique IDs, finite positive strikes, finite nonnegative premiums and fees, integer lots and units, aggregate unit cap, nonnegative underlying expiry price, numerical overflow checks and range-limited graph. Invalid or incomplete manual inputs produce no calculation or chart; no synthetic prices, default lots, default fees, or broker orders are created.

**Known limits:** expiration-only *intrinsic value*, not live mark-to-market, European/American exercise modelling, assignment, market depth, corporate actions, historical/replay simulation, opening/closing fills, liquidation margin, finance, tax, delivery, borrow, slippage or exchange fees beyond what the user explicitly enters. Declared underlying and expiry cannot be verified without a broker master. No strategy-selection algorithm or execution suggestion.

**Tests authored, execution pending:** call/put long/short, bounded debit and credit spreads, long straddle, iron condor, exact break-evens, signed fees/lot scaling, flat-zero ranges, unbounded tails, invalid inputs, finite chart restrictions and empty UI/keyboard controls. These do not count as successful tests until a real TypeScript/Vitest/browser runner executes them.

## Independent feature coverage / backlog

Status vocabulary: `SOURCE-ONLY` = authored and awaiting tests; `SPEC` = defined without an implementation; `BLOCKED-DATA` = trustworthy and legally suitable data unknown. None means accepted or deployed.

| Research surface | State | Next original Sterling contract and evidence |
|---|---|---|
| Deterministic multi-leg expiry payoff, break-evens, risk bounds | SOURCE-ONLY | Run model/UI tests; independent financial formula review and device QA |
| Strategy parameter templates, spreads, collars, straddles and condors | SPEC | Type-safe original template expansion with explicit broker lots/fees, never imply order approval |
| Exercise, assignment, physical settlement and capital/margin engine | SPEC | Jurisdiction/segment-specific contracts, independent financial review |
| Explicit expiry-price scenario matrix and per-leg attribution | SOURCE-ONLY | Tests authored; every scenario is entered by the operator, not inferred |
| Probabilistic scenario/stress model | SPEC | Separate intrinsic value from distributional shock/volatility models; rates, volatility and return assumptions require independent evidence |
| Greeks, IV calculation and theoretical premium | SPEC | Documented rates/dividends/time conventions, self-authored numerical solver, derivative tests |
| Implied-volatility smile/surface and rank | SPEC | Independent data/IV derivation with provenance, gaps and no fake completeness |
| NFO/BFO stock/contract master and roll calendar | SPEC | Canonical validated broker interface after Phase 1; calendar/expiry changes verified |
| Sector/index taxonomy and heat maps | BLOCKED-DATA | Authoritative time-versioned constituents/weights, rights and source timestamps |
| Price/OI positioning and genuine participant-level flow | BLOCKED-DATA | Time-synchronized provider records; price+OI is not a trade-side tape |
| Volume, PCR, OI walls, max pain, volatility skew, exposure metrics | SPEC | Original independent mathematics; complete/sampled chain labelling |
| Multi-timeframe chart, orderbook and depth UI | SPEC | Provider-entitled data, source freshness, no copied app artwork |
| Historical option replay and auditable backtests | BLOCKED-DATA | Time-aligned survivorship-aware historical options with provenance |
| Portfolio exposure, paper trades, journal and replay | SPEC | Separate read-only model, owner isolation and no broker write path |
| Research alerts, saved screens and audit exports | SPEC | Role-scoped persistence, rate limits, integrity and retention tests |
| Accessibility, mobile and responsive visualizations | SPEC | WCAG/keyboard/reduced-motion/real-device acceptance |
| Multi-workspace role and risk segregation | SPEC | Canonical Sterling auth, fail-closed roles and tenant tests; no new order pipeline |
| Broker parity beyond Kite | BLOCKED-DATA | Independently authorized adapters and their data/contracts |
| Independent security, backup and production acceptance | SPEC | Successful CI and independent tests, backup/restore and operational evidence |

This list is a **working gap inventory**, not a completed clone of another app.

## Integration and release dependency flow

```text
PR #567 / Phase 1 ----------> executed CI + broker/device acceptance
                                      |
                                      v
                               independent safety review
                                      |
                                      v
                           reviewed immutable SHA + main
                                      |
                                      v
                          controlled publish + verification

Phase 2 independent branch --> original source/tests + code provenance
                                      |
                                      +-- no imports from PR #567 unfinished code
                                      |
                                      +-- wait for Phase 1 contract acceptance
                                      v
                           reconcile/rebase and run Phase 2 tests
                                      |
                                      v
                        independent review + phased rollout
```

**Hard stops:** all Phase 2 research is read-only and explicitly separated from Canonical SELL, broker order placement, risk gates, global live switch, Greeks fail-closed and SHADOW execution mode. Do not merge automatically because CI reports a status; only *executed* passing jobs and independent acceptance can authorize production change. No local Cloudflare publication is possible from a GitHub source commit alone.


### Parallel scenario matrix — original model addition

`scenarioGrid.ts` accepts only 1–24 explicitly supplied, unique, finite nonnegative underlying expiry prices. It reuses the same audited pure expiry-payoff function for each leg and each scenario, then reports exact total P&L with individual leg attribution in a keyboard-accessible table; it does not use a probability distribution, historical shocks, generated percentages, or market quotes. Invalid strings (including blanks, negative, NaN, nonnumbers, duplicate prices, or excessive counts) are rejected rather than rounded or guessed. `scenarioGrid.test.ts` and the workbench UI test provide source-level regression coverage.

**Scope clarification:** The Phase 2 source is still **not exposed in a shipped app**. The UI can be integrated behind an explicit, reviewed independent research entry point only after Phase 1's authentication, theme, mobile/navigation and source-contract acceptance. Neither PR #568 nor a dashboard status certifies order execution safety, trade profitability, or operational production readiness.


## Whole-application independence is larger than option analytics

The initial payoff workbench is only the first **new original research module**. The user's full Phase 2 goal applies across Sterling, not just the two reference options apps. The following cross-workspace surfaces also require source provenance and regression acceptance; no entries below are marked complete merely because analogous screens may exist in main.

| Sterling surface | Phase 2 independent audit or implementation obligation |
|---|---|
| KITE workspace | Authenticated broker read-only data, positions, orders, risk-state displays, existing signals, original option chain, PCR, watchlist, instrument panel, terminal, replay, alerts and settings |
| Snapback / Gamma-Unwind / SuperTrend / EMA | Independent signal data contracts, deterministic evaluation, regression fixtures, time alignment, no profit certification, live routing prohibited |
| Echo radio | Station catalogue/source permissions, play/pause/queue, stream fallback, delisting, volume, audio quality/equalizer and keyboard/touch handling |
| Space television | Channel catalogue/source permissions, guide/EPG lifecycle, delisting, player error recovery, fullscreen/touch and mobile playback |
| Profile, workspaces and themes | Identity and owner-scoped settings, circular avatar, light/dark themes, accessibility, icons/assets inventory, modal focus and persistence |
| Mobile shell | Header, bottom navigation, route restoration, modal touch containment, responsive tables, offline/stale indicators and performance |
| Notifications and Telegram | Authenticated event source, deduplication, retries, click-through, delivery reconciliation and tenant isolation |
| Security / compliance | Credentials, API authn/authz, row isolation, rate limits, fail-closed deployment, backups and tested restore, budget/spending controls |
| Hosting / release control | Immutable SHA, backend/UI compatibility, CI/Travis executed gates, local process health, Cloudflare publication provenance and rollback |
| Advanced original research suite | All F&O, BFO source chain, expiry payoff, stress matrix, IV/Greeks, sector, options flow, historical studies, portfolio, backtest and journaling |

For every artifact, future acceptance must capture `source owner → inputs → permitted data rights → state/side effects → tests → signed reviewer → immutable release SHA`. Missing evidence is **UNKNOWN**, not "independently owned" by declaration. Reusing existing Sterling's canonical execution and security infrastructure is intentional; building an unrelated second broker/order system would be a safety regression.

**Parallel development restriction:** Phase 2 can add isolated, original functionality while Phase 1 CI is blocked, but integration of any new navigation/workspace/media flow must wait for a validated Phase 1 baseline to avoid two simultaneous changes to shared production surfaces.


## Phase 2 continued implementation and independently executed module tests — 8 November 2026

**More original functionality added to this parallel workstream:** `payoffTemplates.ts` provides six selectable, detached option leg-direction structures; the standalone React workbench offers a pattern selection and a non-destructive confirmation step before replacing manually entered data. These patterns define only call/put and long/short positions: strike, premium, lot size, contract quantity, fee, exchange and execution action are not provided or inferred. Structure names require independently verified actual strike ordering and common underlying/expiry before use as finance research.

**Hard financial-mathematics repairs:** the payoff engine now uses exact decimal-to-8dp fixed-point BigInt arithmetic for entered INR prices, premiums and fees, rejecting inputs requiring higher precision. Former false-zero profit intervals from `0.1+0.2-0.3` decimal cancellation are eliminated. Zero-profit ranges are first merged and then excluded from isolated break-even points. Internally generated chart coordinates quantize to the 8dp research grid; manually supplied inputs are never silently rounded. Small real losses are rendered with enough decimals to avoid `₹0.00` mislabelling. Underlying identifiers containing only spaces fail validation.

**Actual isolated-source test evidence:** see `docs/qa/phase2-payoff-isolated-validation-20261108.md`. In an isolated Simular Box test workspace using Node 24.21, TypeScript 5.9.3 and Vitest 5.0.3, `tsc --noEmit` and the 34-test suite across four Phase 2 source test files **executed successfully**. Includes a deterministic 80-portfolio adversarial property sweep. This is stronger than authored-but-unrun tests, but it does **not** establish full Sterling TS7 compatibility, GitHub PR CI, deployment readiness or independent financial and security acceptance.

Phase 1 PR #567 remains the integration prerequisite. This PR is deliberately not connected to the production navigation, broker session, trade execution or Cloudflare publisher; Phase 2 remains incomplete, draft and unmerged.
