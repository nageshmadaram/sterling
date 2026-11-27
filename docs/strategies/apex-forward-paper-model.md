# Apex frozen forward paper probability gate

Default off. The server-side configuration may include a research_probability
object with exactly plan (the full frozen validation JSON), runs (the exact
source run IDs) and expires (ISO date). The expiry must be after the last
source session and no more than 30 calendar days later. Use a separate new
research_experiment_id and do not set research_validation_digest on forward
runs. The worker derives the model from its own account-scoped SQLite
journal at startup. Never insert paper_probability_model in operator
configuration; this is derived provenance saved by the worker.

The source must meet all consolidated descriptive criteria, match the
declared calendar, and have compatible capture/entry configuration.
Forward execution parameters, ranking flag and portfolio budget must
match the tested candidate exactly. A missing or expired model blocks
startup, rather than silently allowing ungated entries. Existing ranking
and risk checks still apply. Entry signals and runtime reports carry the
frozen model identity, estimates and support. The model does not affect
pending exits. No model is automatically enabled.

These are option-side estimates of observed target-first events, not
calibrated profit/fill probabilities. Revalidation at every startup is
bounded but may be expensive; no background retraining or live order
authority exists. The 30-day cap is a conservative engineering choice,
not an empirically optimized model lifetime.

Source terminal evidence is fingerprinted before and after validation; the
aggregate digest is persisted with the derived paper gate. Changed evidence
changes the forward experiment fingerprint and cannot silently reuse the
same experiment ID. This detects inconsistency, not arbitrary privileged
database tampering or code provenance.


## Admission cohort parity

New workers record admission_episode_protocol=1. Both independent replay
and paper execution consume one onset per continuously eligible episode,
including when ranking, probability or capital rejects that onset. No
late retry within the same episode. Feature histories are maintained
from executable depth even if static entry affordability or friction
fails; those constraints remain mandatory for new opportunities.
Replay respects the configured path length. New protocol captures need
a new experiment identity. Forward model source capital must equal the
tested budget to preserve static opportunity eligibility. This does not
yet establish exact portfolio equivalence: cross-session capital carry
and policy-dependent interruption scope remain distinct. The worker also
blocks new admissions at or before the latest terminal settlement receipt
clock, preventing same-millisecond capital recycling. This matches the
single-position replay convention; with multiple positions it is more
conservative than replay. Full integration validation remains required.


## Cross-session paper capital

New workers record capital_carry_protocol=1 and require a declared
experiment ID. Within an experiment the opening budget is initial capital
plus the negative part of cumulative prior realized net P&L, floored at
zero. Positive cumulative net does not compound; subsequent gains may
recover prior losses up to the initial budget. Daily loss limits are
capped at opening capital. Exhaustion blocks new sessions. Journal creation
derives and persists the opening values atomically with prior-run checks;
operator-supplied capital evidence is rejected. Chronological session order
is mandatory. Static candidate discovery continues using the original
budget; only risk admission uses reduced capital. Separate experiments
remain independent simulated accounts, not actual brokerage balances.
The derived session fields are excluded from the configuration fingerprint
but included in the terminal evidence digest. A new protocol experiment ID
is required. Holdout simulations still start a separate budget at their
declared cutoff; development-period paper P&L is not carried into holdout.
