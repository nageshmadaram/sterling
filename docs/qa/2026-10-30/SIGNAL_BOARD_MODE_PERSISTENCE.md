# Signal-board modes and user display preferences — 2026-10-30

## Root cause

`useSavedSelection` intentionally restored only `workspace.*` page-navigation keys from `sessionStorage`. Signal-board callers relied on that hook for `supertrend.board.modes`, `snapback.modes` and filter toggles, but all non-navigation values were React-only. Thus a page reload reset the displayed mode checkboxes to **all modes** (`[]`), regardless of what a user had selected.

## Narrow remediation

- Explicit `persist:'local'` opt-in on `useSavedSelection`; other consumers retain their original ephemeral behavior and `workspace.*` continues using session-scoped navigation.
- Signal-table preferences use dedicated `sterling.board.filters.v1.` keys. SuperTrend and Snapback mode filters, Snapback scan-mode choices, and shared per-strategy Today/Closed/Best display toggles restore from localStorage immediately.
- Added the exact namespace to the authenticated preference-sync allowlist, enabling user-account restore and cross-device syncing after the server acknowledges writes.
- Search text remains intentionally temporary; hiding columns continues using its existing `sterling.board.hidden.v2.*` persistence. Reset/show-all operations update stored state through the same setters.
- No changes to signal generation, broker calls, execution authority, strategy scan behavior, or Zerodha colors.

## Review checks

Added unit tests for restoring SuperTrend modes and Snapback scan choices, display toggles, per-board isolation, malformed storage fallback, and the direct `useBoardView` re-mount scenario. CI/build and real-device refresh tests are not claimed passed until executed. Verify the published `/__sterling_web_health.release_commit` includes this fix before testing on localhost 5180 / Cloudflare.

## Expected UX

KITE > Signals > [SuperTrend / Snapback] > Modes. Uncheck modes, navigate away or refresh; reopen the same Modes menu, and the checked subset is unchanged. Changes are display preferences only (except the separate, explicitly labelled Snapback scan-mode controls).
