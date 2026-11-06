# Travis CI fallback when GitHub Actions cannot start

## Current user-authorized policy — 6 November 2026

The user authorized making `Work record` advisory and merging PR #539 despite
unavailable remote CI. Remove only `Work record` from required status checks;
retain the workflows, local validation, release metadata and UI release history.
Preserve the PR requirement, administrator enforcement and all other protections.
Do not substitute another required check without renewed authorization.
Travis and Actions continue reporting their authentic results as advisory
evidence. Queued, failed-to-start and unexecuted checks are not test passes.
Deployment compatibility gates and live-trading NO-GO remain in force.

The required-Travis activation procedure below describes the earlier proposal;
it is superseded by this policy and must not be applied automatically.

## Scope and operating model

This repository is private. GitHub Actions may refuse to start a job when the
account has a billing/authorization restriction. That failure has **zero
executed steps** and is not evidence that the source failed tests.

GitHub branch protection evaluates a configured set of check names. It has no
built-in `(Work record passes) OR (Travis passes)` rule. Accordingly this is
**not** a background switch that can change branch protection automatically.

The safe, stable policy is:

- Require the genuine **Travis CI - Pull Request** status from the Travis CI
  GitHub App. Do not require the blocked GitHub Actions `Work record` status
  *while this fallback policy is active*.
- Leave GitHub Actions workflows enabled for diagnostic/advisory evidence and
  restore them as required only after runner availability is independently proven.
- Keep a pull request requirement, code review and all other protection rules.
- Require a real successful Travis build on the **current PR commit**, not a
  stale, queued or fabricated check result.
- Run no order-entry, broker-connection, live-settings or production-deployment
  commands in CI. All `ENVIRONMENT=test` / paper-only values are test defaults,
  not permission to engage live trading.

## What Travis actually validates

The existing backend test suites remain mandatory. The updated Travis job
matrix introduces a fast `preflight` stage before the full `test` stage:

1. `python scripts/travis_pr_gate.py` validates the real PR head commit SHA
   against the synthetic merge commit's second parent (using Travis-provided
   `TRAVIS_PULL_REQUEST_SHA`), then checks committed release fields and the
   immutable pending KITE To-do record from the tested source tree.
2. Run the standard-library work-record tests and the new Travis gate tests,
   the secret scan and `git diff --check`.
3. `npm ci`, production frontend build/typecheck, complete Vitest suite and
   guidelines parser tests.
4. The previously configured trading safety, full Snapback and backend/data-lake
   regression suites.

All listed jobs contribute to Travis's authentic PR check. The Student plan
has one concurrent job, so completion may take longer. A queued Travis check
is *not* proof that Travis has available credits or can currently run.

**Limitation:** This credential-free Travis preflight validates the committed
release message and pending record, **not the actual GitHub PR description**.
The original GitHub Actions validator also checks the description. To retain
that particular guarantee, a human reviewer must compare the PR description
to its committed record (or restore GitHub Actions when available). Do not
expose a GitHub API token to untrusted PR test code to fetch a private PR body.

## One-time administrator activation

1. In https://app.travis-ci.com/github/nageshmadaram/sterling verify the private
   repository is active, **Build pull requests** enabled, Student credits and
   concurrent job capacity available. Inspect the Builds/Requests page for
   `not authorized`, `credits exhausted`, `branch excluded` or `skipped`.
   The `.travis.yml` base-branch allowlist admits main/dev PR targets.
2. Inspect the most recent **Travis CI - Pull Request** build for PR #539.
   Verify the exact head SHA, inspect all four named jobs, and require a
   genuine green result. No "queued" or missing job counts as passed.
3. Open GitHub repository **Settings → Branches**, edit the branch protection
   rule for `main` (or the applicable ruleset). Under *Require status checks
   to pass before merging*, choose **Travis CI - Pull Request** from the
   **Travis CI** app, replacing the **Work record** GitHub Actions required
   context while Actions billing is blocked. Preserve "require a PR" and
   other security rules. The connected GitHub integration cannot edit this
   protected setting; an administrator must do it in the UI.
