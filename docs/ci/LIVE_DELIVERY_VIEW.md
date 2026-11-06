# Pull Requests: live delivery view

The Pull Requests page observes source → PR → CI → main → build → compatibility
→ publication. Select horizontal or vertical orientation; the preference is
saved locally. The page occupies the full workspace without changing saved
trading dock positions. Selecting a stage opens its explanation; selecting a
PR changes the commit being followed.

## Evidence and freshness

- Runtime observations refresh every 15 seconds while the page is visible;
  static build probes are cached for 10 seconds on the server.
- Authenticated GitHub snapshots are cached for 60 seconds, scoped to the
  Sterling user and credential. A failed refresh retains a labeled stale
  snapshot. Disconnect/expired authorization never reuses a prior report.
- The server probes local 5180, dev 5174 and the current supervisor-recorded
  `https://*.trycloudflare.com` address independently. No public URL is hardcoded.
  Arbitrary origins, redirects and credential-bearing URLs are not probed.
- Source/merge information comes from GitHub, not from the deployed website.
  An open PR is never marked published because a different main build is live.
  Publication verifies exact commit matches; inclusion in a newer descendant
  release is not inferred.
- Only a reported in-progress provider check animates. Queued, stale and
  blocked states do not pretend to be running. Reduced-motion settings disable
  those animations.
- Uncommitted work and local test execution are not observed. Compatibility is
  verified only when the publisher recorded its successful gate method, exact
  frontend and running backend commits, timestamp and publisher source hash,
  and the local address serves that frontend. Legacy releases without that
  record remain unknown. A first release without a prior compatibility check
  is never marked verified. This adds evidence without relaxing the gate.
  Staged build metadata is not proof of passing tests or permission to deploy.
- Branch-protection requirements are optional evidence. Missing Administration
  permission means unknown, not no requirements; additional rulesets may apply.
  Skipped checks and failed-to-start runners are not reported as test passes.

## One-time GitHub App setup

An operator registers one GitHub App at https://github.com/settings/apps/new:

1. Choose a unique name such as Sterling Delivery View. Set Homepage URL to
   `https://github.com/nageshmadaram`, the stable account profile; a dedicated
   website is not required. Leave Callback URL and Setup URL empty.
   The homepage is descriptive and never routes the device sign-in.
2. Disable webhooks and "Request user authorization during installation".
   Enable **Device Flow**. This connection does not use an OAuth callback URL,
   so a changing Cloudflare hostname does not require re-registration.
3. Set **Contents**, **Pull requests**, **Actions**, **Checks**, and **Commit statuses** repository
   permissions to **Read-only**. Keep Metadata access. Administration Read-only
   is optional, solely for displaying branch-protection requirements.
4. Restrict installation to the owner account, then install for only
   `nageshmadaram/sterling`. Do not grant write permissions for this view.
5. The designated administrator uses Administration > Users > Access >
   Integration settings. Enable Visible to permit GitHub connection use, and
   Add/Edit connections if that person may save their own public Client ID.
   These are the same durable, revocable configuration permissions used for
   broker/integration settings. No automatic grants are created by deployment.
   Administration > GitHub assigns a public Client ID to a selected active user;
   it never authorizes GitHub on the user's behalf. Permitted users can save
   their own ID in Settings > GitHub or Pull Requests > First-time setup.
   Use the public Client ID (starts `Iv1.` or `Iv23`), not a numeric App ID,
   client secret, private key or personal token. Each user's override belongs
   only to that account. Existing server/shared IDs remain fallback defaults;
   a user's override never changes another user's connection. Changing the ID
   clears that user's pending sign-in and authorization, requiring approval again.
6. The backend must have its existing strong `STERLING_SECRET_KEY` and working
   Fernet encryption. No development-key or base64 fallback is accepted for
   storing GitHub authorization. Do not change a live host's encryption key
   casually: other saved credentials may use that key.

