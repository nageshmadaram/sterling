# Sterling — One Releases workspace (20 November 2026)

## The change

The previous UI had separate Pull Requests, Release Tracker, Release Control and an unrelated release-control section embedded in Release Notes. Users of a private GitHub repository also saw a `main`-only PR selector before the GitHub App was configured.

The new destination is `/github`, labeled **Releases** across supported menus. Its tabs are:
- **Pull requests**: select a PR, see its read-only status; expand detailed CI/merge/compatibility evidence or the deployment-command planner only when needed
- **Tracker**: existing Sterling and Sterling V2 exact-head, CI and blocker evidence
- **Release control**: running/fetched/public SHA comparison and the existing permission-gated safe-fetch request
- **Connection**: single administrator-managed GitHub App setup; reader sees a clear administrator dependency when disconnected

**Release Notes remains separate**, at `/kite?page=changelog`; it displays the installed changelog only, not live release controls. Administrators manage user permissions as before, but do not configure a duplicate GitHub App under Administration.

Older KITE links `/kite?page=pr-report` and `/kite?page=release-tracker` redirect to `/github` or `/github?view=tracker`; a PR-number query is preserved when well-formed. Only the new Releases destination is advertised in navigation. `/github?view=control` retains separately granted Release Control visibility, even without GitHub integration viewing.

## Authorization and safety

- The browser does **not** execute deployment or merge PRs automatically.
- GitHub App creation/configuration continues to require the actual designated administrator. An enabled **Allow GitHub viewing** checkbox does not grant setup authority. Private keys are never put into URLs or browser storage.
- A private repository's inventory remains unknown until the admin-managed App is connected; no empty or public fallback is represented as verified.
- Release-control viewing is independent of GitHub repository viewing; server authorization governs both.
- Broker backend, sessions, positions, orders, SAFE_MODE, kill switch, rollback and CI/branch-protection rules are unchanged.
- Tabs control presentation, not permissions or approval.

## Validation requested on the exact branch head

1. In a throwaway worktree, run `cd frontend && npm ci --no-audit --no-fund && npm run build`.
2. Run `npx vitest run src/components/kite/__tests__/ReleasesWorkspace.test.tsx src/components/kite/__tests__/PullRequestReportPane.test.tsx src/components/kite/__tests__/DeliveryFlowView.test.tsx src/components/kite/ReleaseTrackerPane.test.tsx src/components/kite/__tests__/ReleaseControlPanel.test.tsx src/components/kite/__tests__/NavigationSettings.design.test.tsx src/components/admin/__tests__/Administration.test.tsx src/components/kite/__tests__/ChangelogPane.test.tsx`.
3. Run mobile Playwright `npx playwright test e2e/mobile-overlays-pr-report.spec.ts` after the standard test-server fixture is configured, for 390px widths and scroll ownership.
4. As designated administrator, open **Releases**. With no GitHub App, verify **Connect GitHub once**, the public registration links, the Client ID/PEM form and Test & Save. Verify a viewer sees only the administrator dependency.
5. With the connection active, select a known PR and check **Pull requests**, **Tracker**, **Release control**, the expandable evidence and operator-command planner. Check that Release Notes contains no Release Control.
6. Verify old links redirect, and a release-control-only user can open `/github?view=control` without obtaining GitHub PR data. Confirm the backend and public release identities are untouched.

## Delivery state

Source implementation exists on `feat/simple-github-releases-flow-20261120`. This is **not** a merged or published release, and no live-browser acceptance or production build result has been reported yet. Pending tracker ID: `pending:unified-releases-workspace-20261120`.
