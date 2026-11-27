# Gamma historical raw OHLCV verification — 27 November 2026

PR #870. Rebased the narrow raw-field validation on concurrently updated candidate 04f022c92270ae70b835f9b1cc856453a6637936; preserve its existing converted OHLCV and clock coverage checks. Source patch 151dc09fb3569615799f269aa239afd35ca4e12d; tests f1f218e4f015d6744f2ab6e69e40d47827dfb366.

The legacy conversion uses float(value or 0). Missing volume and Boolean volume may become apparently genuine numeric observations. Reject None or Boolean values for all five raw OHLCV fields of eligible closed option bars. Genuine measured zero volume/OI remains valid; future bars remain outside this validation boundary.

Actual Python 3.13.5 isolated execution with extracted historical validator and legacy adapter and a fixture Candle object. Exact remote/local fragments matched lengths/FNV-1a: before 2586/10460f17, after 2858/41685ded, adapter 1239/cde27ab1. Before SHA256 4a0b545c7aad1c3994a1503f5633c013197842262b30c4555a2297d6be2d66ff; after 2becd9cf9eef67dbe3043dfd9593047e05429602014b659f096f432664428bf5. Probe SHA256 7b6cde336b9be1fd89bce34e0899ed359492f84ecb2bae2b6dd92ff6fa1157c2; stdout SHA256 78356d5b8d27450533b70020e4c0004d399b23e95b1f031171dc58ea9cbcd30e.

Before: 19/22 passed, three failures (missing list volume, Boolean volume, missing dictionary volume accepted). After: 22/22 passed. Checks include valid rows, measured zero OI/volume, numeric strings, malformed OHLCV, missing OI, duplicates, future-bar exclusion and dictionary rows. Sixteen additional application regression cases authored but not executed. No whole-module import, market provider or live broker evidence, formal closure or economic acceptance.
