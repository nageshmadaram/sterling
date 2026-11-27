# Frozen product attribution parity

Continues 2c3b958c3d39d240cdb5883e8a4bec9cdc934924.

The existing strategy inventory reconciliation inferred exclusive product from mutable order-journal payload even when accepted fills retained contradictory raw or frozen identity. The downstream broker derivative comparison could consequently match quantity against an incorrect product key. d614fdf7f2a255c07fb3ff42608da841eedad15a includes raw_json and product_identity in the same read snapshot and refuses exclusive attribution unless the journal product agrees with every known retained product. Missing legacy product fields remain unknown, not imputed into the ledger. Invalid/malformed evidence or absent journal product makes the symbol unallocated. No accounting mutation, order execution or risk-policy change.

## Verification executed

Disposable Linux runtime, Python 3.13.5. Re-ran the existing 51-test offline fixture suite: 51 passed in 2.558s. The exact product_fence module matched Git blob 93b7fcdddb64b0a6ee24a210cc83580c72107518. Copied _product_evidence_matches verbatim from the remote reconciliation source; independently matched length 516 and FNV-1a 5d24ab0c. Executed 204/204 assertions against that exact fragment with the actual product_fence parser, including 196 combinations of valid/absent/invalid raw and frozen product and valid/absent journal product, six malformed raw payload cases and two legacy missing-field cases. These are helper checks, not full application or database integration.

Two application regression cases in dd1f81808ca7d15c3f35a25bc4940a70c4074ed4 and fab30accfb0722721e87d918eae8cf1dfef962fc exercise raw/journal mutation after a signed fill and assert no exclusive broker quantity match. They were authored but not executed.

Seven workflow runs on 2c3b958c3d39d240cdb5883e8a4bec9cdc934924 report failure; this is not a count of failing tests. Cloud shell was retried and still returns empty credit wallet. Full application tests, actual historical backup assessment, canonical product-keyed writer/reader/lease migration, broker and economic acceptance are not complete. No production mutation, merge, deployment or permission change.
