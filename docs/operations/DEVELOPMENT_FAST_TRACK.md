# Private development fast-track (owner-directed 2026-12-02)

## Active until explicitly revoked or customer launch, whichever comes first

Scope: all Sterling components in private development, not Sterling V2 and not customer/live-trading authorization. This supersedes earlier contributor-level mandatory CI/CD, TDD, review, tracking, and PR requirements for private development. Keep implementation changes focused and report their actual state.

- Direct commit and push to dev is the default; a PR is optional if repository permissions allow. Do not create or wait for independent reviews, hosted CI/CD, local test suites, coverage reports, mandatory work-record hooks, or test evidence solely to land development code.
- Existing test files, Makefile test targets and archived workflow definitions remain available for later use. Do not start Actions or Travis jobs for development delivery. Use `[skip ci]` on development commits while any provider triggers remain enabled.
- Separate code push from runtime deployment. Deploy development builds via the existing manual release entrypoints, using advisory CI rather than required CI; a build needed to create a runnable application is not an optional test. Do not claim an application is deployed from a Git push alone.
- Routine deployments must follow [the canonical no-redundant-recovery policy](ROUTINE_DEPLOYMENT_RECOVERY.md). No automatic pre/post backups or repeated full restoration; use only validated, explicit recovery-reuse profiles. Missing evidence blocks. Keep full certification, live-entry safeguards and scheduled recovery separate.
- Do not bypass enforced GitHub protections. The owner may separately change repository administration settings. The dev branch was reported unprotected; main was reported protected and the integration could not read its classic protection configuration. No repository settings change is claimed here.
- Preserve live-entry OFF, SAFE MODE, kill switch, account authorization, tenant isolation, broker reconciliation, recovery integrity and operational restart safeguards. A private development release is not a live-entry or public customer approval. Existing public endpoint must not be interpreted as a new customer launch authorization.
- Record checks not run as NOT RUN, with no false passes or approval claims.

## Restore before customer launch

Restore the exact archived CI configuration files to their original paths, re-enable GitHub Actions and Travis in their respective provider settings, restore the pre-fast-track contributor instructions from the baseline commit, reinstate required review/check rules using the owner-approved launch policy, and perform release validation and live-entry authorization separately. Baseline: `8b97c2fa6e073e79963e9df6d6fe32d282e4ae42`. Original source files are preserved in Git history; archived workflow paths retain their original basenames. Do not delete tests or fabricate historical evidence.
