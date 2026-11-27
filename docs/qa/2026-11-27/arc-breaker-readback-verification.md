# Arc drawdown breaker read-back verification — 27 November 2026 IST

Related #383 and PR #867. Before source e9267fcd3eff94bdcf296929af8acd90c6c83276; after source 93ea9953a27753aeec9b91ff908b752926b7017f. Later regression-only update a7aebcda3b8d696b27d8d019fe59c097ef3fc0da.

## Executed isolated component probe

Python 3.13.5, SQLite 3.46.1. Retrieved exact source from both GitHub refs and reconstructed LF-preserving fragments in an isolated Python process. Verified FNV-1a and length against independently retrieved remote fragments:

| Fragment | Length | FNV-1a |
|---|---:|---|
| Before _persist_breaker | 512 | ff13247d |
| After _persist_breaker | 888 | 626b9f7f |
| After _BREAKER_KEY through _persist_breaker | 3372 | 4e0f05f2 |
| After drawdown_multiplier | 2172 | 378d291b |

The complete risk/circuit_breaker.py matched Git blob 6c1af2ac06601a89d99d0f27b18ce7b7092fc3c3. Before probe substitutes the verified baseline persistence fragment into the otherwise same extracted component. Each case uses a fresh temporary on-disk SQLite database, real commits, a reduced system_config table and controlled storage faults. The production DB adapter and actual durable halt function are replaced by the fixture DB and a spy that records halt requests. In-process cache clearance models restart of the breaker only.

## Observed output

| Case | Before | After | Before verdict | After verdict |
|---|---|---|---|---|
| Initial missing read-back | 1.0 clear | 0.0 storage_unavailable | FAIL | PASS |
| Initial unreadable read-back | 1.0 clear | 0.0 storage_unavailable | FAIL | PASS |
| Initial silently lost write | 1.0 clear | 0.0 storage_unavailable | FAIL | PASS |
| Initial explicit write error | 0.0 storage_unavailable | 0.0 storage_unavailable | PASS | PASS |
| Increased peak silently lost | 1.0 clear | 0.0 storage_unavailable | FAIL | PASS |
| HALT transition silently lost | 0.0 halt | 0.0 storage_unavailable | FAIL | PASS |
| Normal peak persists across cache reset | 0.0 halt | 0.0 halt | PASS | PASS |
| HALT recovery after cache reset | 0.0 reset | 0.0 reset | PASS | PASS |

Before 3/8 passed; after 8/8 passed. For storage fault cases, PASS additionally requires a halt request; initial failures must not publish a cached breaker. The baseline HALT-transition case returned zero but did not request a durable halt, so it fails the specified criterion.

Reproduction: use git show on the two immutable refs for backend/app/services/kite_engine/state.py; extract from _BREAKER_KEY through just before _halt_breaker_storage and drawdown_multiplier through just before drawdown_status. Execute those with the actual risk/circuit_breaker.py and fixture adapters as described. Run initial faults after the first write call; prime normal peak of 1,000,000 and then use 1,200,000 for peak update and 880,000 for HALT update. For restart tests clear the breaker map and use 1,080,000 against a 1,200,000 peak or 990,000 against a latched 1,000,000 peak.

## Limits

No full app module import, real broker order, production DB, host restart, actual SAFE_MODE file write or broker lifecycle acceptance. This is a narrow component receipt, not a new canonical Arc dossier closure or economic acceptance. Newly authored full application regression cases were not executed. PR CI and regression jobs had no reported steps and backend log retrieval returned BlobNotFound. Do not close #383 until its integrated acceptance criteria are satisfied.
