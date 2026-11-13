# Retain merged PR changelogs in Sterling Pull Requests

Date: 2026-11-13. Source-only follow-up to merged PR #644.

## Why this is required

The initial in-app PR changelog viewer only queried GitHub `state=open`.
After PR #644 merged into `main`, the complete release changelog disappeared
from the app's Pull Requests report despite its source being in `main`. This
was a functional omission, not evidence that the release was deployed.

## Implementation

- Fetch a bounded first page of 30 recently updated **closed** GitHub PRs in
  addition to the existing complete, bounded open-PR inventory.
- Include up to eight PRs that actually have `merged_at`, preserving their
  complete (bounded 65,536-character) GitHub description, link and merge time.
  Closed-but-unmerged PRs are not represented as merged.
- Preserve `open_count` and aggregate workflow counts as **open PR metrics**.
  Merged PRs are explicitly marked `not_checked` for CI summaries so an old
  PR's check results do not inflate current failing workflow totals.
- Add `recent_merged_count` and `merged_history_available`; GitHub failures
  are displayed as **Unavailable**, not as an inferred zero.
- Keep source merge distinct from runtime status: a merged PR is marked
  `Merged into GitHub source · deployment unverified`. Users can expand and
  safely read the original PR body, search within it, and filter Open/Merged.
- Connected GitHub App and public read-only fallback both use the same
  `_collect()` inventory. No new host or user-selected endpoint is added.
- History is deliberately a *recent window*, not a claim to enumerate every
  merged PR in the repository. The canonical GitHub PR link is always present.

## Acceptance

- Source tests: 15 PR-report backend tests including merged #644 inclusion,
  unavailable history, bounded results and closed-without-merge exclusion.
- 14 focused frontend tests including merged vs open filtering, full changelog,
  source/deployment distinction, and malformed timestamps.
- No broker account, trading mode, Telegram token, runtime source, backup,
  user data or production publisher changed in this source-only amendment.
- Production access, maintenance safety, real GitHub App connectivity and
  public UI publication must still be verified separately.

Extended source regressions: 42 selected backend tests, 29 frontend/release tests, TypeScript and production frontend build passed.
