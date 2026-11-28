# Historical ARC strategy source reconciliation

Reviewed canonical commit: dc6092c5ca445831244ddec4b9dad3c6cb1f44fb.
Scope: static source inspection only. No production or trading changes, no new test execution.

| Historical tip | Changed-path blob matches / total | Current main source observations |
| --- | --- | --- |
| 2d7c30a042145b00a5b25432ef04f9d38d206c0a (ARC breaker) | 3/6 | _compare_and_set_breaker uses BEGIN IMMEDIATE, synchronous FULL, expected marker/root, and independent witness; unchanged assessments reread durable state; missing initialized state is UNKNOWN. |
| 531ce2602d93dc99a5316a2b5eb5a36897618afd (Gamma) | 5/7 | observed_oi and exact_quantity reject malformed tick input; invalid price/volume sets stream blockers; OI validation and causal spot checks gate both close and breakout signals. |
| e0d22c8d0382ea2f2c426d4dd14c40b756002491 (EMA) | 7/9 | _owned_update checks lease token and expiry in a transaction; _run separates computation from terminal publication, drains cancelled work, and refuses publication on uncertain lease renewal. |
| 04cbc9e57350cd2d44a5432bfa2e88ea19106f7e (Snapback) | 6/10 | Finite non-boolean capital and ceiling checks; exact timestamps and finite OHLC; canonical setup evaluator, quote/depth/decision-grid checks, explicit unresolved open exposure. Changed warmup and entry semantics require behavioral comparison. |
| 96530093ddc33254f8c076cccca73d4550e97aa8 (attribution) | 4/10 | Fee classification and validated money variables; product evidence conflict/missing checks; inventory results withhold quantities for absent or invalid fills. |
| cbc368cf61ee936a6c6e896cd0475a95145a62ac (SuperTrend) | 5/9 | Historical additions for terminal valuations, native research and costs are present in backend source; default native UI additionally exposes execution evidence. |

All 51 file instances exist in main, 30 exact blob matches, 21 differences (including a shared documentation file). Added-line membership is only a screening heuristic; it does not establish ordering, control flow, test coverage or equivalence. The six historical branches remain retained. Do not merge older source over later safeguards or delete these names based on this report alone.

## Required validation before retirement

- Run the current canonical breaker persistence/concurrency, Gamma scanner/historical, EMA runtime/replay, Snapback causal replay and intraday features, strategy attribution/inventory, and native SuperTrend backtest tests in an isolated environment with synthetic test data and no live broker credentials.
- Include the relevant UnifiedBacktestPane and EMA replay frontend tests.
- Confirm behavioral intent where main differs, especially Snapback canonical evaluator and warmup policy; retain any unresolved difference.
- Check historical PR provenance, operational branch references, current worktrees, exact recoverability and upstream leases before retirement.
- Do not activate live entry, deploy, or modify risk settings as part of validation.
