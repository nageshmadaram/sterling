# One-day PHP paired recording

`STERLING_PHP_CAPTURE_PLAN` enables a private owner-authorized JSON plan only for its exact `day` and `account_scope`. Its `output` must be on the mounted Sterling card. The existing StepUp supervisor records compact gzip frames every15seconds,09:10–15:45IST. It uses the existing tenant runner and ticker subscription; no second broker engine, authentication seam, orders or research database is created. Each frame records actual rows, last observation clocks, opening/ticker/hydration/overflow evidence, profile, process identity and runtime source revision. The normal original ticker tape supplies transition evidence.

The recorder has a64MiB hard ceiling and preserves2GiB free space before every write. A tiny FAILED receipt may use reserve space so a stopped observer cannot misleadingly remain RECORDING. Capture errors do not disable price protection or the backend. The record ends by its dated window; it does not certify complete opening coverage or finalization. The scheduled audit checks the latest receipt, process/revision continuity and ticker tape independently.

The independent publisher collector keeps its128MiB ceiling and bounded session. `--max-incomplete-streak 8` preserves and retries isolated incomplete source pages at the existing15second interval; eight consecutive incomplete pages stop with evidence. Default remains fail-on-first-page for existing callers. HTTP access restrictions stop immediately. Incomplete snapshots never become valid rows or fabricated signals. Failure summaries can use protected reserve space after market-data writes stop.

Use `python -m scripts.compare_stepup_php_eod --sterling .../sterling.jsonl.gz --reference .../snapshots.jsonl --day YYYY-MM-DD --output .../eod.json` after both windows end. It compares genuine final recorded displays, excludes incomplete reference frames and lists direction/entry/target/stop mismatches and source/process revisions. Missing opening/ticks, receipt-clock skew, inactivity and publisher post-close changes remain separate audit limitations; a final display match is not intraday causal parity or profitability.

For16December2026, the plan captures local PHP through15:45 and the independent source from08:59 through16:30. Audit regular-close and final publisher snapshots separately before changing transitions. Native preflight at08:40 checks at least3GiB free; paired outputs reserve at most192MiB plus an estimated512MiB genuine ticker allowance. Unused full-Unified research capture is skipped only on that date to avoid allocating its isolated database and option frame tape against the paired session. Its frozen configuration is preserved. No collected evidence is automatically deleted.

A valid broker login before09:10, available market-data permissions, a running local backend/card and permitted publisher access are prerequisites. The morning audit must surface missing login/access and actual seeded counts; subscription requests alone do not establish opening coverage. No complete-session success is claimed in advance.

## Cache and page diagnostics

Reference capture metadata schema 1 adds a bounded response-header allowlist:
Date, Age, Cache-Control, ETag, Expires, Last-Modified, Vary, Via, X-Cache,
X-Cache-Hits, CF-Cache-Status/CF-Ray, Server, Content-Type/Length/Encoding.
Repeated values are joined, each value is capped at 512 characters, and
truncated names are recorded. Absent headers stay absent; they are not inferred
cache misses. Cookies, authentication and arbitrary headers are excluded.
`response_page` excludes query strings, fragments and user information.

`page_metadata` records byte count, charset, bounded title, markup-structure
SHA-256, script/form/input/select counts, and bounded copies of the observed
page update clocks and refresh directives. The structure hash excludes text
and attribute values, so prices changing alone do not change it. It is not a
publisher configuration or source-code version. Original raw content hashes,
gzip HTML, parsed rows, missing-symbol flags and top-level page clocks remain
unchanged. Metadata is additive; older snapshots remain valid.

Requests remain ordinary GETs: no new cache-bypass, conditional requests,
authentication, browser execution or retry behavior. Existing collection
budgets and access/size restrictions remain in force. The bounded metadata
also consumes the existing 128 MiB reference budget; it does not enlarge it.
Headers can corroborate HTTP-cache behavior but cannot establish the origin
of publisher ladder parameters or prove a private configuration change.

For the next confirmed trading session, the recurring Ubuntu monitor must
verify that the native collector resolves this updated source, check genuine
frames contain schema 1 metadata, then run the frozen December 16 diagnostic
after capture ends. Preserve metadata absence and collection gaps explicitly;
do not treat an old frame as upgraded or retune the model after seeing results.
PHP entries and exits remain unchanged. The retained December 14 EOD snapshot
already falsifies universal use of that two-grid model; another full-session
test remains a diagnostic, not runtime authorization.

Operational verification:

1. Inspect the dated native reference unit's command and resolve its source
   path. It must use the deployed collector that emits metadata schema 1.
2. Inspect a genuine retained frame. Expect bounded `response_headers` and
   `page_metadata`, with raw HTML hashes and parsed rows still reproducible.
3. After collection ends, run the frozen diagnostic on the actual session's
   reference sources. Expect a new report with matches, gaps, metadata
   availability and cache observations; never a refitted model or backdated
   upgraded metadata on an old frame.
4. Compare the PHP engine, entry factory and hybrid-exit source with the
   preceding release. These files must be unchanged by collector diagnostics.