Each Sterling user then clicks **Connect GitHub**, confirms the short code on
GitHub's approval page, and approves access. Sterling polls at GitHub's minimum
interval, increases the interval for `slow_down`, and handles expiry/denial.
Private device codes and access tokens remain encrypted server-side under that
user's identity. Responses expose only the user-facing code and connection
state. The browser never receives an access token or stores one locally.

Disconnect erases Sterling's saved token and pending grant. Revoking access on
GitHub is separate; use the GitHub App authorization settings for that. Expired
access tokens require reconnecting. This implementation does not silently
refresh credentials or request broader repository access.

## Rollout and verification

This feature adds backend routes and a service; it is **not** a frontend-only
deployment. Use the separate backend rollout procedure and approval before
activating it on a broker-owning process. Never add these runtime files to the
test-only deployment exemptions. An older backend gets an explicit unavailable
view; no sample progress is substituted.

1. Run `backend/tests/test_github_delivery.py`, the existing report tests and
   route-auth coverage. They use synthetic authorization and mock HTTP.
2. Run the DeliveryFlowView/report/layout frontend tests, production build,
   and `playwright.delivery.config.ts`. Browser tests use explicit mock data,
   both themes, phone/desktop widths, reduced motion and accessibility checks.
3. After approved backend rollout, complete App setup and connect a real user.
   Verify private inventory, real provider checks, freshness, per-user access
   and reconnect/disconnect. Live GitHub authorization cannot be certified by
   the synthetic tests or by a connection held by a development agent.
4. Compare observed local/dev/Cloudflare SHAs to the actual main release. Verify
   queued/failing/mismatched/unreachable/stale states without enabling trading.

Deployment, process control and broker actions are not exposed. Local verification does not establish a real GitHub merge or live deployment.

## Delegated configuration and revocation

The server rechecks Integration settings visibility and scoped Add/Edit grants
on every relevant call, including device polling and private report reads.
An ordinary user cannot select another user ID. The administrator target routes
require designated-administrator authority and an active target. Simulation
views cannot read or change live GitHub configuration. Revoked access hides
GitHub data even when an old credential remains saved; own-account disconnect
remains available outside simulation for credential cleanup. Public Client IDs
are safe to display; device codes/access tokens remain encrypted and private.

## Explicit merge and manual advisory-CI continuation

Read-only viewing remains the default. To merge from Sterling, the registered
GitHub App additionally needs Contents: Read and write and Administration:
Read-only; approve updated installation permissions and reconnect. The
user must already have repository permission on GitHub. The designated Sterling
admin separately grants Integration settings > Merge GitHub PRs (own or github
scope). Add/Edit configuration alone does not authorize merging.

Select an open PR in the delivery diagram, expand Continue manually inside the
CI checks step, then Review merge readiness. The controls and recorded manual
decision live in that flow node in horizontal and vertical layouts. Sterling
fetches a fresh PR head, check runs/commit statuses, branch protection and active
branch rules. Unknown policy, drafts, conflicts, behind/blocked states, invalid
work records and unsatisfied required checks stop this flow. Rules requiring a
merge queue use GitHub's queue instead. Advisory checks that are failing, queued,
skipped or unknown require Continue without passing advisory CI, a reason and
an explicit confirmation of that exact head. CI results are never rewritten.

The only write is GitHub's normal SHA-pinned squash-merge endpoint for this
fixed repository. It never requests a bypass, changes protection or directly launches
deployment. The existing supervisor may observe the new main commit and publish
a compatible frontend automatically. Backend changes remain held for their
separate controlled rollout; merging alone is never deployment evidence. The PR's work record is validated by the same pure validator as
the CLI, including durable pending tracking fetched at the exact PR head. The
release explanation is preserved in the squash message; a manual decision and
check snapshot are appended. Requests and outcomes are recorded in the existing
auth audit store, then a fresh GitHub read verifies the merged head and merge
SHA. A transport timeout is never retried automatically or labeled successful
unless GitHub independently confirms it. Manual continuation stays visible for
the selected PR without changing the diagram's CI status.

The scoped-grant table migration copies existing grants unchanged; no user
automatically receives merge permission. Test migration and denial boundaries
before a controlled backend rollout. No real merge is performed by tests.
