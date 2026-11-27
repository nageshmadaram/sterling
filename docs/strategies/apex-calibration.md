# Sterling Apex — probability calibration research

A constant target-first probability baseline is implemented in
`app.engines.apex.calibration`. It separates fit and evaluation by whole
exchange sessions, requires explicit minimum support, and rejects duplicate
trial identities. The forecast is Laplace-smoothed on resolved training
outcomes; censored outcomes are retained in target-rate and Brier-score
identification bounds. Those bounds are not confidence intervals.

The target is the first observed full-lot premium-point target before the
stop or timeout, not actual fill probability or net profitability. The
training and holdout data must be generated under one predeclared causal
experiment definition, with unique trial IDs and reliable session-local
outcomes. Choose the cutoff and support requirements in advance. Never
tune thresholds on the holdout. No probability-based admission is enabled.

The paper runtime now stores versioned causal feature snapshots on each signal
and a separate target-first observational label on each settled path. The label
uses the signal-time entry cap and stop, not a simulated fill. Observation ends
when the paper path settles or is interrupted; missing evidence (including an
early exit before target/stop or the exact timeout horizon) remains censored.
It is not a counterfactual complete future price path.

Set a nonempty `research_experiment_id` in the server configuration and keep
all experiment rules, data criteria and execution assumptions fixed across
sessions sharing that ID. `Journal.calibration_dataset(owner, account,
experiment_id)` returns terminal-run rows scoped to that account and experiment,
including unresolved and interrupted signals. Old incompatible feature records
are rejected rather than silently dropped. Only use this internal method in a
trusted research process. Experiment equivalence is operator-declared, not
automatically established. The observed label and paper fill status are distinct.

Remaining: collect actual forward sessions; compare stratified or
regularized models against the constant baseline on untouched sessions;
quantify session dependence and calibration uncertainty; compare economic
results after modeled costs, slippage and fill constraints. No trained
model or profitability claim is supported yet.
