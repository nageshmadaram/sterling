# Sterling GitHub Actions: runner not assigned (11 November 2026)

## Observed evidence (not a diagnosis)

At the source-only merge of mandatory-user-TOTP PR #606, `main` became
`89a200d88baae886d19fd2d530d897a97de64bab`. GitHub Actions workflow
`CI` run `42922292869`, along with Work record and regression/theme gates,
reported failure within seconds. Sampled job API responses showed:

- `runner_name: ""` (no identified runner)
- `steps: []` (no executed job steps)
- `conclusion: "failure"` or `"cancelled"`

`GET /repos/nageshmadaram/sterling/actions/permissions` returned
`enabled=true` and `allowed_actions=all`. The repository has **zero registered
self-hosted runners**, which is normal for workflows configured with
`runs-on: ubuntu-latest`. These facts do **not** prove an application test
failure, billing cause, or GitHub-hosted runner outage. Root cause remains
**unverified** until account/workflow diagnostics are accessible.

## First-response procedure

1. Resolve the current immutable SHA before inspecting failures:
   `gh api repos/nageshmadaram/sterling/commits/main --jq .sha`.
2. Inspect recent runs:
   `gh run list --repo nageshmadaram/sterling --branch main --limit 20`.
3. Inspect a failing run and its job IDs:
   `gh api 'repos/nageshmadaram/sterling/actions/runs/RUN_ID/jobs?per_page=100'`.
   Confirm the exact `head_sha`, assigned runner, steps, timestamps and conclusion.
4. If steps are empty, the job did **not** execute its tests; do not claim
   a green or red application regression from that check. Inspect the run's
   annotation/error in GitHub's web interface and status details.
5. A repository/account administrator must inspect **Settings > Actions >
   General**, and the owner account's **Billing and licensing > Actions**
   usage/budget/payment restrictions, account status and available minutes.
   Check GitHub's current Actions status if the account settings show no block.
   These checks require owner access, not a source-code modification.
6. Fix the **verified** infrastructure cause. Re-run the same immutable SHA
   normally. Confirm each job actually acquired a runner and executed all
   expected steps, including actual test command logs and results.
7. Keep the existing security/release checks fail-closed. Never spoof
   statuses, suppress mandatory workflows, weaken release tests, or apply
   repository protection overrides just to obtain a passing marker.

## Separate source-side failures resolved in follow-up

- Inherited SDL budget violation: previous `numericFontSize=2361` (budget
  `2312`), `numericRadius=1157` (budget `1133`). Pixel-identical replacements
  using existing 12px/4px/8px SDL tokens reduce these counts without changing
  the budget or introducing new font/radius values. The full React suite passes
  3270/3270 tests locally.
- A standard GitHub merge generates a generic merge message that omits the
  reviewed head commit's work-record fields. The GitHub `Work record` and
  Travis preflight now inspect the merge's **second parent** on a normal
  two-parent merge and continue to validate the actual committed tracking
  record. Direct commits still validate their own message; unexpected history
  fails closed. This corrects source preflight, not host-runner assignment.

## Release boundary

GitHub source merge is **not** live deployment. Sterling's local publisher
may fetch `origin/main`, but its backend/UI compatibility check must block a
new frontend if the backend runtime cannot safely serve it. Mandatory TOTP
requires deliberate key provisioning, encrypted database backup, a verified
restore rehearsal, compatible frontend/native/Telegram client rollout, an
administrator recovery plan, real external login/MFA tests, and independent
security review. Never restart, replace, or authorize the live broker-owning
backend solely to make a CI or frontend marker green.
