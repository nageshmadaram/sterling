# SterlingHQ PR #752 — navigation and mobile-sheet acceptance register

Status: source implementation in draft only; not build-verified, merged or deployed.

Base PR: #751 (clickable breadcrumbs explicitly retained by the user's later instruction).
Source branch: `feature/navigation-visibility-discovery-20261121`.

## Scope implemented in source

| Area | Existing owner / new component | Intended change |
| --- | --- | --- |
| Desktop bookmarks | `SimpleTerminal.tsx`, `navigationDensity.ts`, `DesktopBookmarksSettings.tsx` | Preserve button/icon styling; configurable ordered row, default Positions / Dashboard / PCR / Orders / Holdings |
| Drawer pinned | `StellarAppShell.tsx`, `PinnedNavigationSettings.tsx` | Independent persistent pins; Pinned expanded, other groups initially collapsed |
| Hidden shortcuts | `useExperienceOptions.ts` | `navHidden` filters shortcut surfaces, not feature eligibility; session grants still apply |
| Mobile drawer | `useNavigationSwipe.ts`, `StellarAppShell.tsx` | Passive guarded swipe open/close and hierarchy trigger |
| Account menu | `AccountMenu.tsx` | Existing native dialog keeps focus ownership; mobile content uses shared sheet sizing |
| Profile / Security / Sessions | `ProfileMenu.tsx` | Same protected API actions/forms inside the shared mobile sheet; unsaved draft guards retained |
| Appearance Studio | `ProfileMenu.tsx` | Reuse existing appearance/icon settings and navigation/mobile-footer editors; no new preference store |
| Bottom sheet | `MobileSheetPanel.tsx`, `mobileSurfaceFixes.css` | Peek/medium/expanded snaps, dedicated drag handle, viewport resize, safe areas and keyboard control |
| Mobile brand | `StellarAppShell.tsx`, `nav.json` | Hierarchy icon; SterlingHQ wordmark opens the existing Choose Workspace handler |

## Preservation constraints

No patch to `KiteLayout.tsx`, `StellarKiteLayout.tsx`, desktop Main Dock, Signals Dock, execution logic, broker APIs or runtime safeguards. Desktop dialogs remain on their original non-sheet presentation path. Account/appearance changes reuse their existing persistence owners and auth actions. No changes to backend code or deploy scripts in PR #752.

## Required acceptance commands — NOT YET EXECUTED

```bash
cd frontend
npm ci
npm run build
npx --no-install vitest run \
 src/components/navigation/MobileSheetPanel.test.tsx \
 src/components/stellar/__tests__/StellarAppShell.test.tsx \
 src/components/kite/__tests__/DesktopBookmarksSettings.test.tsx \
 src/components/kite/__tests__/PinnedNavigationSettings.test.tsx \
 src/components/kite/__tests__/navigationDensity.test.ts \
 src/components/kite/__tests__/KiteSidebarNavigation.test.tsx \
 src/components/kite/__tests__/NavigationSettings.design.test.tsx \
 src/hooks/useNavigationSwipe.test.tsx \
 src/store/navigationVisibility.test.ts \
 src/control/__tests__/control.test.tsx
```

Also run Playwright at phone/tablet/desktop widths and an actual Android browser/PWA test before publication.

## Continuation — account return, workspace chooser, short-viewports

Source-only follow-ups:
- Mobile account submenu now reopens its originating account overview after a guarded profile-detail close. A Home event cancels this return; native account dialog focus/permissions are otherwise unchanged.
- Existing permission-filtered Choose Workspace component receives the shared resizable sheet only at mobile widths. Desktop dialog children remain direct and unchanged.
- Bottom keyboard occlusion is calculated from visual viewport dimensions rather than input focus; parent sheet position adjusts to the visible region.
- A deliberate second downward gesture from Peek dismisses even when a short viewport's Peek height equals the minimum clamp.
- Existing standalone KITE left sidebar now has its own expanded Pinned group; other groups start collapsed.
- Control singleton and Home groups now default collapsed.

Additional source tests (NOT EXECUTED):
```bash
cd frontend
npx --no-install vitest run \
  src/components/__tests__/AccountMenu.magic.test.tsx \
  src/components/__tests__/WorkspaceDialog.sheet.test.tsx \
  src/components/navigation/MobileSheetPanel.test.tsx \
  src/components/kite/__tests__/KiteSidebarNavigation.test.tsx
```
These tests cannot substitute for Android visual viewport, Back, permission and focus acceptance.

## Manual regression checklist — all PENDING

- [ ] Profile sheet opens from mobile profile picture; account menu is independently resizable
- [ ] Peek/Medium/Expanded sizing and continuous drag survive viewport/keyboard resizing
- [ ] Scrolling Appearance / long forms does not resize or dismiss sheet
- [ ] Profile -> Security -> Back -> Profile works without sign-out or losing edits
- [ ] Dirty profile/security data prompts before dismissing
- [ ] Theme and navigation preference changes persist after account reload
- [ ] Mobile footer present on normal and utility pages
- [ ] Drawer swipe avoids charts, horizontal tables, system Back edge
- [ ] Mobile wordmark invokes authorized workspace chooser
- [ ] Desktop horizontal row retains icon-label presentation, dock geometry, resizers, footer
- [ ] Role-denied and hidden workspace routes stay denied
- [ ] Keyboard focus, escape and reduced-motion behavior pass
- [ ] Exact frontend/backend source, staged build and public Cloudflare SHAs verified
- [ ] Rollback tested and approved

No production release may be inferred from a GitHub branch or a draft PR.
