# Diagnose unknown live broker inventory — read-only, tenant-redacted

Date: 2026-11-13. Applies to a previously validated Sterling maintenance backup
for the actual running source. **Do not bypass maintenance gates or automate a
broker login using another Sterling user's credentials.**

## Verified case

Production `sterlingctl maintenance-check` reported: restore proof PASS,
local open positions 0, unresolved intents 0, SAFE_MODE active, HALTED,
`broker_positions: null`, `maintenance_restart_allowed: false`, and sole
blocker `Live broker inventory is unknown`. The complete provider check requires
readable positions, orders, GTTs and executable alerts **for every active live
Kite profile**. One failed profile makes the combined result UNKNOWN. No claim
about positions or customer Kite sessions follows from local flatness.

## Read-only readiness diagnosis

Run on the owner-authorized Ubuntu deployment host with a known coverage file:

```bash
cd ~/Sterling
BACKUP="$HOME/Sterling/backups/snapback/2026-11-12T221401.551862Z"
python3 scripts/diagnose_kite_inventory.py "$BACKUP/coverage.json"
```

This diagnostic uses SQLite `mode=ro` and `PRAGMA query_only`. It locates the
**canonical runtime journal** from the backup's coverage manifest and reads only
whether each currently active non-paper Kite account has stored API credentials,
an access-token ciphertext, and a future/expired/unknown locally recorded token
reset boundary. It does not decrypt secret fields, print broker account IDs or
usernames, query remote Kite endpoints, inspect positions, modify data, or
claim that a stored token is accepted by Kite. The CLI prints aggregate counts
only. Missing or ambiguous canonical DB evidence produces UNKNOWN, not flat.

If an active session has no stored token or has passed the recorded 06:00 IST
reset, the **owning regular Sterling user** must log into that account using
Sterling's existing Kite flow, subject to their grant; the platform admin does
not impersonate them. No other user's Kite login should be reset or disabled.

If all stored tokens are locally in-window yet global inventory is UNKNOWN,
possible causes include token revocation, broker reachability, authentication,
position-response failure, order/GTT/alert read failure, or unreadable local
ownership classification. The diagnostic does not distinguish these without a
fresh **owner-authorized** broker read. The exact root cause is unknown until
that evidence is obtained. Do not treat a single authorized AA0595 test as the
entire fleet; separate Sterling users' profiles require their own permission.

After all authorized broker accounts can be read, rerun the existing immutable
backup + isolated restore and `sterlingctl maintenance-check`. Only an explicit
`maintenance_restart_allowed: true` may start a coordinated backend/frontend
release under independent release/rollback approval. Keep HALT and SAFE_MODE
engaged. A passed local metadata diagnostic is **never** release approval.
