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

Remaining: join causal feature snapshots and labels to durable signal
identities; collect actual forward sessions; compare stratified or
regularized models against the constant baseline on untouched sessions;
quantify session dependence and calibration uncertainty; compare economic
results after modeled costs, slippage and fill constraints. No trained
model or profitability claim is supported yet.
