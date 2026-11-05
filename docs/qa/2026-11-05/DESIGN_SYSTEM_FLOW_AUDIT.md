# Sterling: flow and design-system audit

5 November 2026 · follow-up to Stellar PR #535

## Product criteria

A workspace home should help people reach their work, not sell the app to them.
Account identity, presentation preferences, workspace permission, broker
connection, and trading authorization are different concepts. Each needs a
clear owner, destination, state vocabulary and recovery action.

The evaluation is against Sterling's actual flows, not an unverified competitor
screen. Reference-site source, branding and assets are not used. Original
Sterling palettes remain; the changes improve structure, truthful data,
readability and predictable interaction.

## Information architecture and responsibilities

| User intent | Destination | Information authority | Recovery / boundary |
| --- | --- | --- | --- |
| Choose work | Workspace home / rail | Current granted and visible workspaces | Request access where offered; hidden routes stay denied |
| Change identity | Account → Profile | Existing profile API acknowledgment | Preserve drafts on failure; do not claim an unconfirmed save |
| Change presentation | Account → Appearance | Existing appearance catalog and preference lifecycle | Preview, apply, return to Classic; never imply trading permission |
| Manage sign-in | Account → Security / Sessions | Existing authenticated account endpoints | Explicit credentials and session consequences; no broker-secret migration |
| Review account | Kite overview | Broker status, margins, holdings and positions | Distinguish checking, disconnected, failed, stale and confirmed-empty |
| Review movement | Portfolio gainers / losers | Comparable portfolio quotes and previous close | Exclude unknown changes; no ranking when data cannot be confirmed |
| Review events | Market calendar | IPO and corporate-action sources | Distinguish an empty response from unavailable sources; show event provenance |
| Watch / listen | Space / Echo | Existing private player and transport owners | Presentation bridge may change material only; controls and playback stay owned by player |
| Publish UI | Immutable frontend publisher | Git source identity and runtime backend proof | Preserve prior release on unknown identity or unproved changes |

## Findings and corrections

| Finding | Consequence | Correction |
| --- | --- | --- |
| Large marketing hero and repeated chooser guidance | Work destinations are displaced by decoration and redundant instructions | Compact task-led workspace home, visible page-level h1, explicit zero-access explanation and account/access guide |
| Avatar menu mixes navigation, theme gallery, presentation toggle and personal settings | Users must understand several ways to reach the same task | Stellar menu groups Profile, Security & sessions and Appearance; the full theme and icon controls live in the account destination |
| Account action component is recreated during each menu render | Keyboard focus can disappear when install guidance is shown | Stable account-row component with focus-preservation regression |
| Dark-compatible grey base activates different Stellar surfaces inconsistently | Shell and account/navigation behavior can disagree | Shared active-appearance predicate used by router, account, profile and Kite mobile labels |
| Mobile Home refers to both app home and broker dashboard | Users cannot tell whether they are leaving the workspace | Stellar's local broker dashboard tab is Overview; app rail Home remains workspace home; legacy themes keep their labels |
| Drawer declares modal semantics but background controls remain usable | Pointer/keyboard users can interact with content behind navigation | Inert sibling regions, scroll lock, focus restoration and mobile Back registration; pre-existing inert state is preserved |
| Search surface is a clickable div | Keyboard activation does not match the visual control | Native labeled button supports Enter and focus |
| View statement and More controls do nothing | Users cannot complete the promised action | Remove unimplemented actions; show data provenance and use existing portfolio destinations |
| Offline/failed holdings and positions render as empty | Missing data can appear to prove there is no exposure | Explicit DataState component and separate loading/offline/unavailable/stale/ready handling |
| Missing last price becomes zero current value or a fabricated loss | Financial interpretation is misleading | Null-safe calculations: partial valuations and unknown P&L display as unavailable |
| Zero quantity falls back to another quantity field | Closed positions can appear open | Nullish quantity selection preserves a valid zero |
| Missing P&L becomes zero and zero bars have a minimum visible width | Unknown or flat outcomes look like actual gains/losses | Unknown stays unknown; verified zero stays zero; chart has textual values and truthful widths |
| Ordinary menu sign-out invokes server-wide revocation while Profile is browser-only | A routine local action unexpectedly ends other devices and misses local push cleanup | Shared browser-only sign-out workflow clears local identity even if device cleanup fails; explicit all-device revocation stays separate |
| Generic quote fallbacks imply 0% movement | Incomplete quotes get classified as gainers | Validate finite prices/close/change; derive percentage from previous close and keep unknown separate |
| Empty gainers/losers list says quotes are missing even when opposite moves exist | Empty-state explanation contradicts available data | Per-list explanations, personal portfolio scope and explicit stale snapshot warning |
| Calendar tabs are inert or unavailable while the empty message implies feed failure | No clear distinction between content, capability and failure | A single Market calendar group, source/type labels and honest empty/error states |
| Profile save trusts a 2xx response for uploaded photos/name | A dropped legacy field can still look saved | Check acknowledgment of submitted values before updating local cache or illustrated-avatar preference; retain rejected drafts |
| Raw security response is assumed complete | Client can report success without usable refreshed identity | Verify returned profile/tokens before accepting sign-in state; uncertain responses tell the user to sign in again |
| Small labels use accent/icon-grade colors | Several themes fail text contrast despite readable main text | Targeted neutral text/link roles for navigation, search placeholders, dock metadata, helper copy and admin action fills; financial token values are unchanged |
| Standalone CSS mirrors are treated as arbitrary unapproved source | Reviewed presentation-only releases are blocked after export regeneration | Immutable proof admits only the exact embedded reviewed CSS substitution; any HTML/JS delta, duplicate/missing block or style breakout fails closed |

