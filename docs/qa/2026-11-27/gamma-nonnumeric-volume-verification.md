# Gamma nonnumeric volume verification — 27 November 2026

Source prior to fix: 1b8cf812bd00e64dd276da7ceaf2bc236795b730. Patch 630153e7b9715a5eec1b698db8ed8cb0a2736af4. Regression module c2865b9bb1f2f51d724b8f6d0e2872442d4a8a6f.

The shared candle adapter uses float(value or 0). Empty strings, empty containers and numpy false booleans could be converted into apparent measured zero volume despite the previous None/Boolean guard. The closed historical option validator now accepts only primitive int, float or numeric string values and checks finite numeric conversion before invoking the adapter. Genuine zero and numeric strings remain accepted.

Executed isolated Python 3.13.5 source-fragment probe with fixture Candle and source-equivalent observed_oi helper. Before validator fragment matched remote length 2326, FNV-1a 37d490dc; adapter matched length 1357, FNV-1a f773fdd0. Patched validator length 2603 / FNV-1a 15e94ea1, SHA256 bce6a0a10aa8f55b631ec71e3d34d4d37e1025c8c9a39123671a9c63e2ce5e34, checked against prospective remote patch before commit.

22 cases: before 14/22 passed; after 22/22 passed. Eight before failures: list-row volume empty string, list, dict, tuple, numpy false Boolean; dictionary-row volume empty string, list, dict. Included valid numeric zero and numeric strings, missing/invalid/nonfinite volume, and future-bar exclusion. No after failures.

21 additional pytest parameter cases authored; full application tests not run. This is historical data integrity, not economic evidence, broker execution validation or production certification.
