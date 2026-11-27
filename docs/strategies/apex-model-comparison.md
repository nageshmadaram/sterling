# Apex — competing probability research baselines

`compare_option_side` compares a fixed call/put grouping with the constant
chronological forecast. It uses only resolved development outcomes to estimate
probabilities, shrinks small groups toward the global baseline, and uses the
global forecast when a group lacks configured minimum support.

The held-out comparison reports known-label Brier loss, censoring bounds and
paired loss-difference bounds. A negative paired difference favors the
grouped model; if the bounds span zero, the missing labels can reverse the
conclusion. These are identification bounds, not uncertainty intervals.
No model selection or probability-based admission is enabled. Freeze group
support and shrinkage before accessing the holdout, keep experimental regimes
comparable, and collect multiple independent forward sessions. No observed
model performance is claimed until authentic data and tests are available.
