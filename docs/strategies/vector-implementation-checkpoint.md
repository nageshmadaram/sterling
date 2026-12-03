# VECTOR implementation checkpoint — 2026-12-03
Research branch only. No main/dev merge, runtime enablement, API publication, broker mutations or production deployment.

## Code added
- structure.py: closed-bar validation, causal pivots, horizontal/trendline base geometry, monotonic/final contraction, breakout and overhead-room measurement; 30-second geometry input supported. Nested bases and all six visual variants are not yet individually classified; thresholds are explicitly experimental.
- context.py: SMA cross with structural confirmation, retest experiment, historical continuation classification and phase/room measurement. Historical episodes must be supplied and reviewed. Index volume is unknown unless actual validated proxy observations exist. Same-bar regime confirmation is deliberately conservative; persistent regime tracking and wider confirmation window are pending.
- entry_features.py: 1m/3m opening range, known day low, range-cross primitive, candle AVWAP proxy, SMA/EMA and ADR measurements. No complete flag/fade detector or automatic evidence approval.
- index_research.py: explicit profile for index ORB/VCP/burst/swing and bearish mirror. Index adaptations are research hypotheses, not literal stock-specific source rules. No index signal production authorization. Existing stock gate stays fail-closed for indices.
- kite_data.py: read-only exact NSE/NFO master binding, option best-book parsing and strict intraday historical bootstrap using existing authenticated client. Actual broker permissions, MidSmallCap 400 reference availability, aliases, calendar coverage and quote fields remain unverified. No automatic REST loop; BSE/BFO, daily/weekly and tick-built 30s adapter pending.
- SignalPriceBoard.tsx: shared presentational Apex price board; ApexBoard now consumes it. VectorSignalCard.tsx: compatible signal-only presentation with explicit account scope, server-relative quote freshness and underlying invalidation. No route or API attached. No invented target or automatic order.
- test_vector_structure.py: synthetic causality, geometry and index-side fixtures.

## Integration requirements
1. Use existing per-user ticker_manager; add VECTOR-specific subscription ownership and lifecycle without releasing Apex/operator/protection subscriptions. Verify account transitions and stale callback rejection. Do not create a second Kite login.
2. Establish complete point-in-time stock/index instrument bindings, breadth-index volume evidence (or abstain), exact exchange-calendar coverage, event feed, sector mapping, leader and weekly-history coverage. Historical bootstrap is only known at receipt; do not use it as proof of historical arrival timestamps.
3. Build causal entry detectors and an evidence adapter for every mandatory source gate. Never promote a high research score or manually asserted boolean into an automatic entry. Explicitly approve/disapprove index adaptation and pattern thresholds with replay evidence.
4. Implement persistent tenant-scoped event identity, entry deadlines, quote matching, re-entry episode deduplication, sell-to-close and partial/structural trailing lifecycle. Add authenticated read-only signal API and existing workspace/navigation registration; reuse the shared Apex presentation. Real-time entry remains blocked until source/data qualification and validation.
5. Run targeted backend tests, frontend TypeScript/build and Apex regression checks in an isolated checkout. Then verify replay, paper results and real feed coverage. No market outcome claims without evidence.

## Validation status
GitHub commits confirmed by connector. Test fixtures committed but NOT RUN; cloud box wallet empty on prior attempt, and local production host is not connected. Graph MCP and authenticated operator To-do are unavailable; pending work record exists in docs/ai/pending-tracking-updates.md. Shared Apex UI extraction is unverified by build/test. No live orders, deployment or user-facing runtime signals have been generated.


