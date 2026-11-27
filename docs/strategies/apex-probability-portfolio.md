# Apex probability-aware portfolio research

The same training-only side model supplies an immutable holdout selection
set to two independently simulated portfolios. Both retain all original
opportunity identities and session dates, and use the same execution scenario
and capital/risk budget. Deliberate probability abstention is separate from
ranking rejection, risk rejection and actual execution non-fill.

The scoped journal adapter reconstructs independent opportunity episodes,
requires compatible experiment configuration, normally closed runs, known
frame admission and no internal sequence gaps. Zero-opportunity holdout
sessions remain in the denominator. This does not attest full exchange
coverage, uninterrupted wall-clock coverage, model calibration or real fills.
A descriptive gate requires sufficient selected/admitted support, better
paired Brier bounds, positive and improved complete net P&L, and no higher
realized drawdown. These are research checks, not statistical proof.
The probability floor, scenario and split must be chosen before holdout
evaluation; the model is not wired to the runtime or broker.
