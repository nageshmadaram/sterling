# StepUp Next Unified — implementation and validation handover

This is an isolated paper-research workflow, not live execution. No claim of positive expectancy or production readiness is made.

## Integrated paths

- StepUp Next → Unified scanner: dynamic broker catalog, editable selection, independent market and sector breadth, stock momentum/acceleration, six qualification policies, ranked watches and actual option-depth previews.
- Unified capture/replay: `backend/scripts/run_stepup_unified_research.py`; one shared frame stream across independent policy/cost budgets, later-quote fills, intent cancellation, full-premium cash constraints, signed underlying-return correlation, observed liquidation marks, and adaptive exits.
- Unified results: `backend/scripts/publish_stepup_unified_summary.py` prepares a read-only summary after exact replay; `/api/v1/stepup/unified-history` and the Unified results tab read operator-installed account-specific summaries.
- Daily research launcher: `backend/scripts/run_stepup_unified_daily.py`; explicitly authorized, pre-open only, account-scoped, isolated SQLite snapshot, nonblocking lock, immutable daily output, and optional no-overwrite publication.
- Multi-session comparison: `backend/scripts/compare_stepup_unified_sessions.py` reproduces each capture at the same source commit before comparing matched settings.
- Historical candle reconciliation is deferred. The capture program does not backfill missing option depth from candles.

## Prerequisites for subsequent real-data validation

1. Clean isolated checkout of the actual capture revision, installed backend dependencies, isolated state/database copy with authorized broker market-data credentials, and adequate writable disk space. Never transmit the database or access token in a report.
2. Set `STERLING_LIVE_EXECUTION=0`, `STERLING_ROOT`, `STERLING_STATE_ROOT`, `STERLING_DB_PATH` and `PYTHONPATH` to that isolated runtime. The capture DB must exist inside its research state root.
3. Supply an explicit research settings JSON: `limits` accepts capital, max_positions, per_position_cash_fraction, aggregate_cash_fraction, sector_cash_fraction, direction_cash_fraction, max_session_loss_fraction, max_signed_correlation, min_paired_returns. `friction` accepts premium_risk_fraction, max_spread_fraction and either slippage_bps or slippage_scenarios (a list of explicit per-side basis-point assumptions). These are experiment settings, not validated account risk recommendations.
4. Supply point-in-time classification if available. Missing or expired classification must not be invented. Validate the broker catalog, cross-venue identity mapping and data permissions before interpretation.
5. Use a new output directory for every session. Capture on a regular equity trading day; choose an explicit timezone-aware end no later than 15:30 IST.

## Command interfaces

From the isolated checkout, with its environment configured:

```bash
python -m scripts.run_stepup_unified_research capture --help
python -m scripts.run_stepup_unified_research replay --help
python -m scripts.publish_stepup_unified_summary --help
```

Capture requires --output, --settings, --end, --minimum-free-bytes and --authorized; optional --classification, --universe-config, --account-scope and --interval. Replay requires --capture and --output. Summary preparation requires --capture and --output and reproduces the report first. Run replay and summary preparation at the original clean source revision.

The operator installs the prepared summary into the server state directory at `data/stepup-unified/<account_scope>/<day>.json` only after verifying account identity. Do not replace existing evidence silently. The API never places orders or modifies history. The daily launcher implements optional publication; the units remain uninstalled until an operator enables them.

## Unattended capture configuration

Use a clean, pinned research worktree, not the updating runtime checkout. Configure
`~/.config/sterling/unified-research.json` (private permissions) with these fields:

- `authorized`: explicit true to authorize broker market-data access;
- `source_commit`: exact pinned checkout commit;
- `source_db`: absolute source SQLite path (read-only backup; outside research_root);
- `research_root`: dedicated owner-only directory with adequate storage;
- `account_scope`: exact 24-hex account scope; no ambiguous account selection;
- `settings`: absolute path to explicit research settings JSON;
- `minimum_free_bytes`: explicit positive storage reserve;
- `interval`: 15–25 seconds (15 recommended for this experimental rolling-window implementation);
- optional `classification`, `universe_config`, `publish_state_root` absolute paths.

