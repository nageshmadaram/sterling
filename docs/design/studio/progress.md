# Studio implementation evidence

Branch: `feature/sterling-studio-ui`. Live To-do: `8dfc3e18e37f`.
Specification: `67e615134a6650f27cae0f779df86d43406e979b`, read all 1,584 lines; attachment comparison PASS.
Canonical main and baseline: `0f097cd541d72ac340cee9fc380b96e62441b013`; no intervening canonical changes at audit time.

The ledger is a candidate inventory, not a completeness claim. Static import traversal includes conditional and type-only edges. Runtime permissions, enabled boards, portal controls and protected documents require independent browser evidence. Held components remain BLOCKED, explicit archive owners EXCLUDED.

Phase 00: inventory generated (383 TSX owners, 357 candidate reachable; 59 specification screen schedules). Runtime audit NOT RUN. No strategy activation, orders, merge or deployment.
Phase 01: baseline production build PASS; UI inventory PASS (666 artifacts, 1,304 buttons, 48 forms, 585 inputs, 31 dialogs). Initial browser launch BLOCKED because configured `/usr/bin/chromium` does not exist; retry using installed Chrome.
Phases 02–22: NOT RUN.

## Verification

1. Run `python3 scripts/ui/studio_inventory.py` from the checkout and inspect `implementation-ledger.json` and `audit.json`.
2. Run `npm run build` and `npm run ui:inventory` from `frontend`.
3. Use intercepted fixtures for browser verification; never submit real transactions.

No user-facing application changes in the audit commit. Build artifacts and browser evidence remain local until reviewed. The full redesign remains in progress.
