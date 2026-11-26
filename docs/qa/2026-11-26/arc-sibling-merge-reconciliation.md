# Arc sibling reconciliation — 26 November 2026

Target main before reconciliation: `9d0fdd543f45fac14eaa6cb153d9398c7fcf3bd2`. Historical heads: #836 `28bf3d449c0afdfa04a7892a3289c648e283337f`; #835 `145f1833cea9920457643605516a120706308305`. Both compared against common ancestor `861c05c1fcdf63112bfc9facca635c5bb11a5e6e` using complete non-truncated Git trees.

## Disposition

- #836: 6 identical overlapping paths, 17 differing overlapping paths, zero head-only paths.
- #835: 8 identical overlapping paths, 19 differing overlapping paths, zero head-only paths.
- Preserve current consolidated #861 application source rather than replacing it with earlier competing implementations. Prior source mapping and retained sibling tests are recorded in [consolidation evidence](../2026-11-25/arc-consolidation-candidate.md). This is a merge reconciliation, not formal acceptance of the 61 Arc criteria.

| Path / concern | Resolution |
| --- | --- |
| Backtest endpoint and Kite history | Retain authenticated owner binding, shared historical session/window validation, completed candle checks, typed refusals and separate research provenance; strategy is checked before history access. |
| Unified replay engine | Retain causal warmup/session VWAP, next-open fills, prior-bar ATR for standing exits, explicit observation windows/cutoff refusal, dated lot assumptions and open exposure accounting. Restore two historical regression families from #836, adapted to current response semantics. |
| Backtest schema and UI/types | Retain strict numeric/strategy/version admission, single-instrument and timeframe constraints, labels and nullable metrics, truthful open exposure display. |
| Canonical fill reconciliation | Retain shared exact-quantity and price evidence validation, identity and alias checks, cumulative evidence, quarantine and cancellation ownership. Identical repeated execution IDs are deduplicated; conflicting execution evidence is refused. |
| Order journal and shared risk | Retain exact projection-version acknowledgement, reservation-first inventory reads, durable capital evidence timestamp and age/hold rechecks at submission, fail-closed allocation parsing. |
| Snapback dispatcher and readiness | Retain shared unsupported configuration predicate and separate family health versus actual entry authorization. |
| Tests | Retain existing consolidated and adapted sibling tests; historical configuration and prefix invariance assertions now have dedicated parameter/request/causality test modules. Add explicit alias-to-scale-out parity and opening-gap option invariance cases. Existing settlement tests use the current error and acknowledgement contracts. |
| Tracking and historical evidence | Preserve original PR trees/commits as parents and retain the historical implementation tracker/integration evidence in current main. The separate historical pending work-record IDs are not requeued as duplicate live tasks; use the recovered canonical Arc tracker and current pending records. |

The historical sibling branches contain additional distinct commits, not additional exclusive files. Historical source differences were reconciled by retaining the newer contracts, not by asserting identical blobs or copying earlier trading logic over them. Earlier historical results remain associated with their exact recorded source boundaries.

## Verification boundary

Remote Git tree/source comparisons only; five restored parameterized cases are **not run**. CI/CD, independent review and full testing waived for this merge by the owner. No production, live broker, risk-limit, trading permission, or deployment change. Formal Arc acceptance and authentic economic certification remain pending; merging is not release certification.

## Final #835 comparison after #836 merge

Target: `f23f9d9cb2d425eddf59fcbd7150229b4f857a57`. #835's eight identical paths and nineteen differing overlaps were rechecked against the exact target; zero head-only paths. The current implementation tracker includes every nonblank historical tracker line. The earlier wrong-strategy-before-history API regression is represented by `test_adaptive_edge_comparison_binds_strategy_before_loading_market_data`; the frontend test file retains the earlier named regression cases and adds positional refusal, duplicate submission and open-exposure checks. Retain current owner-bound candle validation and settlement reason contracts rather than reverting to the earlier ambient Kite client, earlier fill parser or terminal marks as closed trades. Preserve #835's complete history via merge parent. Historical work-record evidence remains retrievable from both original immutable heads; no duplicate pending tracker is created. No application source or test code changes in this second reconciliation, and no runtime tests newly executed.
