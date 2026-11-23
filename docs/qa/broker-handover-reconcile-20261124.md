# Broker handover reconciliation 24 November 2026

Todo ID: 2d381f8d0a90

Delivery status: Implemented in an isolated release candidate; not merged or deployed. Deployment is blocked. No production source checkout, publisher ref, service, credential, grant, order or trading setting was changed.

User summary: Reconcile the broker callback and sign-in fixes with the currently published website.
User detail: Prefer the explicit broker public origin, then the configured Sterling hostname, with existing HTTPS and origin validation.
User detail: Keep only bounded, revision-matched pending sign-in links; hide invalidated or expired attempts.
User detail: Clear unsaved account and token secrets across account session, revision and permission changes, including the new-account form.
Why it matters: OAuth can return to Sterling and sensitive drafts or invalid sign-in continuations cannot survive refreshed access changes.

## Source reconciliation

The candidate starts at the actual published website commit `c8c30e39cdf85073c0dc7a14f2ff610e9bec1111`, preserving every committed website change in that release. Four source/test files from PR #737 merge `669e18a863bda8a8db069084eb5da2fbad767143` (tested feature `0ed4d1b3de55f3100cb1d0fcd9d713ef3572a33f`) were applied. The new-account form additionally drops unsaved secrets when refreshed account sessions change; permission revision changes remount its owner-scoped manager, clearing all drafts and asynchronous component state.

Remote main was `b535eca9bbcfc840f6f421404b0b447d9b925552`. It contains #737 but is not a descendant of the published website. Replacing the website with main would change many unrelated presentation files. This candidate instead targets the enrolled release branch `release/pr764-live-reconciled-validation-20261123` in a draft PR. It is not an instruction to advance that branch or to publish from the draft.

Production checkout remains `/home/nageshmadaram/Sterling` at `da35478086d324173b2033c01e79681c234f8845`. Both local edits were preserved before implementation, copied into the continuation's private `work/preserved` directory, and checked again:

- `backend/app/media_templates/tv.html`: SHA256 `eda70599166f63c11c989f2617239e8377eabdd5de1ddc76fc12cb8ef212d5ea`; 145 additions and 22 deletions. It concerns the ongoing private TV playback work; ownership remains with the existing task, and this candidate does not apply or overwrite it.
- `scripts/.sterling-web-5cce9efbcd1442619f8ff34e3aff6e2b746bf428.py`: SHA256 `c51027fe98940f42ac3f3e92f83ec71945ca7f354f813950ad6adcd2d696995a`; generated untracked manager, preserved without execution or edits.

The required code graph tools were unavailable; direct inspection was used. The hook installer refused because the clone already configures `core.hooksPath=/dev/null`; that shared configuration was preserved. The work-record checker is run explicitly for this candidate.

## Fresh validation

Validation: 70 native broker API/security/research/Upstox-Dhan history tests passed. 31 broker UI tests passed, including invalid lifetimes, revision and permission invalidation, secret clearing and timer expiry without refresh. TypeScript and a local production build passed. Dependency package-lock SHA256 matches the retained isolated dependency tree: `213a275b5dafe5c883fa2b96c8ed0e20bb2c3059aaba13965319cf2249dee7f1`.

Four realistic browser journeys passed together in 27.1 seconds: Upstox phone OAuth and research, Dhan phone historical contract research, FYERS OAuth, and administrator grant revoke/restore. They use an isolated synthetic backend; they do not modify live grants or credentials, and do not certify real-provider consent or entitlements. Earlier partial runs and one incorrectly anchored selector yielding no tests are retained separately. No full-suite pass is claimed.

The design foundations test has 2 passes and 1 failure: published-baseline hex colours are 1512 against budget 1422. All five literal categories have zero delta from the published source; the baseline also exceeds its other stored budgets. The budget was not raised and unrelated website styles were not changed. This remains an unresolved release gate.

Using the configured runtime environment with the candidate provider code produces `https://www.sterlinghq.me/api/v1/brokers/oauth/upstox/callback` and the equivalent FYERS callback. This proves candidate configuration selection, not deployment of the new provider code.

