# Sterling architecture and experience audit

Baseline: merged `5c609eb1a99398b7a70246f80c7937c2330eefc3`. Date: 8 November 2026, Asia/Kolkata. Tracking: `201913831feb`.

## What this audit establishes

The artifact ledger enumerates 3,023 tracked application, test, design and delivery artifacts under backend, frontend, scripts, deploy, mobile and .github, plus the listed root contracts. Standalone media documents are also inspected by the UI inventory. Python syntax/declarations were inspected without importing application code: 1,581 files, no parse errors. There are 417 application HTTP/WebSocket route declarations (including multi-method `api_route` declarations); declarations in test fixtures are counted separately. The repaired UI inventory parses every production TypeScript file, including nonvisual hooks and stores. The UI ledger for the proposed working tree (including the new hub model) records 522 files, 937 button sites, 22 form sites, 377 input sites and 30 static dialog sites. These are source sites, not concurrent rendered controls.

[Artifact ledger](audit-20261108/artifact-ledger.csv), [route declaration ledger](audit-20261108/route-declarations.csv), [UI ledger](audit-20261108/ui-ledger.csv), [media document ledger](audit-20261108/media-document-ledger.csv) and [baseline summary](audit-20261108/baseline-summary.json) distinguish static inventory from manual review. A row saying `static_inventory_only` does **not** claim that its entire runtime behaviour was reviewed. Conditional mounts, dynamic paths, inherited dependencies and middleware need runtime checks. The ledgers are navigation and traceability artifacts, not a substitute for those checks.

This is an architectural and representative flow audit, not a claim that every branch or device has been exhaustively tested. No real broker order, live trading permission, credentials, user grants or frozen trading release were changed for this audit. Synthetic fixtures do not certify live broker connectivity or live stream availability. Runtime recovery remains NO-GO; a green UI build does not authorize trading.

## System model

```mermaid
flowchart LR
  User[Signed-in person] --> Policy[Session and explicit workspace grants]
  Policy --> Shell[Workspace shell and preferences]
  Shell --> Kite[Kite research and portfolio]
  Shell --> Media[Opaque Radio / TV players]
  Shell --> Admin[Administrator directory and scoped connections]
  Feed[Broker / market data] --> Cache[Candles, ticks, freshness and cache]
  Cache --> Signals[Strategy scans and research]
  Signals --> Kite
  Kite --> Review[Explicit order review]
  Review --> Safety[Canonical safety, risk and release authority]
  Safety --> Journal[Durable intent reservation]
  Journal --> Boundary[Recheck permissions and safety before send]
  Boundary --> Broker[Broker acknowledgement]
  Broker --> Reconcile[Reconcile fills, positions and unknown outcomes]
  Reconcile --> Kite
  Media --> Catalog[Station/channel catalogues and geographic metadata]
  Admin --> Policy
  Repo[Reviewed source] --> Build[Immutable build and release explanation]
  Build --> Proof[Backend/UI identity and compatibility proof]
  Proof --> URLs[Local, dev and Cloudflare publication]
  Recovery[Backups, frozen release and acceptance evidence] --> Safety
  classDef gate fill:#fff1da,stroke:#ac6900,color:#332100
  class Safety,Boundary,Proof,Recovery gate
```

The diagram describes responsibilities. Arrows are not a live health indicator, approval or instruction to send orders.

## Flow-by-flow review

