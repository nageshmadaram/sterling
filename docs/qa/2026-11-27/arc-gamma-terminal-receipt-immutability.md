# Gamma terminal receipt immutability

Continues aa53de605403017548d080b1a00b97b9d0f61e0e.

- c02edd65896195dc3b1a698fc51745c8019c3e57: validated terminal fee receipts are immutable. Settlement revalidates retained receipt and chain before any new debit; exact replay is idempotent, changed quantity, total or status and malformed retained evidence are rejected. New fallback receipts use INSERT, not INSERT OR REPLACE.
- 794fb97a7bd80e76a403963d88dd622969623a5c: admission cannot skip receipt checks when a late journal contains an already-costed quantity. Requires matching terminal quantity, SELL and FILLED/CANCELLED mapping. The gross receipt must also be uniquely account/owner/date scoped for linked exits.
- de527930c37ef096fb951cc912a98152cd84a5a4 and df05ff96792fd0718c82e9c2b7b281f18af6cf85: six application regression cases authored, not executed.

## Executed checks

49/49 Python assertions ran successfully on real in-memory SQLite fixtures. Exact remote source fragments were independently copied and verified against lengths and FNV-1a hashes: terminal helpers from _terminal_key through terminal_exit_costed (2543 characters, a9628307); exact quantities.py (641 characters, 21836c35). These exercised _terminal_receipt, _terminal_replay, _exit_receipt and _terminal_key with fixture cumulative charge chains, matching/mismatched quantities, amounts and statuses, malformed data, foreign owners and scope/source/date conflicts. The fixture uses two minimal tables, not the full application database. The full settlement transaction and new admission integration were inspected and regression cases written but not executed. The terminal evidence schema does not establish execution price or real contract-note charges.

## Remaining blockers

At aa53de605403017548d080b1a00b97b9d0f61e0e seven workflow runs reported failure. No fresh local regression result was supplied. The previously observed cloud credit blocker and local QA dotenv blocker remain unresolved by application execution evidence. The corrected QA helper is documented in arc-qa-dotenv-recovery.md; a newer candidate needs its own verification rather than claiming that an older pin covers these commits. Full product-keyed inventory migration, historical reconciliation, broker capital, authentic economic acceptance, full integrated regression/build, and deployment remain open. No production or broker permission change.