Use a private systemd environment file `~/.config/sterling/unified-research.env`
with `STERLING_UNIFIED_PYTHON` pointing to the installed backend interpreter and
`PYTHONPATH` containing the pinned worktree backend and root. Supply the existing
authorized credential-decryption environment securely; do not copy credentials
into repository files or reports. The broker must already be logged in at capture
start; the scheduler never performs login or bypasses broker authorization.

Use `python -m scripts.run_stepup_unified_daily --config /absolute/config.json --check` with the pinned research environment and `STERLING_LIVE_EXECUTION=0` to validate setup without broker requests or DB writes. `bash scripts/install-stepup-unified-timer.sh --install-disabled` installs disabled user units after local permission and systemd syntax checks. It never enables the timer or starts capture. Configuration and authorized credential access must be supplied locally.

Coverage summaries now separate expected candidate observations, fresh underlyings, paired option contracts, ready market breadth, missing/invalid CE and PE depth, unresolved identities and sector mapping. Coverage thresholds remain research hypotheses. A low-coverage session is not evidence of zero opportunity.

Templates are under `ops/systemd/sterling-unified-research.{service,timer}`.
The timer schedules 09:10 IST on weekdays; the launcher rejects unverified calendar
years, skips holidays and nonregular sessions, and refuses late starts. Copying
and enabling units is an explicit local operator action, not part of deployment.
Interrupted captures remain intact. The `recover` subcommand can reconstruct
complete recorded frames into a partial-only report; it refuses truncated rows,
and the normal publication path rejects recovery reports.

Run `STERLING_PYTHON=/absolute/backend/python bash scripts/verify-stepup-unified.sh`
from the pinned checkout after installing the existing dependencies. The branch
CI performs source parsing, dependency install, imports, read-only route checks
and frontend build without accessing real market data. No synthetic market data
is used by these checks.

Baseline capture requests both nearest non-same-day CE/PE contracts for every
fresh, broker-discovered candidate, independently of policy watches; held and
pending contracts are retained. This is not whole-chain coverage. The collector
records actual response clocks and missing quotes. Paper selection considers the
full ranked list after economic and portfolio checks; the dashboard still shows
up to five watches.

For explicit research-setting sensitivity, use `python -m scripts.run_stepup_unified_research sensitivity --capture /absolute/capture --settings /absolute/alternate.json --output /new/alternative.json`. Original reproduction is required first. Only originally requested and recorded quotes are eligible; absent alternative strike requests are counted and unresolved results remain incomplete. This command does not optimize thresholds or establish out-of-sample performance.

For matched multi-session analysis, invoke
`python -m scripts.compare_stepup_unified_sessions --capture /absolute/session1/capture --capture /absolute/session2/capture --output /new/report.json`.
Every input is replayed before comparison; mismatched source, settings, account,
universe-selection policy, or collection interval are rejected. The output
explicitly labels coverage issues, unresolved positions and missing marks.
Daily capital is reset by design, so aggregated P&L is not compounding evidence.

## Acceptance and remaining verification

Run import/compile checks, focused backend tests, TypeScript checks, frontend build and a browser/API integration check before declaring the application ready. Verify real broker timestamp semantics, rate limits and coverage, data entitlement, identity/sector completeness, disk usage and cost schedule. Collect complete actual quote sessions; compare all policies on matched evidence and report unresolved positions and incomplete liquidation marks. Snapshot bid/ask paper fills are proxies, and intra-frame price excursions and actual queue/slippage cannot be observed. No claim that the selected thresholds are optimal, that correlation measures option covariance, or that losses are capped by stops. Real-data validation and independent approval remain separate from implementation.
