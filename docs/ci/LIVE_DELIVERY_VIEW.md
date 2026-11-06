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
5. An authenticated Sterling administrator opens First-time setup in Pull
   Requests and saves the App's public **Client ID** (starts `Iv1.` or `Iv23`).
   The numeric App ID, private key, client secret and personal tokens are not
   accepted. Alternatively configure `STERLING_GITHUB_CLIENT_ID` server-side;
   that environment value takes precedence over the saved public ID.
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

The view exposes no merge, deployment, process control or broker action.
Local verification does not establish merge or live deployment.
