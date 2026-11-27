# Apex paper-experiment abandonment

This is a local operator recovery procedure, not broker reconciliation.
Apex has no order authority. Unresolved simulated outcomes cannot be
converted to fills, zero loss or known nonfills. To resume a later paper
experiment after incomplete evidence, stop the worker and preserve the
journal. Review the terminal run with:

`python -m app.engines.apex.reconcile_cli --db DB --owner OWNER --account ACCOUNT --run RUN`

Review its state, unresolved count and evidence digest. For an intentional
abandonment only, add `--acknowledge-paper-abandonment --worker-stopped
--digest DIGEST --next-experiment NEW_ID --reason 'specific reason'`.
The worker-stopped switch is an operator assertion, not process attestation.
No open run in the account is allowed. Interrupted runs must first be
recovered through the existing stopped-worker recovery procedure. Older
journals may require the additive schema migration before inspection.

The append-only acknowledgement binds the terminal evidence and permits
only a later, separately named paper experiment. The original run and its
P&L remain unchanged; consolidated validation excludes abandoned runs.
Same-session restart remains forbidden. Set the successor experiment in
server configuration before restarting. Do not delete or modify journal
rows to bypass the fence. No live trading, external settlement or future
profitability claim follows from abandonment.
