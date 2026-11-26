# Sterling — mobile menu, utility-page, Back and footer navigation audit

Date: 20 November 2026. Status: **source changes in a draft PR, NOT deployed; exact-head build/browser acceptance pending**.

## Scope and architecture
This change is stacked on `feat/github-user-oauth-20261120` because that branch already defines the permission-aware /github route. It changes **frontend navigation and one isolated frontend validation script only**. No broker execution, database, permissions model, GitHub token handling, public publishing, Cloudflare, or backend services are changed.

## Confirmed source-level root causes

| User journey | Source finding | Correction |
|---|---|---|
| Help / Release notes / To-do / Settings from KITE menu | KITE's Stellar workbench used independent view segmentation, not the configured classic mobile bottom bar | Mount one persistent account-granted shared footer in Stellar KITE; classic/LightV2 KITE retains its own existing mobile pane dock |
| Releases on mobile | Standalone /github had a different fixed Home/Echo/Space/Releases bar without KITE's Home/Signals/Watchlist/Terminal destinations | Reuse the account's configured KITE mobile bar items when KITE is allowed; preserve media and Releases shortcuts; render nothing on denied Releases |
| Back from Releases | `backFromReleases` called `window.history.back()` when entry state was tagged, otherwise went to hub, which can present the chooser | Bounded authenticated `navigate('kite')` when KITE is allowed; honor the saved authorized KITE section; media-only accounts return to an allowed workspace or hub |
| Legacy KITE Releases menu link | `LegacyReleaseRedirect` used `window.location.replace`, causing a full reload and discarding in-app return context | Route through `sterling-navigate` and verify KITE authorization at the owner router; sanitize tracker/PR deep links; no full-page redirect |
| Menu pages without close | Utility pages changed the KITE `nav` selection without an explicit exit control; non-Control mobile history could leave the workspace | Consistent visible Back to Home button, mobile nested Back boundary; KITE Home remains reachable |
| Android/mobile hardware Back | Authenticated root workspaces lacked their own bounded Back layer; a Back event could traverse out of the app | Add root Back boundaries for KITE, Releases, Administration, and authenticated information, beneath nested detail/utility layers |
| Account-menu Help/About | Account menu used `href="/help"` and `href="/about"`, whose public pages included "Return to sign in". A user could perceive this as logout despite a still-valid session | Use `/hub?info=help|about` inside authenticated WorkspaceRouter, with explicit return to the preceding authorized workspace and shared footer; public URLs remain for signed-out users |
| Administration | No consistent close/return action | Explicit Back to workspaces button, plus mobile footer |
| Releases → Release notes | Direct link `/kite?page=changelog` could reload and did not enforce KITE visibility at the UI control | Only show link for an authorized, visible KITE workspace; in-app transition to saved Changelog section |
| Footer scrolling / touch | Many configured items cannot fit into five equally compressed slots | Horizontal scrollable touch targets with safe-area insets; status and scroll host remain accessible |

## Navigation contract

- **KITE Classic/LightV2**: one native configured mobile dock, no duplicate universal footer. Menu pages retain the dock and expose Back to Home.
- **KITE Stellar/Control**: one universal configured footer across all menu pages; overview, Home, Signals, Watchlist, Terminal, optional Replay and other configured items remain usable. Tapping one changes the view or authorized KITE page, without a full reload.
- **Releases**: same configured KITE shortcuts where KITE is granted; otherwise media-only shortcuts. A fixed, accessible Releases current-page button, and a Back action that does not traverse unbounded browser history.
- **Administration**: single close action to workspace overview plus shared mobile footer.
- **Authenticated Help/About**: remain in the app shell, retain workspace footer and account menu, with visible Back. Public /help and /about continue to serve unauthenticated visitors.
- **Hidden or disabled KITE/Releases**: never receive their footer routes or cross-links. The backend retains authoritative enforcement.
- **Unsaved drafts**: route transition still asks for confirmation through the router before leaving; canceling should leave current page intact.

## Remaining verification — no success claims

The updated `frontend/e2e/mobile-overlays-pr-report.spec.ts` includes **16 mocked-API mobile browser tests** (previously 9) to cover Close/Back, no reload, permission-aware persistent footer, LightV2 native dock, direct Releases Back, and authenticated Help/About.

Run the source-only validator from the operator's existing Sterling checkout with the **exact PR head**, after fetching the review branch:
`git show <SHA>:scripts/verify_mobile_utility_navigation.sh | bash -s -- <SHA>`

The helper builds disposable source at the immutable SHA and runs `tsc`, production Vite build and Chromium mobile Playwright. It does **not** deploy or access the live broker. Do not mark the PR verified without the exact PASS marker.

Before deploying, also check physical Android Back, 390px and 320px viewport geometry, keyboard Escape/focus, scroll through long To-do / Release notes / PR Tracker pages, theme switching Light / LightV2 / Stellar / Control, and an ordinary user with only Releases permission. Long press/new-tab link semantics for the public Help page remain unchanged.

## Release decision

Do **not** merge/publish a stacked navigation PR independently against the old OAuth backend, or claim current UI updated while GitHub OAuth PR remains draft. Public identities, broker risk settings, SAFE_MODE, kill switch, trade state, and service PIDs must remain unchanged until a separately authorized safe release.


## Additional regression findings after source review

- The shared `sterling-home` broadcast previously closed **every** registered `useMobileBackLayer` handler. Introducing a route-level handler whose callback performs `navigate()` creates an indirect recursive navigation path (`navigate → sterling-home → route Back callback → navigate`). Fixed by adding `dismissOnHome=false` only for authenticated route boundaries, while retaining default overlay dismissal and unsaved-draft safeguards. The mocked mobile browser test now checks for recursive page errors.
- Shared-footer actions from a Help/To-do/KITE utility page originally changed the Stellar workbench pane while leaving the previous module selected underneath. Fixed by navigating back to `dashboard` first and then applying the requested view (Signals/Watchlist/Terminal/Replay); browser Back from a focused workbench view now returns to KITE Home.
- A horizontal footer containing all optional configured destinations can make the active Releases button scroll out of view. Fixed by pinning its current-page button and allowing the remaining granted destinations to scroll independently.
- Existing `ReleasesWorkspace.test.tsx` asserted an unconditional legacy `/kite?page=changelog` anchor. Updated it to require a KITE grant, verify the in-app navigation event, and reject the link for Releases-only users; included the component suite in the disposable source validator.
- Authenticated Help/About opened from an administrator landing page now remembers the actual administration context rather than a route-name alias that could return to the chooser.

**Current test inventory:** 16 mocked mobile Playwright tests + the updated targeted Releases Vitest suite + production TypeScript/Vite build, run from the same immutable SHA. These remain unverified until the operator reports the exact-head PASS marker. No backend files changed relative to the base OAuth PR.
