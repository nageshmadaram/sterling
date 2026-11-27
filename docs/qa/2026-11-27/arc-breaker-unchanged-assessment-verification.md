# Arc unchanged drawdown assessment and failed latch retry — 27 November 2026

Prior source 9c5b65a1bbf3699362f9fce0dcd5357cd8bd541e; patch 404694012dcb61c38b1deb48ea8871074a500229; regression module 285a1765056c5312ea504fcd4bda9175df932eef.

After a failed RESET-threshold write the warm in-memory breaker is already RESET. A later identical state did not necessarily trigger persistence when storage still held CLEAR. Separately, the unchanged-state branch could skip a final read-back. Compare computed state to the validated raw durable state; retry mismatches through the existing CAS path. On unchanged assessments reread exact durable bytes and fail closed on changed/deleted/unreadable records. This does not claim atomicity across subsequent order submission.

Executed isolated Python source-fragment probe: _drawdown_multiplier_locked prior length 1879 / FNV-1a df7ffdbc; patched 2488 / 4b1805e1, both checked against repository source. Fixture load/persist/read/halt adapter and source-equivalent breaker model, no whole application, broker, SQLite or live order calls in this probe.

| Case | Before | After |
|---|---|---|
| Unchanged assessment read error | FAIL | PASS |
| Unchanged assessment deleted record | FAIL | PASS |
| Unchanged assessment competing HALT | FAIL | PASS |
| Stable unchanged record | PASS | PASS |
| Failed RESET write retried | FAIL | PASS |
| Restart retains retried latch | FAIL | PASS |
| Failed peak write retried | PASS | PASS |
| Normal warning | PASS | PASS |
| Normal halt | PASS | PASS |

Total 4/9 before; 9/9 after. Four application regression parameter instances authored but not executed. Durable halt requests were fixture calls only. Integrated tests and protective exit drills remain required; no deployment or economic acceptance.
