# Phase 2 isolated payoff research verification — 8 November 2026

Evidence classification: **executed isolated-source tests, not integrated release CI**  
Scope: `feature/sterling-independent-research-phase2-20261108` source code through `a071aae9ac8736cf06888fcf169358f355cde326`.  
Execution environment: isolated Simular Box workspace `/workspace/sterling-phase2-qa`, **not** the user's Ubuntu Sterling runtime or Cloudflare environment.

## Reproducible checks and outcome

The isolated test workspace contains the exact frontend independent-research source files pulled from draft PR #568, a minimal strict TS config and Vitest config, with already-installed dependencies borrowed from the separate `sterling-v2/frontend` test workspace. This was NOT a complete `npm ci` or build using this repo's exact lockfile.

```bash
cd /workspace/sterling-phase2-qa
./node_modules/.bin/tsc --noEmit -p tsconfig.json
./node_modules/.bin/vitest run --config vitest.config.ts --maxWorkers=1 --reporter=dot
```

Observed: `TYPESCRIPT_EXIT=0`, `VITEST_EXIT=0`, **four test files passed; 34 tests passed; zero failed**, latest run 2026-11-08 ~04:38 IST (Simular Box runtime 2026-11-07 23:08 UTC). Dependency versions used: Node `v24.21.0`, TypeScript `5.9.3`, Vitest `5.0.3`. The main Sterling frontend declares TypeScript `^7.0.2`, so its **exact-dependency typecheck remains unverified**.

Executed committed suite composition:
- `expiryPayoff.test.ts` — 17 tests, including 80 seeded portfolio price-sweep cross-checks and 400 fixed-point chart-endpoint cases, exact decimal premium cancellation, interval-vs-isolated roots, dynamic fees/units, unlimited tail bounds, sub-1e-8 input rejection and deterministic chart coordinate generation.
- `IndependentExpiryPayoffWorkbench.test.tsx` — 9 tests, including required manual input, whitespace-only symbol rejection, sub-paise display fidelity, blank template skeletons, non-destructive confirmation and manual scenario table.
- `scenarioGrid.test.ts` — 5 tests, including manual-only scenario prices, exact per-leg attribution, duplicates, invalid numeric values and unsupported precision.
- `payoffTemplates.test.ts` — 3 tests, including six leg-direction patterns, no invented strikes/premiums/lots/fees, detached fresh object generation and invalid template identity rejection.

## Two actual source defects caught by adversarial checks

1. A zero-profit interval spanning one or more strikes was also labelled as distinct isolated roots. The engine now merges adjacent zero intervals first and excludes their endpoints from isolated break-even output. A fully cancelling portfolio shows `[{from:0,to:null}]` with no isolated break-even.
2. Decimal cancellation like long-call premiums 0.1 + 0.2 versus short-call premium 0.3 (same strike with balanced call quantities) produced a floating residual that incorrectly denied an exact zero interval. This was reproduced by a failing independent test, then fixed by eight-decimal BigInt INR fixed-point arithmetic and a precision admission guard. Real sub-paise nonzero obligations remain nonzero.
3. Valid 8dp user chart maxima generated unsupported finer precision after division into 160 samples. The graph now rounds **only its own internal sample coordinates** to the exact fixed-point grid and never silently rounds a manually entered price. Parsing of manual scenario prices follows the same precision guard.

Additional UI changes: whitespace-only underlying identifiers fail validation, sub-paise losses are not automatically formatted as ₹0.00, and explicit leg-pattern templates require confirmation before overwriting already entered values. No implied prices, contracts, broker orders, signals or entitlement assumptions were added.

## Release boundary

These executed results cover **only the standalone Phase 2 research files**. They do not prove the complete Sterling frontend typechecks against its declared TypeScript 7 dependency, the full app bundles, mobile and media behavior, exact broker/tenant contracts, Playwright, complete CI or independent security/finance acceptance. GitHub runner and Travis status must be separately checked at each current PR SHA. No merge, backend restart, local process change, Cloudflare publication or live trading authorization occurred.