4. Review the PR description against the saved work record, confirm the
   current Travis build passes, and let existing GitHub **auto-merge** perform
   an ordinary non-force merge. Do not use `--admin`, forged status contexts,
   direct pushes or rule disabling as an automatic fallback.
5. Revisit the protection rule once GitHub Actions billing is fixed and restore
   the original required `Work record` check when it executes successfully.

## Future PRs

Once that one-time rule has been saved, no per-PR manual switch is needed:
Travis builds PR merges, reports its native result to GitHub and blocks/permits
merging according to normal protection. GitHub Actions can fail independently
without blocking solely for their unavailable context.

This strategy is *Travis as the trusted required gate with GitHub Actions as
additional verification*, not an alternating automatic required-check policy.

## Publication and safety boundary

The frontend-only proof compares every backend file and mode except the five
explicit test files listed in `_BACKEND_NONRUNTIME_TEST_FILES`. That exception
does not cover the whole test directory: new or unreviewed backend paths still
block publication, as do dependency, configuration, application and API-contract
changes. Exempted test paths must be regular files, never symlinks. Three exact
Travis configuration/validator paths are also reviewed as nonruntime files.
The immutable loaded-publisher identity check remains mandatory.

**CI success != published Sterling.** After GitHub confirms a protected merge,
the operator's separately managed frontend publisher still checks the exact
immutable `origin/main` SHA, source compatibility with the *running* backend,
disk reserve, build integrity, and served SHA parity on local/dev/Cloudflare.

Do not change backend ownership, restart the trading engine, bypass
`BACKEND_OLDER_THAN_UI_UPDATE_AND_RESTART_BACKEND`, or enable real orders to
publish a visual update. Older backend source can keep a new frontend blocked
even after all CI checks pass.

## Review cadence

Review Travis student-plan availability before expiry; the original Travis
sunset note dated 2026-11-24 was obsolete for this requested fallback. Do not
auto-delete the alternative while GitHub Actions remains locked. If both
providers are unavailable, merging remains blocked until an administrator
chooses a safe and reviewed CI path.

## Historical backend failure diagnosis — 6 November 2026

Build `279129771`, job `641466172`, checked out
`ecab0f10fd1e3f454a097b3eca2a4f48207b9cee`. The attached excerpt stopped
around 1% of pytest. The recovered complete log reports **5 failed, 13,169
passed, 30 skipped, 2 errors** in the backend suite; data-lake tests report
**298 passed**. Dependency installation and compilation succeeded.

The corrections on PR #539 are confined to CI command scoping and test setup:

| Failure | Cause and correction |
| --- | --- |
| `test_publish_refuses_ui_newer_than_backend` | The compatibility proof also checks ancestry. Explicitly stub a rejected proof in this publisher test; retain the real fail-closed proof tests. |
| PR-report stale-cache test | Setting the cache timestamp to zero does not expire it on a worker with less than 30 minutes of uptime. Give these tests a controlled monotonic clock. |
| PR-report invalid-path test | The autouse upstream double replaced the function being tested. Restore the actual URL guard for this test. |
| Simulation cycle-health test | An earlier test left the tenant's cycle error in memory. Isolate cycle state in the tenancy API fixture. |
| Route-auth coverage | Telegram sign-in exchanges fresh signed initData rather than an existing access token. Document this exact sign-in route alongside password login; retain forged/stale/unlinked-user rejection tests. |
| Two offline admission teardown errors | The public Kite browser-login preflight used a separate HTTP client. Supply an in-memory HTTP transport for that client while retaining real preflight validation and the socket guard. |

The frontend job also uses subshells for every `cd frontend` command, so
Travis's persistent shell cannot accidentally enter `frontend/frontend` after
installation. All four jobs and their check identities remain unchanged.

These changes do not modify backend runtime behavior, broker settings or the
frontend/backend compatibility proof. Local verification is recorded in the
repair commit and the live KITE To-do; it is not a successful Travis result.
At investigation time, build `279138458` was still queued on PR head `c2fc8af`.
It cannot validate subsequent corrections: require a new genuine Travis build
for the updated head before treating this PR as CI-verified. Live trading
remains **NO-GO**, and merge/publication/deployment require their own evidence.
