# Sterling Phase 2 — independent feature implementation tracking

Stable work item: `pending:sterling-independent-research-phase2-20261108`  
GitHub workstream: draft PR #568, `feature/sterling-independent-research-phase2-20261108`  
Upstream dependency: draft Phase 1 PR #567, but **no source or runtime imports from it**.  
Tracking: source-only; authenticated KITE To-do runtime not available in this session.  
Live broker orders: NO-GO.

## Current progress — 2026-11-08 IST

| Work item | Status | Evidence or required next action |
|---|---|---|
| Parallel Phase 2 branch and draft PR | COMMITTED | Separate from Phase 1; based on main |
| Deterministic call/put multi-leg expiry payoff | SOURCE-ONLY | Pure TS engine, analytical boundedness, roots, explicit fees and lots, tests authored |
| Original accessible manual payoff workbench | SOURCE-ONLY | Explicit underlying/expiry, no market/order calls, responsive SVG and incomplete state |
| Explicit scenario grid and per-leg attribution | SOURCE-ONLY | User-entered prices only, no probability/distribution, model/UI tests authored |
| First-principles implementation and licence provenance record | SOURCE-ONLY | `docs/architecture/STERLING_PHASE2_INDEPENDENT_APPLICATION_FEATURES_20261108.md` |
| TypeScript and Vitest execution | BLOCKED | GitHub Actions runner_id=0 and steps=0, Travis queued at latest inspected head |
| Independent payoff math, finance/risk review | NOT STARTED | Validate formulas, short-option unlimited-loss semantics and real lot/fee constraints |
| Browser/mobile keyboard/screen-reader validation | NOT STARTED | Verify responsive interface, filled/empty/error states, no execution surface |
| Phase 1 verified acceptance | PENDING | PR #567 CI, security, broker, release and licensing gates remain unresolved |
| Phase 2 integration / main merge / Cloudflare publication | BLOCKED | No production navigation wiring until Phase 1 accepted and Phase 2 separately validated |
| Remaining market/flow/chart/portfolio/journal/backtest features | OPEN | See complete dependency/capability matrix; cannot claim full reference parity |

## Highest-priority next engineering steps

1. **Execute real tests:** TypeScript compile, new Vitest model/component tests, independent scenario math adversarial tests, and mobile accessibility. Capture executed runner step logs; an action failure without a runner is not an application regression.
2. **Extend purely original tools:** broker-independent strategy template specs and non-execution risk attribution; no default price, entitlement or market-position claims.
3. **Plan data-dependent features:** after the Phase 1 read-only broker interface is validated, design separate additive adapters with provenance, expiry calendars, permissions and no cross-account cache. Unknown sources remain not implemented.
4. **Reconcile after Phase 1 acceptance:** rebase Phase 2 only against a verified Phase 1 merge SHA, rerun all checks, conduct security/financial review and do a controlled feature-flag rollout. No automatic merging.

## Nonnegotiable gates

- No direct source, style, dataset or assets imported from protected third-party reference applications.
- No new live broker pipeline, order path, loss-limit override, Greeks bypass or changing SHADOW semantics.
- No use of an unverified market quote, fee, lot-size, model distribution or exchange constituent list to infer a real trading signal.
- No phase completion, merge, deployment or Cloudflare publication claim until executed CI and independent evidence support that exact immutable SHA.


## Current continuation checkpoint: actual isolated verification

- Source work complete for **this package only**: exact INR payoff engine, isolated break-even and flat-zero regions, explicit scenario attribution, six price-free/quantity-free original strategy skeletons and a guarded manual-entry UI.
- Confirmed numerical defect: binary decimal residual invalidated a truly cancelling portfolio; failing red-team case reproduced and then fixed with BigInt 8dp fixed-point arithmetic. Chart-only coordinates use deterministic rounding; all supplied quantities requiring finer than eight decimal places are rejected rather than silently rounded.
- Confirmed semantic defect: zero-profit intervals incorrectly appeared as isolated break-even roots; test added and corrected. Whitespace-only underlyings and sub-paise misleading UI formatting corrected.
- Isolated source verification on Simular Box: TypeScript `5.9.3` typecheck exit 0; Vitest `5.0.3`: **34 tests passed in four suites**, including 80 seeded payoff portfolios and UI replacement confirmation. These are real executed tests, not source-written-only claims.
- Full Sterling TS7 build and app-level CI/Travis, authenticated broker, Playwright/mobile, finance/security independent review, and Phase 1 integration are **still pending**. No main merge, deployment, live execution or Cloudflare publication.
- QA transcript/limitations: `docs/qa/phase2-payoff-isolated-validation-20261108.md`.

## 8 November continuation — live tracking reconciled

Historical unavailable-tracker statements above describe the previous session.
The continuing scope is saved/read back as real KITE To-do `419f106ec867`.
See `docs/qa/phase2-handover-implementation-20261108.md` for implemented JSON
configurations, keyboard-scroll remediation, full lockfile build/tests/browser
evidence and outstanding independent review/release gates. Draft, unmerged,
undeployed; original records retained.
