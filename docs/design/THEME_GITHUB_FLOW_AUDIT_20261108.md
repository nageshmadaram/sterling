# All-theme experience and GitHub access audit

Date: 8 November 2026, Asia/Kolkata. Tracking: `201913831feb`. Feature branch: `feat/theme-access-flow-audit-20261108`.

## Confirmed gaps and corrections

| Gap | Cause and change | Evidence required |
|---|---|---|
| GitHub absent from Access summary | The three workspace feature flags are not GitHub's authority. GitHub uses Integration visibility, previously hidden under a generic settings heading. The summary now reads the real configuration policy and shows GitHub as enabled, disabled, administrator, inactive, checking or unavailable. Its edit action opens the same user's access settings. Cached report content is hidden after an authentication or permission refusal. | Mounted Access editor, real revision payload, errors/conflicts, all-theme browser cases. |
| Permission label did not explain GitHub | Name the section GitHub & integrations, expose Allow GitHub viewing and Save GitHub access, keep unrelated grants and the current policy revision. Show a saved state only after server acknowledgement. Existing Integration visibility also governs other integration viewing; the UI does not invent a new independent backend permission. | Existing feature-grant preservation plus scoped configuration tests. |
| GitHub viewer required Kite | `/ops/pull-request-report` and `/ops/delivery-view` inherited the generic Kite feature gate. Only these exact GET routes now reach the report adapter's scoped admission. An Integration viewer can use the separate `/github` destination without mounting Kite. Integration viewing is required even for a Kite user. Permitted viewers retain the public-repository fallback when the shared App is not connected; revoked viewing denies both report paths. Other methods and unrelated operations keep their original gate. | Full HTTP tests with Kite disabled; revoked grants; denied setup/disconnect/merge; existing authentication coverage. |
| Administrator ownership could be confused with viewing | The new link and checkbox grant viewing only. Shared App configuration, disconnect and merges continue to require the designated administrator on the server. No new credential field is added for ordinary users. | Negative authority and simulated-head/merge tests. |
| Other themes lacked orientation models/guides | Share the existing Clay models and optional workflow guides with Classic, Europe and Magic palettes. Shared workspace identity constants remove a potential import cycle. Keep each theme's existing app navigation and domain owners. The workspace dialog provides a return to the overview in every theme, for both ordinary and administrator accounts. | Theme/width/reduced-motion tests, illustration switch, renderer fallback, grant-filtered navigation. |
| Full-card label and guide actions conflicted | Full-page cards now have clear destination actions separate from local workflow buttons. Compact workspace dialogs retain their established behavior. No nested interactive controls and no mismatch between visible action and accessible name. | Browser accessibility checks and destination/focus tests. |
| Muted guide labels failed in Classic light | The old muted token gave2.66:1 text contrast. Use semantic secondary text for guide controls; selected state uses primary text. | Computed contrast audit, all seven presets. |
| Missing/confused regression status | Add a maintained26-family catalogue, a safe local runner and a portable HTML/JSON report. Missing/partial/skipped/stale results remain explicit rather than inferred from CI status. | Parser/report tests, full execution and inspection of generated report. |

## Design boundaries

The hub uses concise descriptions and explicit actions. Workflow guidance is optional. Models use the existing shared renderer, do not contain account values, start still and respect motion/illustration settings. Unsupported graphics retain a simple glyph. This phase improves common orientation and the GitHub/admin path; it does not assert that every legacy chart, order form or strategy screen has received a new visual design.

Session and configuration policy remain different authorities. Workspace grants still control Kite/Echo/Space mounting and access requests. GitHub viewing uses verified, current-owner configuration data and fails closed on policy failure. A policy outage has its own retry state rather than a misleading permission-denied message. Revocation is rechecked by the server; browser visibility never creates authority.

## Regression scope

See [the flow cases](PRODUCT_FLOW_REGRESSION.md) and the machine-readable catalogue. The combined runner includes the main theme/navigation/account/delivery suites, the new GitHub and orientation cases, SuperTrend/Gamma geometry, current broker-sheet CSS checks and controlled broker-login behavior tests. Backend admission/intent/unknown-settlement/recovery checks use fake providers. None performs a live broker order, sends a notification, merges a real PR or certifies a real restore.

