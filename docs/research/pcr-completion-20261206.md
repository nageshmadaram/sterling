# Extended PCR completion checkpoint — 6 December 2026

Todo ID: 4e62b5b29baf. Continued from draft PR #967 at
0f7d96ffcf58d3cf4e062246ccee9259afb7cbee and the original
Sterling_PCR_Implementation_Handover_Spec.docx (5 December).

## Compiler and integrated baseline

main/dev were fa21a3a5f04485ec81e37d722e4e54714a72e35c at recovery.
Actual host release-build.log and exact PR-head TypeScript both reported
TS2367 in PcrForegroundScan.tsx:195. The redundant BTST comparison inside
an already non-BTST branch is removed. The initial integrated run passed
180 frontend tests and 336 backend tests, with one backend fixture failure.
Capacity preflight changed the number of authorization calls; the fixture
now injects ticks after actual ingress starts, not on its second callback.
The first fix ac915ad built successfully but still exposed a fixture binding
lookup error; that test-only lookup is corrected in this checkpoint.
Do not cite the first fix as a fully passing regression revision.

## Bounded continuous scanning

An existing universe grant may explicitly specify rolling_sweeps: 2–32 with
allow_full_sweep true. One sweep remains the compatible default. The scanner
completes each frozen scope before returning to the first, replacing only
that scope's transient result with a fresh three-observation decision window.
This is serial rolling coverage, never simultaneous live full-market coverage.
At most 1,024 evaluations and six hours; reject schedules whose minimum
35-second acquisition spacing cannot fit grant expiry or the time budget.
Actual latency, sessions or revocation can still interrupt them.

Every acquisition rechecks authorization before/after reading. No failure
retry, automatic restart, subscription or new permission is introduced.
Existing optional metadata retention checkpoints total evaluations across
sweeps under its writer lease. Without metadata permission, process loss is
explicitly transient; with it, expired leases reconcile as interrupted,
never automatically resumed. Archive quotas and existing evidence remain.

## Frozen B0 and paired experiments

The optional b0_policy in the existing study registration defines all six
principles independently for call and put. Each contains 1–8 explicit scalar
predicates (field, gte/lte, threshold); the UI supports one per group. See
b0_experiment.FIELDS for the exact evidence selectors and six_principles for
their meanings. There are no calibrated defaults or implied directional
max-pain/IV rules. Undefined selected fields reject the shared comparison
window, including the price comparator. No missing-to-zero conversion.

Fourteen matched arms comprise price-only, full B0, six incremental groups
and six leave-one-principle-out groups. Every arm shares admitted windows,
decision-time ATM contract, lots, timing and cost assumptions. Three explicit
low/base/high costs are required. Completed, missed, censored, rejected,
unused captures, net sampled outcomes and descriptive metrics remain explicit.
Retention is full B0 candidates / corresponding omitted-feature candidates,
null for no denominator; it is not profitability retention or a demonstrated
90% result. Definitions and implementation module hashes participate in the
existing immutable study identity; completed older records stay readable.

Optional b0_comparisons freezes one_step_itm plus positive trailing activation
and giveback rupee assumptions. The alternative is the nearest admitted ITM
strike in the decision frame; absence or later missing depth censors it.
Four paired variants compare ATM/ITM with fixed/trailing exits, identical
windows and explicit costs. A trailing trigger liquidates at a later admitted
book, never the triggering quote. This is an ex-ante alternative, not an
optimized strike, cross-expiry selector or proof of better performance.

## Provider boundary

pcr_provider defines an account/provider scope, read-only master, quote,
historical context and optional existing passive-tap operations, and typed
capabilities. Kite discovery now uses this boundary with grant revalidation
before and after each master read. Native payloads remain tagged as requiring
field normalization/admission, not silently relabelled strategy evidence.
No order or subscribe operation exists. Entitlement/retention and unavailable
OI-event/wire timestamps remain unverified; an implemented method never grants
rights. Non-Kite adapters fail explicitly with no fallback. Dhan/FYERS and
other providers remain inactive until separately authorized and tested.

## Acceptance and remaining evidence

1. In PCR Replay > Frozen chronological study, enter date folds, explicit
   economics and low/high costs; enable B0 and define both directions.
   Registration requires every definition and missing evidence rejects windows.
2. Optionally enable paired strike/exit comparison and specify positive
   trailing activation/giveback. Saved results expose all paired outcomes.
3. With a separately reviewed universe grant, start all eligible scopes.
   Status shows completed/planned sweeps; stop or revoke prevents more reads.
4. Change accounts: no previous account payload or historical result is admitted.

Validation and publication are recorded against exact commits separately.
Representative empirical qualification, independently prospective holdout,
cluster uncertainty, verified broker fields/rights, real subscription capacity,
and empirical 90% retention are not established by fixture tests. No new grant
is provisioned. Retention/export/deletion policy and optional non-Kite adapters
remain operator-scoped work, not grounds for silent data eviction.
