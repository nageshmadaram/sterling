# Startup execution evidence — 29 October 2026

See [the detailed before/after report](../../../qa/2026-10-29/STARTUP_BEFORE_AFTER_REPORT.md)
and [screen register](../../../qa/2026-10-29/SCREEN_INVENTORY.md).

`before/` and `after/` retain 32 navigation receipts and eight screenshots each.
`summary.json` aggregates medians/maxima and request counts. `source-hashes.json`
identifies critical final sources. Curated logs retain the 2,540-test frontend
suite, 50 browser journeys, 35 backend access/CSP tests and production build.

Timing scope: Chrome desktop/mobile emulation, actual disposable API/SQLite,
80ms added per API request and blocked third-party traffic. The old blocking
Telegram request is delayed 500ms before aborting. Warm caches apply to app
assets; the intentionally blocked Telegram request is not cached. No production
writes, phone notification test, real brokerage order or phone latency claim.

`SHA256SUMS` covers every retained evidence file. Private session files and
headers/tokens are excluded. Generated trace ZIPs and temporary databases are
not part of this bundle.
