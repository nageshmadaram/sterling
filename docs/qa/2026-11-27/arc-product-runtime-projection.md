# Product-keyed runtime projection (diagnostic)

Continues 90ac78687af7d54b5614efbafa43ad67f9f13e84. The canonical ledger and every existing trading/risk consumer are unchanged. New product_inventory.project derives exact account/uid/exchange/symbol/product cost bases in one query-only transaction, including closed product keys, per-key lot size, recorded fee coverage and frozen-fill count. It refuses unknown/contradictory identities, cross-owner order collisions, signed/additive overlap, invalid fill chains, missing or tied exchange timestamps, retained conflicts, multiple active product keys, and inconsistent legacy projection/per-increment P&L. Empty retained history is not proof of broker flatness. The new fill_ledger.product_holdings wrapper is opt-in diagnostic only and does not expose a public endpoint. Decimal money is retained, not contract-note evidence.

## Executed tests
Local disposable Linux tree /tmp/sterling-product-identity-qa, Python 3.13. Existing runtime fence and three earlier test suites matched their recorded Git blobs; new module and tests match Git blobs:
- product_inventory.py: 81431d9cfed720120329609c3a9ec9d99c207e65 (62cf241c3568de9fb78a942769ef0e2831f4c969)
- test_product_inventory.py: 2a0580d6a6254cb67303eba3505fbd5c5e34c117 (ac04f2411bc3faf3c6c7fa03f01e44b1028ae4af)
- corrected shared fixture: 709f0b14f8650aa9b70ec5796fb3beca35971c65 (6e0cc5b914298c76566d038278dba79eb5418427)

Initial 50-case run: 14 errors from positional INSERTs in the reused fixture after adding columns. Corrected explicit insert column lists, added signed/additive overlap case, and executed:

```text
python3 -W ignore::ResourceWarning -m unittest -q test_audit_product_key_migration test_build_product_shadow test_frozen_product_identity test_product_inventory
----------------------------------------------------------------------
Ran 51 tests in 2.310s

OK
```

17 new projection tests + 34 existing migration/identity tests. Existing fixtures emit unclosed connection ResourceWarnings under Python 3.13; suppressed for final run, not fixed in this pass. Fixture schema is not the production schema. Tests import actual product_inventory and product_fence modules; no full application db.init, fill_ledger wrapper, broker or runtime cutover test. The wrapper (51fda4d9df0ec57bd0861441dcdecc2857ddcec5) remains unexecuted in application context.

## Next acceptance gates
Actual offline historical backup assessment, product-keyed canonical writes and reads, product-aware lease/risk/management paths, historical reconciliation, broker positions and contract-note evidence, full application regression/build and economic acceptance remain pending. The diagnostic projection is deliberately conservative and may reject incomplete retained history; do not replace current risk/exit readers or enable simultaneous product exposures based on its output. Query cost at production scale not measured. No deployment or broker permission changes.
