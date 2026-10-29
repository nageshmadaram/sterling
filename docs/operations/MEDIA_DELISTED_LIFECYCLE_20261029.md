# Delisted channels and stations — implementation contract (2026-10-29)

## User experience
- TV: **Delisted channels**. Radio: **Delisted stations**.
- Shortcut alongside **Surprise** in each expanded player; also available from the extras/TV menu.
- The dialog shows Delisted / Available lists, search, **Delist**, **Restore**, **Check sources**, **Check all sources**, and a **15/30/60/90-day** persisted refresh setting.
- Manual Delist/Restore is saved in the existing authenticated media-health database and scoped to the user and feature.
- A successful playback event restores a delisted station; a verified background recovery also moves it back to Available.

## Automatic checks
1. A player failure queues a check; it does **not** immediately mark the stream delisted.
2. The existing worker checks the station's known primary and backup URLs with bounded, public-IP-only requests. A positive media response to **any** known source returns Available. Only conclusive failures of **all** known sources mark Delisted.
3. Network timeouts, 403/429, and ambiguous media are inconclusive, retaining the current state and retrying on the next day.
4. Runs are serialized (connector limit 1) with at least five seconds between entries, off the playback UI. The per-account/per-feature schedule defaults to 30 days; manual checks jump the queue. Initial import is gradual.
5. Source edits invalidate previously running checks; recent successful player events are rate-limited per station in the browser.
6. The catalogue is reconciled at startup, when the dialog opens, and at most every 15 minutes during visible, idle operation. The open dialog polls results every 10 seconds.

## Boundaries and residual risks
- Persistence requires the existing `STERLING_DB_PATH` to point to durable, backed-up storage. An ephemeral deployment volume does not satisfy cross-restart durability.
- HTTP success and media signatures cannot prove TV DRM, native/browser codec support, geo-availability, autoplay permission, or actual audio/video quality on every device. Uncertain results are **not** auto-delisted.
- A worker runs per backend process; deployments with multiple worker processes need an operational validation of database-claim coordination and network budgets.
- Standalone, unauthenticated media frames cannot use the account-level database: open the players through the authorized Sterling launcher.
- No trading code, broker permissions, or release-switch settings are modified.

## Verification requirements before release
- `python -m pytest backend/tests/test_media_health.py -q` with the repository's backend virtual environment and dependencies.
- `npm --prefix frontend run build` and targeted media browser E2E tests, including 320/393-pixel layouts.
- Verify: fail primary/play backup; all sources 404; mixed timeout/403; 429; manual add/remove; periodic recovery; in-flight manual edit; two users; TV/Radio settings isolation; restart with an actual persistent DB; reconnect and catalog update.
- Verify click controls on real iOS/Android devices plus local and Cloudflare release URLs. Do not mark end-to-end certification complete from source inspection alone.