## Current operational evidence

At approximately 02:50 IST on 24 November, fresh broker inventory showed 0 managed positions, 0 unresolved intents, 0 external broker positions, 1 readable account, and 0 external/owned automation. SAFE_MODE remained active and durable operator state remained HALTED. This inventory read is not restart approval.

The normal immutable stager's space preflight returned `BLOCKED: isolated frontend staging: less than 2 GiB free; existing UI and backend unchanged`. Available space was approximately 0.84–0.91 GiB. The retained rollback database snapshot alone is about 1.2 GiB. A fresh full backup and isolated restore were therefore not attempted, and no fresh normal maintenance gate pass exists. The old 18 November proof was not reused as current authorization. No disk cleanup or deletion of evidence was performed.

The candidate changes backend Python source, so a frontend-only release against running backend `da3547808` must fail the immutable compatibility gate. A coordinated backend release requires a current backup/restore, maintenance approval, exact target runtime identity and normal release validation; neither frozen manifests nor old trading acceptance may be reused for the new code.

Signed identity readback using the existing release-probe mechanism returned HTTP 200 for backend health and both local/public build metadata at approximately 02:51 IST:

- Backend startup SHA: `da35478086d324173b2033c01e79681c234f8845`.
- Local/public website SHA: `c8c30e39cdf85073c0dc7a14f2ff610e9bec1111`.
- Website backend fingerprint: `a486842142def3d6cbd389e4b5acf2414f999d9b37623df5bd99598242030e56`.

Unsigned metadata requests were refused (404/403); those are not build failures. The existing signed probe supplies the intended proof without exposing its authentication material. Supervisor PID 2803 remained active. Pinned publisher status identified manager source `c00027baa19929de94d850ec425a580235986c94` and public readiness true.

PR #737 hosted checks were re-read: GitHub failures/skips and Travis `action_required`/errored preflight with canceled downstream jobs; no hosted passing result. Main protection still enforces administrators, strict status policy with no named required contexts, and forbids force pushes/deletion. No protection was changed. Fresh draft checks must be read separately after publication.

## Release blockers and continuation

1. Provide sufficient disk capacity for the normal full backup, isolated restore and immutable staging; do not delete retained evidence or user work blindly.
2. Obtain a fresh full backup of the actual running backend and prove its restore in a new isolated directory. Repeat the normal maintenance check and inventory immediately before restart while preserving SAFE_MODE/HALTED.
3. Resolve the pre-existing design-budget failure through the normal review process. A zero-delta broker patch does not turn that test into a pass.
4. Run normal hosted/release checks on the exact candidate and complete a coordinated backend release. The current backend cannot serve as compatibility proof for changed provider Python.
5. Stage and verify the exact committed immutable build and API fingerprint; then use the normal controlled publisher. Retain rollback identities and do not silently replace frozen manifests or trading acceptance.
6. Re-read backend/local/public identities, callback behavior and release-history explanation after a successful deployment. Real Upstox/Dhan consent and device/entitlement acceptance remain separate user checks. Dhan live OI lacks a qualifying observation clock; FYERS research remains deferred.

Verification: 1. In the isolated broker connection center, prepare Upstox/FYERS login using the configured hostname. The registered callback must use the public HTTPS Sterling origin; explicit native origin takes precedence and malformed origins fail closed.
2. Prepare login, then refresh after disconnect, credential revision, newer login or permission change; the old continuation disappears. A short fixture lifetime expires without a refresh. Unowned inventory never opens another account.
3. Edit app credentials or a Dhan token, or fill a new-account form. Refresh after account revision/session or permission changes; secrets must clear. Repeat only against isolated fixtures unless a user explicitly authorizes a live account change.
4. Use Dhan owned historical contract research and confirm live OI capture remains disabled without source-clock evidence. After eventual release, verify build metadata and release history against the final commit.

Evidence logs and structured readbacks are retained in the continuation workspace under `work/evidence`; the final user-facing evidence bundle records the commit and draft PR. The live To-do remains in progress because deployment and release gates are incomplete.
