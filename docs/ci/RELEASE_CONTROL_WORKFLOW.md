# Release control on the existing KITE > System > Pull requests page

## Scope and state boundaries

This change **extends** `PullRequestReportPane`, retaining its existing PR
inventory and filter, `DeliveryFlowView` source → CI → main → build →
compatibility → site diagram, shared admin-managed GitHub App, and administrator-
only `GitHubMergePanel`. It does not create a competing page or workspace.

The new `ReleaseControlSection` adds an on-demand **read-only** source/CI
inspector, conservative blocker board, timestamped evidence matrix, ordered
smallest-safe actions, observed-event timeline, and operator validation
checklist. All are scoped to a resolved `main` HEAD or a numeric PR.

The backend route is `GET /api/v1/ops/release-control` with optional
`pr_number`; its calls are restricted to `nageshmadaram/sterling`.
It authenticates the Sterling user, rechecks Integration visibility and uses
the already-installed shared GitHub App read-only token. The selected SHA is
**resolved on the server on every request**. Browser-supplied SHAs, arbitrary
GitHub URLs, repository names, broker commands and deployment operations are
never accepted. The response contains no installation credentials.

The inspector fetches GitHub Actions workflow runs for the selected SHA,
up to 10 runs and their first 100 jobs, each job's recorded steps, commit
check runs, bounded failure annotations, commit statuses and available
main branch-protection and active-ruleset contexts. The service resolves
the current GitHub main/PR head **on every request**, then caches only the
costly CI observations for up to 30 seconds under the exact SHA and token
fingerprint. PR draft and merge lifecycle is fetched anew even when CI is cached. It never interprets a workflow failure
as proof of an application-test failure. The classification is:

- `infrastructure/no-runner`: provider `startup_failure` or an explicit
  annotation stating the runner/job did not start.
- `test-step-failed`: an executed step named as a test failed, but a
  test assertion or application defect has **not** been established.
- `application-test`: bounded provider diagnostics explicitly identify
  an assertion failure (not merely a test-named step).
- `unclassified`: every other unsuccessful or incomplete result.

Only original GitHub/Travis links give complete provider logs. The page
shows **reported** failed steps, check outputs and bounded annotations;
it does not scrape inaccessible Travis logs, fabricate job conclusions,
or elevate a diagnostic class into a certification. Potentially sensitive
diagnostic lines are redacted. Pagination/truncation, unavailable App
permissions and refresh errors are exposed as incomplete/unverified.

## Hard release invariants

- Draft PR = visible source, not ready for merge; backend merge flow continues
  to reject drafts. The new section offers no merge action.
- Source merged to `main` is not a deployed or approved build.
- GitHub Actions/Travis results are not interchangeable with runner execution.
- Required check evidence covers accessible branch protection **and**
  active branch rulesets. If either cannot be inspected, the policy gate stays
  unverified. Merge queue rules block direct merge; reviewer rules never
  substitute for a separately signed independent review.
- Exact publisher `compatibility_proof` must match the selected frontend
  SHA and observed backend SHA to be called verified. No backend restart.
- Local, dev and Cloudflare probes must return matching **served build IDs**;
  the report never equates an open/merged PR head with a main build.
- Mobile, Echo/Space, backup and independent-review gates remain **unverified**
  without external evidence. User checklist marks are transient local notes,
  never verification or approval.
- Live broker routing is always marked **blocked**. SHADOW / SAFE_MODE /
  kill-switch / fail-closed gates are not touched.
- No UI state initiates a deployment or represents production approval.
  Separate release and trading authorization remains mandatory.

## Operator validation

1. Open Sterling > KITE > System > Pull requests and scroll to **Release
   control**. Verify the previous PR report and delivery diagram are present.
2. Choose `main` or an open PR; optionally enter a known numeric older PR.
   Confirm the section resolves a full current head SHA from GitHub.
   Change the remote PR head and refresh; an outdated inventory must show
   **stale**, not an inherited green state.