| Flow | Source artifacts and boundary | Review result / remaining evidence |
|---|---|---|
| Sign-in and sessions | `backend/app/core/auth.py`; `endpoints/auth.py`; `frontend/src/pages/WorkspaceRouter.tsx` | Public tunnel/LAN origins cannot inherit anonymous development administration. Signed-in sessions and account policy remain separate. Protected APIs and private media documents previously returned 401 to anonymous public requests. No real-user password was entered during this audit. |
| Workspace and account authority | `core/feature_access.py`; `services/auth/account_policy.py`; `configuration_policy.py`; `WorkspaceChooser.tsx` | Explicit features plus visibility gate mounting; administrator role does not imply feature permission. Account tiers label effective grants rather than creating authority. Source tests and four mounted-route authentication coverage tests passed. |
| Preferences, navigation and unsaved settings | `WorkspaceRouter.tsx`; `PreferenceGate`; `StellarAppShell.tsx` | Navigation has a shared destination model, unsaved-draft guard, owner-scoped preference hydration and media back boundary. The new hub continues to hide unavailable previews and does not bypass access-request routes. |
| Market data to research | `endpoints/stream`, `candles`; `services` ingestion/cache; frontend `useKite*` hooks | Data acquisition, display and trading admission are separate responsibilities. Do not infer fresh prices from the existence of a chart or a connected UI. Provider/network and per-strategy market-session validation remains a distinct operational test, not proved by the artifact count. |
| Strategy signal to review | `engines/indicators`; strategy services/endpoints; signal/strategy boards | A strategy signal is a research event, not broker acknowledgement. The workspace workflow guide explicitly communicates this distinction. Strategy-specific parity, stale-candle and scan scheduling tests are listed in the ledger; no blanket parity result is claimed. |
| Review to canonical admission | `services/execution_service.py:383`; `services/safety_supervisor.py`; `services/shared_risk.py` | The execution service asks the safety authority instead of deciding admission locally. Release authority is checked for increasing exposure. 132 targeted tests cover selected admission, account binding, unknown-settlement and journal boundaries with isolated doubles. |
| Intent reservation to broker send | `core/trade_intent.py`; `services/execution_service.py:888`; `services/release_entry_authority.py` | Durable identity and account/session checks are followed by another safety check immediately before send. The before-send callback revalidates policy, source/config identity, shared risk, strategy origin permission and risk-approval age. Unknown responses require reconciliation; a failed UI request is not proof that no broker order exists. |
| Modify, cancel, protection and reduction | `services/execution_service.py` modify/cancel/protection methods; `services/execution/order_router.py` | Exposure-reducing operations and new risk have different contracts. Do not treat a blanket UI disable or a green health response as a substitute for exposure verification. Existing safety wiring tests passed; real account exposure/exit behaviour was not exercised. |
| Reconciliation and portfolio | execution recovery methods; reconciliation services; portfolio/positions hooks and ledgers | Broker acknowledgement, fill, local position and portfolio valuation are distinct states. The guide directs unknown outcomes to reconciliation rather than resubmission. Live account truth requires an authenticated broker read and is not inferred from fixtures. |
| Notifications and integrations | Telegram/push services; admin connection directory; delegated scopes | Administrative visibility, scoped settings and actual delivery are different states. Sending a user message is outside this audit. Notification delivery and real GitHub App authorization were not performed. |
| Radio/TV explore to playback | private media templates; shared discovery engine; adapters; host bridge | PR #566 fixed hidden TV navigation, mini-player clearance, progressive state results and map layer controls. 124 focused tests, 29 local and 29 published browser cases passed. Real providers returned 200; the street-tile bridge supplies origin identification while omitting credentials. No arbitrary URL or broker API can be relayed. |
| Review to merge to publication | work record; immutable build; `sterling_stack.py`; promotion script | PR #566 normal merge and published source identity were verified on local 5180/dev 5174/Cloudflare. Public source assets and release explanations matched. CI jobs unavailable through billing are not passing checks; CI/CD repair is deferred. |
| Backup and recovery | `backup_manifest.py`; `snapback_ops_scheduler.py`; `sterlingctl restore-check` | PR #565 now treats missing coverage/augmentation as incomplete, tested 33 cases. The real saved restore check still FAILED on frozen-manifest runtime/release identity mismatch. No trading release was re-frozen. This is an unresolved recovery condition, not an app UI publication certificate. |

## Findings and disposition

