# Extended research cache admission — 16 November 2026

Branch `fix/research-master-admission-20261116`, based on main
`1e180f872b7521d4939e246512326b19d0892c08`. Live To-do `5a6aa5658b62`.
Candidate source only; no release or authenticated provider acceptance certified.

Original-source negative control: three failures / eight passes. A cached master
under account A's query key displayed account B's payload; a rejected master
refresh retained old instruments and full enumeration coverage; a cached chain
carrying account B's identity still displayed its PCR under account A.

Query keys are isolation boundaries but do not attest payload identity. Both
network reads and cache admission now validate the existing dedicated Extended
master envelope: requested account and venue, authenticated broker-master source,
untruncated returned-master scope, array/count agreement, safe positive total
master rows at least as large as returned futures. Individual records retain
existing contract/expiry/segment validation; malformed records and empty active
universes cannot establish complete coverage. No independent exchange-wide
membership claim is introduced. Backend response shapes are unchanged.

Rejected refetches cannot admit retained cache. Other independently verified
venues remain visible; coverage drops until a confirmed retry succeeds. Loading,
errors and fetched-time presentation concern enabled exchanges only. Explicitly
disabled venues are labelled separately from missing sources. Breadth/Flow
identity includes admission state so rejection invalidates pending captures,
observations and temporary pins. Persistent user pins and broker positions are
untouched. Chain cache admission also validates the active account alongside
existing adapter, venue and broker timestamp guards.

Classic hooks/API transport, authentication, credentials/history, canonical
execution, live-entry and SHADOW gates remain unchanged. This branch does not
incorporate unfinished drafts #682/#683/#686; reconcile accepted sources and
rerun integrated checks before release.

## Candidate verification

1. Normal authorized login > Extended Options Intelligence > All F&O. Load
   confirmed NFO/BFO masters; payload identity must match the active account.
2. In the isolated fixture reject NFO's next refresh: cached NIFTY disappears,
   valid BFO remains, and full enumeration is no longer claimed.
3. Open Futures Flow: scope is incomplete. A pending capture from a rejected
   scope cannot establish its replacement's baseline. Retry a confirmed master
   in All F&O; coverage and NIFTY may return.
4. Inject a different identity into synthetic master/chain caches: instruments
   and PCR disappear without new requests. Switch accounts during a pending
   response: prior account observations must remain isolated.
5. Check 320/375/768/960/1440 light/dark for readable messages and containment.
   Synthetic browser passes do not replace authenticated provider, physical-
   device or independent financial/security acceptance.

From frontend: `npm run build`; `npx vitest run --maxWorkers=2`;
`npx playwright test --config=playwright.research.config.ts` with installed
browsers. Fault-injection controls exist only in the e2e mount.
Initial focused validation: 60 tests PASS before the final disabled-venue note
case. Final immutable-head results are recorded in the PR and live To-do after
execution. Keep draft until independent review and release acceptance.


Warning readability: the existing trading/chart-red alert foreground failed the
browser colour-contrast audit on the light research surface. Research alerts use
the established danger-text ink with the SDL status-danger fallback. Dedicated
browser audits check the actual rendered alert contrast in both themes; this
changes warning text only, preserving chart/trade colours. The separate Settings
Card dark preset issue remains in draft #686 and is not duplicated here.


Integrated upstream fixture correction: the first complete candidate frontend
run reported 3,668 passes and one failure in an unchanged Administration test.
Its source matches current main exactly. The test still expected the old
Telegram Control title and bot setup as the initial section, despite the
approved Telegram workspace/review-first UI. The fixture now verifies that
review opens first, then explicitly opens Bot connections; administrator-only
system-bot assertions remain, with no configuration writes. This test-only
repair changes no production authentication, bot permissions or Telegram sends.
The original failure and final rerun results are retained separately.
