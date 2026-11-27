# Product-key shadow integration — executed verification

Verified candidate 78c49dc271c5d3c60ebfe3cc2027889625955fb4 in a disposable local Linux runtime. This is not a full Sterling backend/frontend test or a production database migration.

Exact GitHub blob verification using git hash-object:
- audit_product_key_migration.py: 5a58a2819f3b655f864cbf560b0b081bc764b6ea
- test_audit_product_key_migration.py: 6f85ad455c1f892ab250160cb068dac9056fec7e
- build_product_shadow.py: fa80ce707251a4495d6ab41e4da739c418d563df
- test_build_product_shadow.py: afa7ae5c089a5b6f481e9e9f03084481a6dd7918

Executed in the directory containing all four files:

```text
python3 -m unittest -v test_audit_product_key_migration test_build_product_shadow
Ran 23 tests in 2.321s
OK
```

All 18 preflight and five shadow integration tests passed with the real preflight dependency and actual SQLite fixture databases. The failure cleanup test deliberately injects an exception in write_shadow; it verifies no partial publication, not power-loss recovery. The successful integration verifies two product-keyed inventory rows, three fill mappings, Decimal cost basis and P&L, source SHA-256, private output permissions and no cutover authorization. Also verified preflight rejection, sidecar rejection and no overwrite.

## Next required evidence

Run the preflight and builder against a verified stable offline self-contained backup on the owner's machine. Never use the active trading database. A clean report is not broker reconciliation, economic validation or authorization to alter runtime accounting. The shadow is a separate projection, not a full application database.

From the four-file QA directory:

```bash
python3 audit_product_key_migration.py --snapshot "$OFFLINE_BACKUP"
python3 build_product_shadow.py --snapshot "$OFFLINE_BACKUP" --output "$NEW_SHADOW_DB"
```

Both variables must identify explicitly selected paths. Output must not already exist. The build publishes using a hard link on the output filesystem; a filesystem without hard-link support fails rather than replacing an existing destination.

The cloud machine remains unavailable due to empty credits; full application regression output has not been provided. No actual historical snapshot has been assessed; the canonical runtime schema and all consumer paths remain unmigrated. No production release or live permission change.
