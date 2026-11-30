# Sterling Apex — authenticated market-data preparation

The strategy remains **paper only**. The canonical product and API name is Sterling Apex (`/api/v1/apex`).
The legacy `/api/v1/pointguard` route shares the same worker and authentication
and is retained for compatibility, but omitted from the API schema. Internal Python module paths and test filenames now use Apex; journal formats remain unchanged. No new data subscription or broker order endpoint is introduced.

## Configuration

Configure `STERLING_APEX_CONFIG` and `STERLING_APEX_DB` on the server.
The legacy `STERLING_POINTGUARD_CONFIG` and `STERLING_POINTGUARD_DB` variables
remain accepted; if both names for a setting are present, their values must
match exactly or configuration is rejected. Preserve the existing database
path to maintain journal continuity.

In the server-side Apex configuration, set:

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

## Offline binding preparation

If the running backend has no Apex bindings, first recover the exact private
declaration and its historical journal. From the candidate backend directory,
using its Python environment, run:

```sh
python -m app.engines.apex.provision_plan \
  --config /private/apex/config.json \
  --db /private/apex/journal.sqlite
```

Supply `--validation /private/apex/validation.json` only if a matching frozen
declaration already exists. If no journal has ever been created, explicitly
approve a new dedicated path with `--new-journal`. The tool never creates,
updates or installs files, never logs into a broker and never starts a worker.
It validates declaration shape, experiment identity presence, risk/settings
parsing, file separation and journal schema; it cannot prove live account
identity, session entitlement, recovery eligibility or strategy performance.
Its output is a proposed environment fragment, not authorization to restart.
Check existing canonical and legacy environment bindings before installing it
through the controlled maintenance procedure. Do not bind a backup copy as the
active journal.

## Verification

Run from the backend environment:

```sh
python -m pytest -q tests/test_apex_market_data.py tests/test_apex_universe.py
```

Then run the complete focused Apex test set and the frontend build.
Verify market-data preparation on the real authorized account in paper mode,
including timestamp formats, missing quotes, selected universe coverage,
reconnect handling, journal continuity and risk gates. Broker execution and
profitability promotion remain blocked pending evidence.