3. Expand CI workflows, jobs, failed steps and commit statuses. Compare the
   displayed names and annotations with original GitHub job logs. For a
   `startup_failure`, confirm `infrastructure/no-runner` but **no**
   application-test failure claim. For a failed test step, confirm the
   recorded test name and classify the cause as unproven until an assertion
   is visible in the provider evidence. Provider-specific Travis job details absent from
   GitHub remain unverified and link to the provider.
4. Select a draft PR and confirm it remains blocked from merging in the
   existing administrator-only merge preview. The release-control section
   has no separate merge action.
5. Confirm source, required checks, backend compatibility, three site
   probes and all acceptance gates show distinct statuses, with timestamps.
   A changed SHA or stale backend evidence must never remain verified.
6. On mobile, check all panel widths, workflows and matrix horizontal
   scrolling, keyboard controls, accessible labels, Echo/Space playback
   and SuperTrend signal cards. Record device/browser and actual findings.
7. Test backup creation and **isolated restore**; independently review the
   exact release SHA. Attach references in the operational evidence record.
   Do not mark these gates verified from a local checklist tick.
8. After **separate** release authorization and rollout, verify `local`,
   `dev` and current `Cloudflare` served IDs independently. Do not infer
   publication from this PR's merge or from a supervisor timer.

## Validation and delivery status

Source files and synthetic regression tests are added to the feature branch.
No frontend production build, Python/pytest run, real GitHub App read,
browser/mobile session, backend rollout, backup restore, independent reviewer
approval, or live served-origin HTTP check has been executed in this session.
Those checks remain **UNVERIFIED** until performed in an authorized runtime.

Backend code is part of the change; publication is **not** eligible for the
frontend-only promotion path. Keep this PR draft while evidence and review are
pending. Do not merge, deploy, enable broker execution or loosen policy
based on the new dashboard.

## Implementation and failure containment

- Frontend: `ReleaseControlSection.tsx`, `releaseControlModel.ts` and
  responsive CSS, imported from the existing `PullRequestReportPane`.
- Backend: fixed-repository service `github_release_control.py` and
  permission-gated GET route in the existing operations router.
- Synthetic tests: `releaseControlModel.test.ts`,
  `backend/tests/test_github_release_control.py`, and browser scenarios in
  `frontend/e2e/delivery-flow.spec.ts` (phone/desktop, draft, missing job
  steps, keyboard checklist, accessibility).
- Strict runtime payload validation refuses nested malformed jobs/checks,
  unexpected PR identities and absent ruleset metadata. Duplicate check
  contexts retain their own failure annotations; no older passing record
  can silently override another recorded failed check.
- Existing `DeliveryFlowView` query cache/contract is reused; publication
  and compatibility are independent observations and cannot be inferred
  from GitHub check conclusions.
- If backend route is absent (older runtime), the section displays an
  unavailable state and all critical gates remain unknown/blocked, never
  a synthetic successful release.

## Latest source audit (2026-11-07)

The previous UI parser could accept malformed nested jobs and annotation
objects. It now validates the full bounded response shape before rendering.
The release model also refuses to greenlight CI while a distinct provider
status remains pending, or to declare branch rules satisfied without an
accessible ruleset result. The previously uncached endpoint's repeated job
queries are now bounded by exact-source, credential-scoped 30-second caching.

The newest inspected draft PR head at the time of review was
`85d0e54e8207dd70ac1add5c84b4ff41a713d02e`. GitHub reported
failing workflows; sampled failed jobs reported no executed steps. This
does **not** establish an application-test failure or independently prove
an infrastructure failure. Full runner logs were unavailable; no live
test result or remote CI success was inferred. Subsequent commits on
this draft branch require fresh head-SHA checks.

Source and test files were updated via GitHub, but there is no clone of
the private repository in this execution environment. Therefore no full
frontend compilation, backend pytest, Playwright run, remote browser,
deployment, restore rehearsal, or production verification is claimed.