| ID | Priority | Evidence | Disposition |
|---|---|---|---|
| A01 | P1 operational | Real restore proof reports frozen `runtime_sha` / `release_tag` identity mismatch. Live readiness remains recovery-required. | **Open; trading remains NO-GO.** Follow-up `6d7fc656512a` reconciles the prior unavailable-tracker record. Reconcile approved source, backup identity, restore proof and acceptance evidence in a separate controlled recovery workflow. Do not suppress the errors or re-freeze merely to turn a status green. |
| A02 | P2 audit integrity | Installed TypeScript7 does not expose the compiler APIs used by `audit-ui.mjs`; the old inventory command could not run. | **Fixed here.** Use the existing Babel parser with explicit syntax failure. Include static TS artifacts as well as visual TSX, and exclude tests from production UI counts. Native regression tests validate the parser contract. |
| A03 | P2 navigation | Host mode hides `.tm-top`, which contained TV's mobile Explore tab; earlier fixtures used `hostHeader:false`. | **Fixed and published in PR #566.** Visible TV section navigation plus outer-header Explore command. Updated opaque-player fixtures use actual host-header mode, including tablet and landscape. |
| A04 | P2 layout | A fixed-height map could extend behind the mobile mini-player. Country results were a fixed small list. | **Fixed and published in PR #566.** Measure available viewport above fixed controls, resizable results, expandable supplied-state groups and bounded progressive loading. |
| A05 | P2 readability | Heavy country outlines, persistent large search and several mode labels dominated the map. | **Fixed in PR #566.** Low-opacity narrow borders, restrained country highlight, icon controls, area/collision-thinned labels; required credits are adjacent, not watermarks. |
| A06 | P2 design consistency | Stellar hub added arbitrary ordinal indices and a decorative workspace counter, inconsistent with the simpler chooser preference. | **Fixed here.** Remove ordinals/counter strip, retain meaningful account identity, add modest 3D destination illustrations and optional workflow guides. No simulated financial values. |
| A07 | P2 data completeness | Current public iptv-org channel metadata has no state/city fields. | **Explicit limitation.** Use supplied metadata and a clear unassigned group. Do not invent states from language, names or country centroids. A licensed richer provider or explicit owner metadata is required for full regional coverage. |
| A08 | P2 accessibility backlog | Static guideline scan reports 286 input-name candidates,105 nonsemantic-click candidates,17 transition-all sites,14 removed-outline sites,12 autofocus sites,5 transition responsiveness candidates and9 image dimension candidates. | **Triage required.** These heuristics can include correctly labelled composites/dynamic attributes. They are not286 confirmed inaccessible inputs. The current scan reports no critical findings or shell invariant failures; that does not certify the entire product. |
| A10 | P2 audit integrity | Several browser files had no page server for the isolated stellar.test host; older assertions also used an obsolete exact appearance label and treated native checkbox min-height:auto as a number. | **Fixed here.** Serve the real production build in isolated mode, target the current labelled menu, and measure actual rendered checkbox height. Assertions still exercise navigation, account identity, focus and control geometry. |
| A11 | P2 confirmed contrast | Profile initials inherited secondary text over the legacy accent background, producing 1.05:1 contrast in Stellar light at 320/390/1440px. | **Fixed here.** Use a neutral semantic surface and primary text for initials; keep the actual photo unchanged. Verify both themes with the existing computed-colour audit. |
| A12 | P2 confirmed contrast | Kite’s heading separator used a border token as text, producing 2.1:1 contrast in Stellar light at 390/1440px. | **Fixed here.** Use the existing muted-text token; retain the computed-colour assertion for the entire heading. |
| A13 | P2 confirmed contrast | The decorative Admin core had white 11px lettering on orange at 3.2:1 in Classic Light/Europe. | **Fixed here.** Use primary text over a subtle brand-tinted surface, checked across all seven presets. |
| A09 | P2 operations dependency | Remote workflow jobs were blocked before execution by account billing; required current-release CI execution evidence is absent. | **Deferred by user.** Preserve real check identities, advisory work-record policy, normal protections and trading NO-GO. Local tests cannot replace broker-entry release certification. |

## Experience architecture

The default screen should communicate a purpose, a clear next action and the status relevant to that action. Details belong where a person asks for them; numbers must describe real state, not decorate the page. Access, connection, freshness, acknowledgement and recovery must use distinct language.

The workspace hub now uses the existing shared Clay renderer for three destination illustrations. Models draw a still frame by default and animate on pointer interaction; offscreen/hidden views pause. Reduced motion and GPU/context-loss fallbacks are already handled by the shared renderer. The illustrations contain no account measurements and never imply that trading is enabled.

Optional workflow guides explain Observe→Review→Authorize→Track for Kite, and Explore→Choose→Listen/Watch→Keep/Return for media. Selecting a guide step changes descriptive content only; workspace navigation still uses the real grant/visibility checks. No broker or settings API is called by a preview.

This is the shared orientation layer, not a claim that every legacy screen has been redesigned. Subsequent per-screen work should be driven by the artifact ledger and confirmed usability defects, while keeping execution semantics, data uncertainty and operational authority visible.

## Reproduce and assess

```sh
npm --prefix frontend run ui:architecture
npm --prefix frontend run ui:inventory -- test-results/architecture-audit/ui-ledger.json
node --test frontend/scripts/ui-inventory.node-test.mjs
npm --prefix frontend run ui:guidelines
```

The first two commands are read-only source scans. They do not open databases, contact brokers or run application imports. Full local JSON reports are generated under `frontend/test-results/architecture-audit/`; the CSV ledgers retain a portable baseline in this directory. The guideline scan is advisory for historical debt and fails new regressions rather than hiding that debt.

Validation performed: 132 selected execution-safety tests, four route-auth coverage tests, 29 hub/shell/workspace UI unit tests, two inventory parser tests and three Python declaration-parser tests. The full 113-case isolated browser matrix passed across seven presets and representative phone/desktop routes. Six focused hub checks verify phone/tablet/desktop models, workflow interactions and serious/critical accessibility findings. The production build passed. Prior published Explore evidence is preserved in canonical `.runtime/stack/release-archives/pr566-deployment-verification.json`. Publication identity and remaining operational acceptance are recorded in the task and PR. Browser fixtures use the real built interface with synthetic sign-in/data; media rows in the theme matrix cover the shell, not authenticated live playback.

Remaining operational acceptance: successful full recovery/restore proof, current-release CI evidence, authenticated real broker/data/notification checks and device-specific user testing. None is silently waived by a graphical redesign.
