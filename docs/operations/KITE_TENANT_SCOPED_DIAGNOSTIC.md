# Operator broker inventory: one Sterling tenant at a time

A Sterling deployment can hold many legitimate Kite account registrations. For example, `AA0595` belongs to the owner, whereas `VWR597` belongs to a customer. They are **both** Sterling-managed accounts and must remain separately persisted. An unexpired local token for the owner does not establish any property of the customer's broker account. Never delete, change the active flag, reveal the token, or test the customer's credentials to make the owner's screen appear healthy.

Run `scripts/sterlingctl exposure-account AA0595` from the installed operator checkout to request a **single account-scoped, read-only** broker inventory. It checks that exactly one active, non-paper, non-simulation account has the specified Kite user ID, resolves that account's internal Sterling id, then queries only its associated broker client. It reports only counts of unmanaged positions, unowned broker automation and Sterling-owned automation. It does not persist a global observation or open, close, cancel or modify any order, GTT, alert or session.

`ACCOUNT INVENTORY: UNKNOWN` is not evidence of flatness. A readable result does **not** prove that the account has zero Sterling-managed positions or unresolved local intents. The result cannot approve a shared backend restart and never replaces `sterlingctl maintenance-check`.

## Independent shared-backend gate

`maintenance-check` intentionally verifies all **active** live broker accounts because the current Python service is shared by multiple Sterling tenants. An outage or expiry at a customer account can legitimately prevent proof that restarting the shared backend is safe. The owner-only diagnostic provides isolation for troubleshooting and UI account health; it does not suppress customer protections. If a future deployment requires restarts without reading customer broker state, implement and independently prove tenant-specific process/service isolation, recovery ownership and rollback before changing the global maintenance policy.

Verification: unit tests exercise two live tenants and assert that an account-scoped read never calls the customer's client; global exposure and tenant admission regression tests remain unchanged. Do not claim production pass until the operator executes the command on their Ubuntu host. No customer broker operations were performed during source development.
