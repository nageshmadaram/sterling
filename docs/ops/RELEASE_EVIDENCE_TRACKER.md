# Sterling Tools → Release Evidence Tracker

## Scope and admission
This implementation adds a read-only page in the KITE Tools sidebar and the System/Work & Delivery module list, reachable via `/kite?page=release-tracker` after authenticated KITE-workspace admission. The existing GitHub *view* permission is also enforced by both backend report adapters. The page cannot create, merge, or edit PRs, mutate branch rules, start workflows, deploy software, authenticate brokers, or submit/modify trades.

Two repositories are explicitly allowlisted: `nageshmadaram/sterling` and `nageshmadaram/sterling-v2`. Their code and CI evidence must never be conflated. The shared GitHub App must have read access to each repository; if it lacks either, that repository is **unverified** rather than silently absent.

## Evidence endpoints
- `GET /api/v1/ops/release-tracker/index`: resolves both current `main` heads and all open PR heads across bounded pages. Historically relevant PRs #465, #567 and #568 (Sterling), and #15 and #46 (V2), are inspected even if closed. The index is server-cached for up to 45 seconds; the frontend polls every 60 seconds while the page is mounted.
- `GET /api/v1/ops/release-control?repository=sterling|sterling-v2[&pr_number=N]`: re-resolves the selected current head before returning bounded GitHub Actions workflow runs, exact jobs/steps, GitHub check-runs/annotations, provider commit statuses, reported required contexts, and rule/merge metadata. Existing backend token and permission handling is retained. Cached CI observations are scoped to the exact SHA, repository and credential; PR draft/merged state is fetched anew.
- `GET /api/v1/ops/delivery-view`: Sterling runtime site observations and backend/frontend compatibility proof (not for V2).
- `GET /api/v1/deployment/control/status`: independently observed GitHub/fetched/published/Cloudflare frontend and running-backend identities.

All four are authenticated, read-only requests. Current URL, CI controls, and broker/trade paths cannot be supplied to upstream API callers. The page cannot use a green checkmark to change any server-side authorization state.

## Status semantics
- **Verified** means a specific bounded observation has been obtained and is fresh enough for that *observation*, not production approval.
- **Stale** means evidence timed out, a source head changed, or available snapshots disagree.
- **Unverified** means no authoritative observation, missing/incomplete provider coverage, inaccessible branch rules, unavailable backend endpoint, or missing dated independent artifact.
- **Blocked** means a concrete blocker or a mandatory fail-closed gate is present.

The manual validation checklist is volatile, in-memory UI state. It never certifies sign-off, broker flatness, rollback, restore, security, or release approval. The comparison log records page-session observations only, not a persistent auditable event stream.

## CI classification policy
Provider failures are partitioned into:
- Infrastructure: **billing**, **payment**, **spending-limit**, **payment-or-spending (explicitly ambiguous)**, **no-runner** (requires explicit provider description or annotation).
- **Environment**: explicit external/disk/package/network failure diagnostic.
- **Application-test**: explicit assertion/failing-test diagnostic in a provider annotation.
- **Test-step-failed**: an executed step named like a test failed, but underlying cause is unknown.
- **Unclassified**: no verified diagnostic or step evidence.

A workflow failure alone (including startup failure) does not prove a test assertion failed, nor by itself prove no-runner. GitHub Jobs/step metadata and check annotations are bounded; raw logs remain at their approved provider links to avoid exposing token-bearing logs through Sterling. Travis evidence is limited to GitHub's commit/check status records and original approved Travis links when visible. Without Travis API authorization/runner logs, **Travis job-level failure causes remain unverified**. Missing GitHub App permissions and failed provider calls must never create a green CI status.

## Outstanding independent evidence
The evidence matrix explicitly keeps the following unverified until separately validated and attached to exact release SHAs: MFA, login-only routing, authorization and tenant isolation; backup coverage and isolated restore; rollback and frontend/backend compatibility; mobile/SuperTrend; Echo/Space/Safari; canonical V2 SELL remainder and GTT; raw SQLite/reset fences; cross-store crash recovery; fresh Kite inventory and protective stops; UNKNOWN-order recovery; SAFE_MODE/SHADOW, live authorization, and independent approval.

## Non-negotiable safety boundary
This feature must never:
1. Merge a draft or bypass branch protection, billing/payment/spending or CI limits.
2. Execute, cancel, repeat or modify broker trades, orders, positions, GTTs or protection.
3. Turn on live routing or relax fail-closed trading, exposure, recovery, MFA or tenant guards.
4. Treat a dashboard checkbox, passing UI test, source merge, matching SHA or cache as a production release receipt.

A separately authorized operational workflow and independent reviewer remain responsible for any eventual merge, deployment, live-broker approval and release certification.

The GitHub message 'payments have failed or your spending limit needs to be increased' is classified **payment-or-spending (ambiguous)**; 'job was not started' alone is not evidence of a no-runner incident. Resolving this account restriction requires GitHub account administration; no CI protection is bypassed.

The smallest-safe next-action panel prioritizes an explicit **GitHub Billing & plans** account investigation when the provider reports payment failure OR a spending-limit restriction. It must not claim one cause is confirmed, treat a missing runner as the root cause, or request a test fix before jobs have actually started.
