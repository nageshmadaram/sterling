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
