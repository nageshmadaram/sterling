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
  snapshot. Disconnect/failed credential renewal never reuses a prior report.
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

## One administrator-managed GitHub App

Only the designated platform administrator configures, disconnects and merges.
Ordinary Sterling users need Integration settings > Visible and the Kite
workspace to view private PR/CI data. They do not register an App, obtain a
Client ID, sign into GitHub or receive repository write permissions. Historical
Add/Edit/Merge grants do not delegate these GitHub operations.

1. The repository owner signs into GitHub as nageshmadaram and registers or
   opens an existing App at https://github.com/settings/apps. The admin UI
   always shows registration and management links to the administrator.
2. Use `https://github.com/nageshmadaram` as Homepage URL. Leave Callback and
   Setup URLs empty, turn off webhooks and user authorization on installation.
   Device Flow is unnecessary. Changing Cloudflare URLs does not affect auth.
3. Grant repository Contents read/write; Pull requests, Actions, Checks, Commit
   statuses and Administration read-only. Install on the owner account and
   select only sterling. Approve permission updates for an existing App.
4. In App settings copy the public Client ID (Iv1. or Iv23), and generate and
   download a private-key PEM. In Sterling > Administration > GitHub, enter the
   Client ID, choose the PEM file, then Test & save shared connection. Never
   paste a private key into a chat. Files are limited to 20 KB and RSA >=2048.
5. Sterling verifies the installation and repository-scoped read permissions
   before replacing a working connection. The existing strong
   `STERLING_SECRET_KEY` and Fernet encryption are required; do not rotate the
   server encryption key casually because other saved credentials use it.
6. Grant readers Visible through Users > Access > Integration settings. The
   selected-user GitHub tab explains and links to these access controls. It
   does not accept per-user credentials. Other providers' delegation remains.

The server signs short-lived RS256 App JWTs using the Client ID issuer and
requests installation tokens for only nageshmadaram/sterling. Viewing uses a
read-only token; explicit admin merge uses a separate Contents write token.
Tokens live only in server memory and renew before expiry. Keys are encrypted
at rest. Neither private keys, App JWTs nor installation tokens enter responses
or browser storage. The file field clears after each save attempt. Failed
replacement leaves the prior working configuration intact.

GitHub attributes merges to the App; Sterling's durable audit identifies the
requesting administrator. Existing branch protections and provider identities
remain authoritative, including SHA-pinned merge and verified-result checks.
The in-flow manual continuation only handles advisory CI, never required rules.

Disconnect deletes the shared encrypted key and clears in-memory credentials
and repository caches. Uninstall the App or revoke its key on GitHub to revoke
access there too. Historical personal device credentials remain dormant;
production reads never fall back to them. Legacy device-flow and per-user
assignment routes reject writes. Nothing automatically creates user access.

## Rollout and verification

This feature adds backend routes and a service; it is **not** a frontend-only
deployment. Use the separate backend rollout procedure and approval before
activating it on a broker-owning process. Never add these runtime files to the
test-only deployment exemptions. An older backend gets an explicit unavailable
view; no sample progress is substituted.

1. Run `backend/tests/test_github_app_connection.py`, `backend/tests/test_github_delivery.py`, the existing report tests and
   route-auth coverage. They use synthetic authorization and mock HTTP.
2. Run the DeliveryFlowView/report/layout frontend tests, production build,
   and `playwright.delivery.config.ts`. Browser tests use explicit mock data,
   both themes, phone/desktop widths, reduced motion and accessibility checks.
3. After approved backend rollout, complete the shared App setup as administrator.
   Verify private inventory, real provider checks, freshness, viewer access
   and key replacement/disconnect. Live GitHub authorization cannot be certified by
   the synthetic tests or by a connection held by a development agent.
4. Compare observed local/dev/Cloudflare SHAs to the actual main release. Verify
   queued/failing/mismatched/unreachable/stale states without enabling trading.

Deployment, process control and broker actions are not exposed. Local verification does not establish a real GitHub merge or live deployment.

## Temporary billing exception for GitHub-hosted CI/CD (22 Nov 2026)

The owner has temporarily suspended reliance on GitHub-hosted CI/CD until
the GitHub Actions billing issue is verified resolved. This is **not** a
claim that failing, unstarted or skipped checks passed; existing CI result
labels and underlying source snapshots must remain unchanged. When GitHub
billing blocks runner execution, do not repeatedly rerun Actions or treat
its absence as a technical-regression verdict. Preserve locally generated
test/typecheck/build evidence, and explicitly label any missing verification.

The independent-review waiver in `CONTRIBUTING.md` remains active
separately. Neither waiver changes GitHub branch protection, required
approvals/checks, merge-queue rules, live-trading permissions or release
safety checks. Where GitHub enforces a check, leave the PR blocked rather
than bypassing protection. The temporary exception does not itself
disable workflow triggers.

For a frontend-only release, an allowed merge may be followed by the
existing immutable, backend-compatible **manual publisher**, with verified
build/runtime/public-SHA evidence and without restarting the trading
backend. GitHub Actions CD is skipped during the incident; no production
deployment may be inferred from a merge. Restore the normal CI/CD process
and remove this exception after independently confirming both billing
restoration and successful Actions runner execution.

## Access and revocation

Every private read rechecks Integration visibility. Every configuration,
disconnect and merge call requires designated-administrator authority from the
server policy, including service-level checks immediately before merging.
Role labels and historical delegated grants do not confer administrator access.
Simulation views cannot read or change live GitHub configuration. Revoking
Visible hides private GitHub data even while the shared connection remains.
Existing encrypted personal credentials are neither used nor deleted by rollout.

## Explicit merge and manual advisory-CI continuation

Only the designated Sterling admin can merge from Sterling. Repository read
access is shared with permitted viewers; no personal GitHub login is required.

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

No database migration or automatic user grants are needed for this revision.
Historical grant rows remain intact but do not authorize GitHub configuration
or merge. No real merge is performed by tests.
