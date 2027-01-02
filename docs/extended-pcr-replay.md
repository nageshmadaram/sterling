# Extended PCR historical screening

1. From the Sterling backend directory, use the configured Python runtime and environment for one enrolled, connected Kite research account. The process must have read access to the existing Sterling database.
2. Run `python -m app.services.pcr_replay_job 2026-12-31 2027-01-01`. Both dates are inclusive in India. Choose up to seven completed calendar days. The default sample comes from that account’s saved later-expiry decisions. No live worker or UI change is required.
3. Check the JSON fields `requested`, `failed`, `checks`, and per-series `coverage` and `error`. Missing or partial evidence cannot establish that a mode generated no signals. The output contains private research results. Keep it private.

The on-demand scheduler gate is process-local. Run only one operator job at a time outside live scanning hours. Each job caches minute candles in memory by token within a single account and date range. The job never adds a live signal, stores raw candles or submits an order.

The sample is biased toward symbols with saved decisions. Its fingerprint identifies the exact exchange, underlying and expiry selection. Current Kite listings cannot reconstruct the full historical universe. Historical membership, original sampling times, depth, receipt times and expired tokens cannot be assumed.

Intraday checks the directional filter with three consecutive closes and five frozen strike pairs. Times identify completed bars. Windows may overlap. BTST applies the existing schedule and checks direction and range position up to each close. It omits breadth, event, VWAP and order book checks. A 60-second interval exceeds the Scalp engine's 30-second maximum gap. Expiry and Dual report whether the current master supports the historical same-day schedule. Neither can verify entries without books. No result represents an executable entry or simulated fill.
