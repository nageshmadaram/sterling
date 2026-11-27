# Runtime product identity transition

Continues f636939495e94f9482388b8a70286a4df8429a8e.

Additive schema transition: d60476f916e82574c658994c8e748e705c65169c adds product_identity with an empty legacy default and constrained MIS/NRML/CNC values. 25eba45ba17ce76048741d90956c3224206d5b9d resolves previously frozen identity under the order/account scope, refusing contradictory owner, venue, symbol, side, raw product or journal evidence. 800fc2b757f364b415a9fc0481d852fd8be883d9 persists resolved identity in each newly accepted increment, in its existing writer transaction. Raw broker evidence is unchanged. This is not an immutable database-level constraint against arbitrary direct SQL edits; application writers must preserve the field. No historical identity backfill or primary-key change.

Offline tools accept both old and new snapshot schemas; frozen product is a third explicit evidence source, not permission to overwrite raw/journal contradictions. 92acb1c3816a6ac66b356980aceb602c54abd4f0 and cf7359308c84450d16c747182498663df0894884.

## Executed verification

Exact git hash-object matches for copied runtime fence (93b7fcdddb64b0a6ee24a210cc83580c72107518), audit (7a047a62dd8c3bb743d6ae7e51867f4c3ff63ce8), shadow builder (a4a7b785c2d8b2523146bbd405d421cabc8f6869), existing fixture tests (6f85ad455c1f892ab250160cb068dac9056fec7e, afa7ae5c089a5b6f481e9e9f03084481a6dd7918), and new tests (7ee0d9d1257ec504f3ec8caec1c34285653c58de).

Executed the following in a disposable Linux tree containing the exact copied files, from docs/qa/2026-11-27:

```text
python3 -m unittest -v test_audit_product_key_migration test_build_product_shadow test_frozen_product_identity
Ran 34 tests in 2.526s
OK
```

18 preflight, five shadow integration, 11 new product identity cases passed. The new cases cover old default, frozen product surviving missing metadata, journal and raw mutation, cross-owner/exchange/symbol/side mismatch, account and order isolation, conflicting retained products, chronological product fence, offline preflight/shadow consumers, SQLite CHECK. Tests import the actual dependency-free runtime fence source directly. SQLite fixture schema is minimal; tests exercise the additive column declaration, not db.init or full fill_ledger.record. Two application integration cases authored in 80a740ac1c5063d5cd348fbd74f0634e08d6f253 (restart and repeat, legacy default), not executed.

## Remaining gates

No actual historical database inspected. The symbol-keyed projection and all runtime consumer/lease paths still require migration. Unknown historical identity remains unresolved unless exact retained evidence establishes it; no guessing. Actual broker/contract-note/capital evidence and strategy economics are outstanding. Full integrated regression/build and runtime deployment remain unverified. No production mutation or live permission change.
