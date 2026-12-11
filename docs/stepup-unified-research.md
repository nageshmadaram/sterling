# StepUp Next Unified — implementation and validation handover

This is an isolated paper-research workflow, not live execution. No claim of positive expectancy or production readiness is made.

## Integrated paths

- StepUp Next → Unified scanner: dynamic broker catalog, editable selection, independent market and sector breadth, stock momentum/acceleration, six qualification policies, ranked watches and actual option-depth previews.
- Unified capture/replay: `backend/scripts/run_stepup_unified_research.py`; one shared frame stream across independent policy/cost budgets, later-quote fills, intent cancellation, full-premium cash constraints, signed underlying-return correlation, observed liquidation marks, and adaptive exits.
- Unified results: `backend/scripts/publish_stepup_unified_summary.py` prepares a read-only summary after exact replay; `/api/v1/stepup/unified-history` and the Unified results tab read operator-installed account-specific summaries.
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

The operator installs the prepared summary into the server state directory at `data/stepup-unified/<account_scope>/<day>.json` only after verifying account identity. Do not replace existing evidence silently. The API never places orders or modifies history. No automatic publication or background capture service is installed by these commands.

## Acceptance and remaining verification

Run import/compile checks, focused backend tests, TypeScript checks, frontend build and a browser/API integration check before declaring the application ready. Verify real broker timestamp semantics, rate limits and coverage, data entitlement, identity/sector completeness, disk usage and cost schedule. Collect complete actual quote sessions; compare all policies on matched evidence and report unresolved positions and incomplete liquidation marks. Snapshot bid/ask paper fills are proxies, and intra-frame price excursions and actual queue/slippage cannot be observed. No claim that the selected thresholds are optimal, that correlation measures option covariance, or that losses are capped by stops. Real-data validation and independent approval remain separate from implementation.
