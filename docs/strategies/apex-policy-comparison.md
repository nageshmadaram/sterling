# Sterling Apex — paired execution research

The research-only `policy_comparison.compare` replays predeclared scenarios
against identical validated observation paths on later sessions. Compare
immediate target exits and adaptive trailing; separately stress latency,
slippage and explicit cost. Missing observations are not treated as zero
profit, and paired expectancy is withheld if either policy has unresolved
outcomes. No best policy is automatically selected.

Important: capture must continue independently of when any one policy exits.
The existing live paper worker stores raw market frames, but complete
policy-independent replay-path construction is not yet wired into this
comparison. Per-signal comparison is not portfolio backtesting; concurrency,
capital reservations, queue position and actual fills remain unverified.
No live execution or profitability promotion is enabled.