## Architecture rules retained

- No copied design-system assets, new external fonts, dependencies or framework.
- Existing theme IDs and persisted packages remain compatible. Stellar remains
  opt-in and reversible. Cosmetic theme semantics never authorize a broker action.
- Shared display calculations reject malformed numbers instead of coercing them
  into money. Zero is a valid value, distinct from absence.
- UI accent, navigation selection, status and monetary result remain separate.
  Profit/loss values and trading colors are not restyled to decorative bronze.
- New content uses existing destination/event owners; no duplicate account API,
  broker execution path or player transport is introduced.
- Shared state vocabulary is implemented in DataState; user copy describes the
  product state and next action instead of exposing implementation details.
- Canvas/chart semantics, API transport, protected frontend contracts and the
  complete backend source tree remain unchanged by this follow-up.

## Release proof

The generated export exception is not a blanket path allowlist. It verifies:

1. Both commits are known, with verified ancestry.
2. The full backend tree and protected frontend contracts are identical.
3. Changed manager source matches the exact reviewed module loaded in the
   publication process.
4. Old/new standalone files each embed exactly one old/new immutable
   `frontend/public/media/color-scheme.css` block.
5. Removing only those exact blocks leaves byte-identical HTML/JavaScript.
6. Missing/duplicate blocks, same-CSS arbitrary HTML changes, script changes,
   markup changes and CSS style breakouts are rejected.

No generator from a candidate commit is executed as part of the proof. Tests
exercise both recognized export paths and reject unsafe deltas. Normal release
fingerprint/metadata, disk reserve, ancestry and atomic-pointer checks remain.

## Validation and limits

The original complete frontend baseline passed 3,046 tests in 348 files before
this audit's fixes. New cases cover financial display absence/zero, portfolio
calculation, percentage movement, data-state vocabulary, menu focus/routing,
profile acknowledgment and drawer background isolation. Browser fixtures cover
failed/empty/partial/verified broker data and keyboard search as well as the
existing route/theme/viewport matrix. All broker requests in those tests are
intercepted; they do not place orders or validate a live trading session.

The broker quote contract was cross-checked against the [official Kite market-quote documentation](https://kite.trade/docs/connect/v3/market-quotes/): previous-close and last-price values determine percentage movement; absolute net change is not presented as a percentage.

The all-theme matrix remains required, not replaced with Stellar-only checks.
Native and real-player material checks remain distinct from actual-device and
streaming acceptance. Passing fixtures cannot establish live broker readiness,
stream continuity, or an exhaustive absence of bugs. GitHub jobs that fail before
reporting executable steps are not described as green CI.

The user explicitly authorized merging all reviewed changes. Merge and deployment
receipts must identify their actual SHA and state; no production backend restart
or safety-gate override is authorized or needed for this presentation change.

## Navigation model

```mermaid
flowchart TD
  Home[Workspace home] --> Kite[Kite: market work]
  Home --> Echo[Echo: audio]
  Home --> Space[Space: television]
  Home --> Access[Request or manage workspace access]
  Account[Account menu] --> Profile[Profile: identity]
  Account --> Appearance[Appearance: theme, type, motion and presentation]
  Account --> Security[Security and sessions]
  Account --> Home
  Kite --> Broker[Broker connection]
  Kite --> Overview[Account overview]
  Kite --> Portfolio[Holdings and positions]
  Overview --> States[Checking / offline / unavailable / stale / confirmed]
  Security --> Local[Sign out this browser]
  Security --> All[Explicitly confirm all-session revocation]
```

Workspace access, account identity and broker authorization are separate
boundaries. A theme selection changes none of them. The navigation labels and
UI events above reuse their existing route/endpoint owners.

## Verified local disposition

Audited implementation commit: `1cb76cee56730d43dc9693eb8d217276e1c007bf`.
The subsequent documentation commit changes no product or publisher code.

- Full frontend suite: **3,059 passed in 350 files**.
- Complete browser matrix: **83 passed**, covering every existing tested theme,
  desktop/mobile routes, Stellar account flows at 320/390/1440px and five broker
  data-state/recovery scenarios. Prior non-Stellar contrast failures are fixed;
  the matrix has not been narrowed or exempted.
- Immutable-source publisher proof: **32 passed**. Both standalone export paths
  admit only exact reviewed CSS substitutions and reject arbitrary HTML/JS changes.
- Production frontend build/TypeScript and both Stellar source guards: **passed**.
- Existing unchanged native source evidence: **43 tests and TypeScript passed**.
- Player-document material/reset evidence for the unchanged material bridge:
  **2 passed**. External streams remain blocked in this harness.
- The actual immutable branch commit passed the revised compatibility proof
  against running backend `ecab0f10fd1e3f454a097b3eca2a4f48207b9cee`.
- Complete backend source and protected frontend contracts: **unchanged**.

The local fixes cover the concrete findings recorded above. They are not a
claim that an entire trading application has no remaining bugs, or that fixture
coverage replaces real-device, playback and operational acceptance. GitHub's
zero-step failures remain a separate CI infrastructure/evidence limitation;
merge is explicitly authorized by the user, not justified by calling CI green.
Actual merged and published identities are recorded in the release receipt.