## Follow-on integration checkpoint
- `journal.py`: immutable research entry records, scope-derived IDs, unique canonical episode constraint, ordered idempotent progress and terminal exits. Reads do not create a missing DB. Runtime journal creation is not wired to production; backup inventory, permissions, retention and migration/recovery validation remain required before enablement.
- `scanner.py`: composes stock and index research qualification with fresh paired underlying/option references and persistence. Rejects expired/stale/chased entries, requires explicit reduced-risk premium cap and rejects stock holding windows that reach expiry. Exit evaluation reloads the original immutable entry from the scoped journal; missing exit bids remain unknown. No order placement, no inferred fills. External event inputs still require a trusted causal detector adapter.
- Shared Kite ticker: opt-in VECTOR capture, separate subscription owner, account transition/disconnect handling, bounded memory only, after existing protection handlers. `feed.py` validates captured full packets, exchange clocks, sequence/epoch continuity and quote pairing. A worker that supervises capture, drains frames, builds verified bars and maps complete evidence to candidates is still required. In particular, a disconnected capture must invalidate any cached feed before reuse.
- `/api/v1/vector/signals/status`: authenticated read-only readiness route; rejects simulation/foreign scope and publishes no actionable signals. No scanner-start or order route. `VectorBoard.tsx` and the existing sidebar register a VECTOR tab with market and holding-mode filters and shared Apex-style cards. Entry expiration is checked against the server clock. This is a fail-closed UI shell: backend publication_ready remains false; no user-facing market signal is active.
- `test_vector_journal_feed.py`: synthetic journal scope, ordering, idempotency, terminal exit, missing history, quote pairing and gap handling fixtures.

## Remaining mandatory work
1. Complete causal playbook detection and evidence construction (especially nested bases, flags, fade, historical stock nature, daily/weekly and event/sector context), data coverage and volume proxy policy.
2. Build a managed, account-bound VECTOR worker; verify ticker disconnect/overflow handling, session/calendar logic, 30s/1m candle provenance, bounded subscription budget and safe restart. Do not start capture automatically before review.
3. Complete persistent market-regime/episode state, partial exits, trailing, option risk policy, entry/exit event projection and publication admission. Validate index adaptations separately from source stock rules.
4. Run backend and frontend tests, account isolation, shared ticker/protection regressions, TypeScript/build, replay and shadow/paper verification. Register and verify any new durable state in recovery coverage.
5. Only after evidence passes, enable signal publication; no live broker order authority.

All commits above are on the isolated development branch only. Test files have been authored but no tests, TypeScript check, live feed or deployment have been verified for this follow-on checkpoint. No new order authority or production activation.


## Managed worker and pattern evidence checkpoint
- `candles.py`: causal 30-second and 1-minute sampled-price buckets, explicit gap/reset behavior, first bucket discarded, provider-bar aggregation with strict constituent completeness. Snapshot-derived bars are NOT authoritative OHLC and have unknown volume; they cannot certify VCP or RVOL. Provider-arrival times are retained.
- `vector_worker.py`: single-use bounded asynchronous research capture worker on existing Kite socket, account and login identity checks, verified continuous-session/auction entry gate, transport epoch and overflow invalidation, stale-frame rejection, idle timeout and cleanup status. Server code must supply a trusted research consumer and verified plan. No automatic startup, public start endpoint, authoritative candle polling, or full signal-management loop is connected. Worker currently invokes consumer on closed sampled underlying bars only; it is not continuous option-exit supervision.
- `playbook_patterns.py`: separate experimental S08 prompt follow-through flag (15m/30m, >=4% gain, >=2x RVOL20) and S04 earnings fade sequence measurements. Reopened exact source pages. Explicit EMA period, distance, retracement and reaction thresholds are research hypotheses, not source rules. Earnings and resistance provenance remains an upstream requirement.
- `evidence.py`: stable episode hashing and measurement-to-candidate boundary. Detector measurements do not automatically set reviewed facts. No arbitrary candidate gets published as a live BUY.
- `structure.py`: closed-bar breakout causality permits prior candle arrival after next bar open, but requires base known before trigger observation. No future base data.
- `test_vector_candles_evidence.py`: synthetic sample completeness, gap, aggregation and episode identity fixtures. Tests NOT RUN.

Remaining blockers: authoritative daily/weekly and intraday data ingestion; full nested-base, early flag, EP/SIP, burst/swing and stock-nature evidence composition; event/sector feeds; calibrated or approved discretionary thresholds; breadth regime/volume proxy; worker supervision with authoritative consumer and ongoing option-exit monitoring; partial exits, risk/trailing, publication admission, backtesting, runtime/frontend validation and deployment. No main/dev mutation or production runtime activation. The isolated test runner was previously unavailable and no verified host test results are present.