Main advanced during this work with separately authored broker-login and disconnect changes. The working branch was rebased rather than overwriting them. Their relevant regression cases are included in the combined candidate verification. Separate work subsequently deployed backend92e7113a. This branch was synchronized with that main revision and its controlled maintenance guard tests are included. None of this branch has been deployed yet; source merge and live deployment are recorded separately in the PR and To-do.

## Remaining acceptance

Real GitHub App installation/configuration depends on administrator-supplied App credentials and repository installation. This task adds/repairs access and status flows; a synthetic connected fixture is not proof of an operational GitHub App. Real market-provider freshness, device-specific playback, notification delivery, broker/session acceptance and recovery proof remain separate. Historical failed restores are retained; current recovery claims need current dated operational proof, independently of this test suite. Live trading stays NO-GO. CI billing failures remain unexecuted CI, not failed test assertions or passing checks.

Final test results, exact candidate identity, PR and publication evidence are recorded in the work record as they become available.

## Broader-suite findings

The full media run exposed four older test assumptions: two inspected an Explore heading before lazy mounting and used retired hardcoded Stellar colours; two treated category navigation as below-player catalogue content. The tests now open Explore explicitly, check visible controls against canonical tokens, keep top navigation reachable and measure the actual catalogue below the player. They retain queue/playback and full visible contrast checks.

The updated checks found a real transient contrast defect while Radio category foreground/background colours interpolated together. Category selection now applies those colours immediately while retaining optional border/transform motion. Phone map actions now have44px targets. Map credits and the shared engine's geometry remain intact; standalone mirrors are regenerated from source.

The local disk reserve dropped below2GiB during concurrent releases. Only the package-download cache and this task's regenerable compiled UI output were cleared; installed dependencies, published releases, databases, backups and safety evidence were retained. The runner blocks larger commands below the existing reserve.

The expanded run also found low-contrast inherited text in the Stellar Dark portalled workspace dialog. Its heading, destination surfaces and supporting copy now use matching theme tokens. The Access summary uses two equal columns on phones and four on desktop; geometry tests scroll it into view before measuring alignment within each card. Inactive GitHub accounts take priority over administrator labels, and selected-user summaries reject another user's policy. Navigation tests recognize the compact dialog's visible accessible names. Targeted checks passed (21 browser cases; 51 mounted interface cases); a clean combined run follows these changes.

This task's ignored test evidence is stored on the mounted data disk at `/mnt/OS/Sterling-Validation/theme-flow-audit-20261108/test-results`, reached through the clone's existing `frontend/test-results` path. This preserves the system disk reserve. No application database, published build or operational backup was moved. The separate PR580/583 native restore-check proof was inspected and the older recovery To-do reconciled; that historical failure is no longer reported as the current restore result.

Additional GitHub-page readability coverage found another gap after the original combined 955-case set passed: Classic Light/Europe used decorative orange for small links, the new eyebrow used faint text, and Classic Dark's search placeholder had insufficient contrast. PR-report links now use readable ink plus underlines; labels and placeholders use semantic text roles. The same shared report correction applies inside Kite. Computed contrast and Axe assertions are now included in all fourteen GitHub-view browser cases, so this surface cannot silently escape the maintained regression set. The pre-correction pass is historical; current candidate results are recorded separately.

Phone/desktop visual review also exposed PR header labels running together. The report retained older header markup after the shared Release Center stylesheet evolved. Its title, repository action and metadata now have explicit responsive layout; labels and values stay separated, with a44px repository link. Geometry assertions measure the actual label/value separation in all fourteen GitHub-view cases. Representative phone and desktop screenshots were inspected.

Expanded long test identifiers caused the new diagnostic report to overflow at320px (594px content width). Case summaries now wrap, retain44px targets and give explicit empty-filter messages. Six browser cases cover320/390/1440px in light/dark mode, expanded failure text and filters. This diagnostic-report flow is the26th catalogue family.
