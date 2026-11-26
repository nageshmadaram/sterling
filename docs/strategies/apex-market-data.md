# Sterling Apex — authenticated market-data preparation

The strategy remains **paper only**. The existing internal PointGuard identifiers
are deliberately retained. No new data subscription or broker order endpoint is
introduced.

## Configuration

In the existing server-side PointGuard configuration, set:

```json
{
  "discovery": {
    "source": "kite",
    "stocks": ["ABC"],
    "max_age_s": 30,
    "max_dte": 35,
    "strikes_per_side": 2,
    "max_tokens": 512
  }
}
```

ABC is a placeholder, not a listed instrument recommendation. Replace it with
verified eligible stock symbols, or omit the stocks field to attempt the entire
eligible lot-size universe. This fragment is not a complete configuration:
the owner, account, experiment parameters and capital/risk limits must already
be provisioned. The session date is set by the worker for authenticated Kite
discovery. Start during the verified continuous NFO session.

The worker fetches the current NSE and NFO masters directly via the existing
authenticated client, obtains cash-equity quotes in a bounded batch, rejects
missing, mismatched, future or stale quotes, selects actual near-money listed
contracts, and persists the exact chosen universe. The master date describes
the retrieval session, not an independently certified exchange publication date.

If the selected options and their underlyings exceed the configured capture
budget, the worker refuses to start rather than silently claiming full-market
coverage. Explicitly narrow the universe or reduce strikes per side. No
additional market-data entitlement is assumed.

## Verification

Run from the backend environment:

```sh
python -m pytest -q tests/test_pointguard_market_data.py tests/test_pointguard_universe.py
```

Then run the complete focused PointGuard test set and the frontend build.
Verify market-data preparation on the real authorized account in paper mode,
including timestamp formats, missing quotes, selected universe coverage,
reconnect handling, journal continuity and risk gates. Broker execution and
profitability promotion remain blocked pending evidence.
