# Sterling Web Interface Guidelines: app-wide integration register

Date: 2026-11-02
Base: `nageshmadaram/sterling` main at `d9b35ba758494bf8fc773582a8056988fc2a7a37`
Branch: `feat/web-interface-guidelines-20261102`
Source: https://github.com/vercel-labs/web-interface-guidelines
Scope: authenticated Sterling web app (KITE, Administration, Space TV, Echo Radio, login); desktop and mobile web.
**This is a review branch, not a deployment or trading go-live authorization.**

## Architecture

The guidelines describe behaviors and accessibility requirements, **not a theme**.
Implement shared cross-workspace invariants without changing Light/Dark/Europe
tokens, Kite's native trade colours, media gesture semantics, or broker flows.

- `SkipToContent` offers a keyboard bypass. Its target is resolved at activation
  so lazy workspaces and guarded routes are supported.
- `webInterfaceGuidelines.css` supplies cross-workspace focus-visible,
  browser zoom preservation, touch targets for outer controls, mobile input
  sizing, native select legibility, headings, tabular comparisons, dialog
  overscroll, and notched-display placement.
- `browserChrome.ts` reads the active CSS token to keep the browser theme
  colour synchronized. `WorkspaceRouter` updates the document title per
  top-level route. The existing appearance store continues owning theme state.
- Login form names and autocomplete are explicit; native validation is allowed
  before submission, with disabling only once a request is in flight.
- Existing `useModalLayer`, `performanceOverrides.css`, notifications,
  and confirmation components retain ownership of focus trapping, reduced
  motion, live regions, and destructive-action confirmation.

## Verification matrix

| Area | Implemented in this branch | Requires execution evidence / remaining work |
| --- | --- | --- |
| All workspaces | Skip link, shared focus ring, theme-aware browser chrome, route title | Physical keyboard traversal; zoom at 200/400%; sticky header obscuration |
| Login | Autofill names, normal browser validation, no surprise mobile autofocus | Safari/iOS password manager, OTP and login error handling |
| KITE | Shared controls, reduced motion preserved, number formatting support | Every trading table/modal; aria labels; full keyboard action parity |
| TV / Radio | Shared outer controls, input sizing, focus treatment | Caption/transcript availability, player focus, device gesture alternatives |
| Administration | Shared form and focus surface | Full form-by-form label and error association review |
| CI | Source inventory + focused tests + frontend build workflow | GitHub Actions actually running, screenshots and device verification |

### Commands

From `frontend/`:

```sh
npm ci
npm run ui:guidelines
npx vitest run src/components/__tests__/WebGuidelinesApp.test.tsx
npm run build
```

The source inventory writes `guidelines-audit-output/web-interface-guidelines.json`.
Its result is **incremental pass/fail**, not a declaration of perfect compliance.
Legacy `transition: all`, removed outlines and similar findings are recorded
for subsequent component-level remediation. The scanner cannot prove visual
contrast, focus management correctness, media accessibility, or performance
budgets; those require browser/device measurement.

## Gate to merge and publish

1. CI must actually start and finish on this branch's **exact** head SHA.
2. Review the inventory findings and fix or explicitly document regressions.
3. Run Chromium and Safari keyboard/touch checks at 320, 393, 768, 1440 px,
   zoom 200%, light/dark/Europe, native selects, modal focus and media playback.
4. Verify login + session restore, KITE navigation and order-modals without
   changing any broker safety or execution mode.
5. Merge only after evidence. `origin/main` publication is governed by the
   existing Sterling release manager; no direct production mutation here.

**Unknown**: whether GitHub Actions billing is restored, whether local
`~/Sterling` has capacity to build, and whether browser/physical-device
acceptance passes at this commit.
