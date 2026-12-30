# Scanner read sharing

The existing account-scoped Kite client owns the scanner read pool. A new
client, token replacement or close creates an empty pool. No process-wide
response cache, disk writes, new subscriptions or automatic jobs are involved.

| Operation | Current consumers | Match rule |
| --- | --- | --- |
| Fresh listings | Apex, GTI-Approx, Extended PCR | Same exchange while the download and parsing are running |
| Quotes | SuperTrend, Snapback scan, StepUp, Gamma Unwind, Apex preparation, Extended PCR | Identical ordered keys queued before dispatch |
| History | EMA Trend, Gamma Unwind, GTI-Approx, PCR historical context, Kite candle reads in SuperTrend and Snapback scans | Identical token, interval, bounds, continuous and OI flags queued before dispatch |

All matches require the same client, account generation, owner, event loop
and background priority. Account permission checks, provider resolution,
normalization and strategy logic remain local. Standard PCR's published ratios,
execution checks and exit monitoring stay separate. QuoteBatches preserves
Gamma and PCR batch limits and pacing. A later PCR sample cannot join an
earlier dispatched quote. Each reader gets independent mutable results.

Use scanner_reads.quotes, history or candles at a scanner call site. Preserve
the scanner's authorization checks, timeouts and upstream request budgets.
Avoid wrapping orders, protection reads or a whole signal evaluation.

## Measuring reuse

The backend logs “Scanner reads since client creation” on a completed read
at most once per minute per active client. Counts are cumulative and anonymous.
Do not sum repeated log lines. They are per-client diagnostics, not fleet totals.
Requested counts logical reads. Joined counts readers that shared work.
Dispatched counts operations started, including failed ones. Failed counts
provider-operation exceptions. Cancellation before dispatch can leave a gap.
A dispatch may retry or fail before network I/O. Compare actual provider calls
and signal latency separately before claiming cost or performance improvements.

For rollback, revert the scanner-sharing changes through normal publication.
There is no database migration or persisted read state to restore.
