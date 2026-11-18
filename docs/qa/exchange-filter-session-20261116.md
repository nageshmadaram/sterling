# Exchange filters when browser saving is unavailable

Candidate branch: `fix/exchange-filter-session-20261116`, based on main
`662578636834ce2ce58365b73d845edf9e5fe18c`. Live To-do: `07ab0abcab85`.
This record describes a proposed fix, not a deployed feature.

## Reproduced defects

On the original sources, a rejected preference write emitted a notification but
subscribers read the previous stored selection: disabling BFO left cached BFO
research eligible. Accessing a blocked `window.localStorage` getter also threw
before the existing exception handler. The retained negative control has two
failures and two passes. Settings Card and Display settings also maintained
separate local selections instead of observing the shared preference.

## Contract

The explicit selection applies immediately throughout the current page even
when storage throws, silently discards writes, or cannot be read. Saving is
confirmed by read-back. Unconfirmed choices are held in page memory, accompanied
by a clear warning and retry action in both settings surfaces. Reopening can
restore the previous stored choice until saving is confirmed. No background
persistence retry or fallback venue is introduced.

Readers and React subscribers use the same selection. Cross-tab persisted
changes replace it; unrelated/session-storage/no-op synthetic notifications
cannot discard an explicit override. An initially unreadable baseline requires
an actual native external event or successful read-back of the chosen value.
Injected storage and SSR stay isolated from browser session state. Returned
arrays are detached. Existing normalization, defaults, storage key, utility
return shapes and `useKiteExchanges()` array interface are preserved.

Both settings surfaces observe updates immediately and read the latest choice
for rapid toggles. A known pin-store quota/security persistence failure cannot
crash the Popover after its in-memory presentation update. Unexpected pin-store
errors still propagate. The preset description now accurately names the
existing NSE/NFO/BSE/BFO defaults; currencies and MCX remain opt-in.

No API transport, backend, broker execution, authentication, credential,
trading history, live-entry or SHADOW gate is changed. Exchange filtering remains
a presentation/research selection and does not change account identities or
canonical order execution.

## Verification

1. In a candidate build open KITE Settings and Display settings. Toggle BFO in
   either surface; both controls must agree, including rapid consecutive changes.
2. Using the local research test fixture, load both NFO/BFO, block saving, and
   disable BFO. Its cached rows must disappear; manual refresh must request NFO
   only. The saving warning must appear without a page error.
3. Restore saving and retry. The warning must clear even though the selected
   venues do not change; reload must retain the selection.
4. Check another tab's real storage change, denied browser access, silent
   discarded writes, late cache results and account changes. No disabled or
   different-account cached observations may reappear.
5. Review the 320/375/768/960/1440 light/dark browser screenshots for containment
   and readable warning/retry controls. Synthetic browser tests do not establish
   authenticated provider acceptance or physical-device acceptance.

Reproduction from `frontend/`: `npm run build`; `npx vitest run --maxWorkers=2`;
`npx playwright test --config=playwright.research.config.ts --workers=1` with
installed Playwright browsers. Saving-fault buttons exist only in the e2e mount.

Initial validation: focused 3 files / 19 tests passed; TypeScript and production
build passed. Full frontend and integrated browser results are recorded in the
PR and live To-do after completion. Independent review and release acceptance
remain required before merge/deployment.
