# Sterling broker stack — nonproduction hosted review evidence

Date: 2026-11-13. Status: **draft source only, not production release approval**.

## Confirmed CI gap

The repository's existing `.github/workflows/ci.yml` and `.github/workflows/work-record.yml` both select pull requests whose **base is `main`**. The broker/Telegram engineering chain is deliberately stacked on feature and security branches, not `main`. Consequently PR #641's reviewed `7fda951f7b0c3a5cee78bd5f1a24c6c16cc011d6` and PR #642's reviewed `ee7ac2100c4e0971ec0d07355c84694dfdf15dff` had **zero** reported GitHub Actions check runs when checked. Mergeability does not imply that CI or independent security approval passed.

## Additional review-only workflow

`.github/workflows/broker-review-qa.yml` adds **three** independently reported, credential-free GitHub Actions jobs for broker-focused branches:

- Source integrity: read-only checkout, work-record validator, policy unit tests, diff-whitespace check and secret scan.
- Broker backend: pinned Python dependencies; 177 selected synthetic tests covering admin authorization, cross-tenant profile ownership, login preferences, Kite assisted verification, pending orders, active SIPs, and idempotency protection. Existing broad Kite router fixture failures are **not hidden** and remain a separate modernization/release blocker.
- Broker frontend: locked Node 22 packages, media CSS preparation, TypeScript typecheck, 93 focused Broker Studio/Administration/ConnectPane UI tests, and frontend production build **without publishing**.

Triggers: branch-scoped `push` for `feat/broker-*`, `security/broker-*`, and `ci/broker-*`, plus `pull_request` with a broker branch as the PR base or `main`, and manual `workflow_dispatch` when GitHub permits. `contents: read` is the only GitHub permission. The workflow does not access Kite, Telegram, trader credentials, deployment keys or production services. It never changes the default required branch-protection checks.

## Acceptance distinctions

| Signal | What it proves | What it does not prove |
|---|---|---|
| Local test suite green | Synthetic feature behavior in one isolated development environment | Hosted CI status or deploy compatibility |
| GitHub Actions run green at exact reviewed SHA | Selected tests executed in a hosted runner against that commit | Full repository gate, security approval or production broker readiness |
| No check runs / absent runner | No hosted evidence | NOT a passing check |
| GitHub PR mergeable | No known Git conflict at this moment | No independent approval, merge or deployment |

If the GitHub Actions provider is disabled, runner billing is unavailable, or workflows cannot be scheduled, the release remains blocked; do not mark a synthetic local result as a hosted check. Once stacked PRs become ready, also validate the **entire cumulative diff** against `main` with the standard required CI, resolve existing legacy test harness issues, obtain independent security and broker-risk signoff, and prove actual rollback and broker-safe release. SAFE_MODE/HALT and all live-execution restrictions remain in place.
