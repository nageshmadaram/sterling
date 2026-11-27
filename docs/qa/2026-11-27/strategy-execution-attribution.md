# Canonical execution attribution candidate — 27 November 2026

Scope: the four original strategies; preserve order journal and signed ledger as authoritative. New read-only endpoint and diagnostic submission-attempt recorder do not grant execution or promotion rights. No deployment.

## Isolated test receipt

Source head when tested: db0a77847d69011b0ac168bad64d30ff7a1ed0ea. Executed Python source fragments copied from the candidate and matched to connector-returned character length and FNV-1a (32-bit) checksum:
- strategy_execution_attribution.py: from def _group through immediately before def build_report, length 1024, FNV-1a 0296f401.
- strategy_execution_attempts.py: REASONS through immediately before def _identity, length 1976, FNV-1a 5fff7e62.

Observed stdout: Passed 50 / 50; Failures []. Cases: five explicit strategy identities (including two SuperTrend aliases), five fill identity mismatches, three missing lineage fields, no/empty/ambiguous order links, non-focused strategy, exact Decimal addition, three nonfinite monetary values, all 22 allowlisted reason prefixes, four allowlisted specific rejection statuses, unknown and empty errors. These are isolated functions with fixture objects, not integrated SQLite, API, production, broker or economic tests.

## Remaining gates

Ten application integration cases authored, not run. Need actual database migration and query snapshot regression, owner authorization and simulation reset verification, canonical wrapper latency and failure-injection tests, UI integration, original setup/campaign identity and pre-service rejection evidence, precise strategy-owned inventory and fees, accepted economic assessments. New attempt recorder excludes simulation until reset-generation fencing is integrated; no inference from missing attempt rows, exceptions, cancelled calls or unreturned intent keys. Synchronous diagnostic write uses short SQLite lock wait but disk sync/OS scheduling are not bounded by the busy timeout. Never interpret recorded account-level realized delta as strategy profitability. Separate realized P&L events and signed-ledger deltas are not combined. No formal closure claimed.
