> **ARC UI scope pause — owner directive, 2026-12-29.** Do not work on Backtest, Astrology, Markets or Data pages until the owner explicitly resumes them. Preserve unfinished work on those pages without integrating it into active ARC UI fixes. Current priorities are working controls and scrolling, compact consistent desktop/mobile chrome, PCR, Signals, Watchlist, Orders, Positions and Holdings. Preserve real data, strategy logic and trading safeguards.

> **Execution preference paused — owner directive, 2026-12-16.** Do not use InstaBox until the owner explicitly resumes it. Use the Ubuntu machine for repository work, research, diagnostics, checks and deployment in the meantime. This overrides the InstaBox-first preference below; preserve existing data isolation, trading authorization and deployment controls.

> **InstaBox-first execution — owner directive, 2026-12-13.** Use the configured Sterling InstaBox machine and its installed CLI/agent skill as the default execution environment for repository work, builds, tests, research, diagnostics and deployment operations where the required access and runtime are available. Attempt the authorized InstaBox execution path before asking the operator to run commands. Do not use legacy Box as an alternative. Give the operator a minimal, preferably single-batch command only after an actual InstaBox execution/access failure, or when an action inherently requires the operator (such as device sign-in, GitHub App linking, or host-only authorization). State the specific failure or missing capability, and reuse the resulting evidence rather than requesting duplicate commands. Use connected repository tools directly for repository operations when appropriate. Never claim an execution, deployment or check succeeded without evidence. Preserve explicit approval requirements (including CI migration diff approval and no-merge instructions), credentials, data isolation, live-entry restrictions and existing deployment safety controls. InstaBox is the intended production host, but until the migration and cutover are verified, the existing production host remains authoritative; never start a competing broker engine or switch production routing prematurely. Fresh CI job boxes are separate from the persistent production machine. This directive changes execution preference, not trading authorization or the established routine deployment policy.

> **Dynamic instrument universe — owner directive, 2026-12-11.** All new or revised strategy scanners, capture plans, breadth calculations and evaluations must derive their universe from the broker's current instrument master and explicit per-account inclusion/exclusion settings, not fixed symbol lists or fixed expected counts. Support discovery of NSE, MF, MCX, BCD, NCO, NFO, BSE, CDS and BFO, subject to actual broker availability. Auto discovery includes F&O underlying families and all indices; users may add/remove catalog instruments or use a custom selection. Exchange-qualified identities are mandatory. Discovery does not imply a strategy can trade the instrument: enforce actual option availability, quote freshness, session policy, instrument-specific rules and contract suitability. Mutual funds and non-optionable indices may be context only. Report unavailable segments and unsupported instruments explicitly; never fall back silently to a static list. Record the point-in-time universe and its fingerprint for research, derive coverage thresholds from its cardinality, and never use today's universe to claim historical coverage. Preserve historical PHP parity fixtures and old captures as labelled frozen comparators only; do not expand new strategies using those fixtures. This rule does not authorize orders or live execution.

> **Canonical private-development delivery — owner clarification, 2026-12-11 (current).** Follow `docs/operations/SIMPLE_DEPLOYMENT.md` and `bash scripts/deploy.sh`. Do not reintroduce deferred deployment gates in ad hoc terminal commands, agent handoffs, wrappers, publication scripts or timers. In particular, no time-of-day/market-hours cutoff, mandatory research/profitability result, regression suite, CI, independent review or release certification is a prerequisite to routine development publication. Keep optional validation separate; accurately report NOT RUN or incomplete evidence. Preserve native Git/filesystem/service/build failure handling and deployment serialization. Never change live-entry authorization, order protection, authentication or tenant isolation as part of routine delivery. This clarification supersedes contradictory older routine delivery instructions below; go-live/customer launch safeguards remain separate.

> **Private-development release timing — owner-directed, 2026-12-03.** No market-hours or time-of-day freeze applies to development merges, publication, routine deployments, necessary service restarts or release-identity verification while Sterling is in private development with live entry disabled. This supersedes earlier timed release restrictions. It does not waive fresh broker flatness, no active automation, durable HALT, SAFE MODE, kill switch, authentication, tenant isolation, storage/recovery safeguards, or actual build and publication verification. Do not activate live trading. Re-establish an explicit owner-approved operational release-window policy before live-trading authorization or customer launch.

> **Mandatory feature-branch lifecycle — owner-directed, 2026-12-03.** `main` and `dev` are the only permanent development branches. After a feature/fix/ops branch has been merged into canonical history, `dev` is synchronized, and its changes are verified deployed to production, delete the merged branch from origin and any safely removable local copy. This is part of completing every deployment, not a separate approval or backup job. Never delete `main`, `dev`, tags, explicitly retained recovery/archive refs, a checked-out branch, or a branch with commits not reachable from the deployed revision and both canonical branches. Do not delete on merge alone or on a failed/unverified deployment. Use the routine post-publication cleanup in `scripts/cleanup_merged_branches.py`; report deletion failures separately without rebuilding or restarting services. Squash/rebase or otherwise ambiguous history requires proof of equivalent integration before deletion; do not force-delete unique work.

> **Project-wide routine deployment — owner-directed, 2026-12-03 (current).** Use `bash scripts/deploy.sh` for private-development releases. Once the host is enrolled with `bash scripts/deploy.sh --install`, pushes to canonical `main` are followed automatically. No mandatory PR, independent review, CI/CD checks, test suites, full backup, restore drill, recovery receipt or release certification is part of the routine path. Keep existing tests and backups; schedule recovery independently. Report checks as NOT RUN rather than fabricating passes. Build and actual publication verification are necessary to deliver runnable code. Compatible UI updates do not restart the backend; routine backend restarts require fresh broker flatness, no active automation, durable HALT and SAFE MODE. Dependency installation, explicit schema migration and service-unit changes retain their technical procedures. Never waive live-entry authorization, order protection, tenant isolation, or authentication. See [routine deploy policy](docs/operations/SIMPLE_DEPLOYMENT.md). This rule supersedes conflicting earlier routine-deployment instructions, not live-trading or customer-launch rules.

> **Project-wide recovery rule — owner-directed, 2026-12-03.** Routine deployments are not backup jobs. Do not automatically create pre/post-deployment backups, materialize a previously verified snapshot, or run full recovery certification solely to publish a routine change. Frontend-compatible releases preserve backend runtime. Coordinated low-risk releases may reuse an existing exact-release, current, independently established full restore proof only through an explicitly reviewed source-scope profile and validated repository/coverage evidence. Always acquire fresh broker inventory, durable HALT, SAFE MODE, clean source and identity checks. Unknown evidence blocks; never fabricate a PASS or automatically fall back to expensive recovery. Schema changes, storage faults with unresolved current impact, destructive changes, missing/stale/invalid evidence, independent restore drills and go-live certification retain their applicable full recovery requirements. Keep the scheduled/explicit recovery workflow separate and report deferred target recovery truthfully. Preserve all existing backups and live data. See [routine deployment recovery policy](docs/operations/ROUTINE_DEPLOYMENT_RECOVERY.md). Resume verified checkpoints; never repeat completed recovery work merely because a later phase failed.

> **Development fast-track — owner-directed, 2026-12-02.** The project is in private development. [Current development release policy](docs/operations/DEVELOPMENT_FAST_TRACK.md) supersedes conflicting mandatory contributor process in this document. Tests, TDD, CI/CD, independent PR review, work-record hooks, and mandatory PRs are optional for development delivery; do not run them by default. Preserve test definitions and historical evidence for restoration before customer launch. Never claim unexecuted checks passed. This changes delivery procedure only; no live broker orders, authentication/tenant isolation, runtime risk controls, recovery safeguards, or customer release authorization are waived.

<!-- code-review-graph MCP tools -->
## MCP Tools: code-review-graph

**IMPORTANT: This project has a knowledge graph. ALWAYS use the
code-review-graph MCP tools BEFORE using Grep/Glob/Read to explore
the codebase.** The graph is faster, cheaper (fewer tokens), and gives
you structural context (callers, dependents, test coverage) that file
scanning cannot.

### When to use graph tools FIRST

- **Exploring code**: `semantic_search_nodes` or `query_graph` instead of Grep
- **Understanding impact**: `get_impact_radius` instead of manually tracing imports
- **Code review**: `detect_changes` + `get_review_context` instead of reading entire files
- **Finding relationships**: `query_graph` with callers_of/callees_of/imports_of/tests_for
- **Architecture questions**: `get_architecture_overview` + `list_communities`

Fall back to Grep/Glob/Read **only** when the graph doesn't cover what you need.

### Key Tools

| Tool | Use when |
|------|----------|
| `detect_changes` | Reviewing code changes — gives risk-scored analysis |
| `get_review_context` | Need source snippets for review — token-efficient |
| `get_impact_radius` | Understanding blast radius of a change |
| `get_affected_flows` | Finding which execution paths are impacted |
| `query_graph` | Tracing callers, callees, imports, tests, dependencies |
| `semantic_search_nodes` | Finding functions/classes by name or keyword |
| `get_architecture_overview` | Understanding high-level codebase structure |
| `refactor_tool` | Planning renames, finding dead code |

### Workflow

1. The graph auto-updates on file changes (via hooks).
2. Use `detect_changes` for code review.
3. Use `get_affected_flows` to understand impact.
4. Use `query_graph` pattern="tests_for" to check coverage.


## Mandatory AI tracking, release notes, and verification

Applies to every AI contributor, task, investigation, documentation change,
work in progress, and PR. Read these rules before work; verify them at handoff.

### Sterling To-do is required throughout the work
- Use the existing KITE > To-do, via `scripts/sterling_todo.py` with the configured backend runtime Python (see script usage). Do not substitute a private checklist.
- Before substantive work, find or create an item with goal, scope, plan, and verification steps. Set active work to `in_progress`.
- Update it as scope, progress, findings, blockers, or next steps change, and before every handoff. Add branch, PR URL/number, and commit references as available. Every PR must have a live tracked item or the durable unavailable-tracker record described below.
- Use `next` for queued work and `later` for deferred work. Record blockers in details. Mark `done` only when the agreed scope and required checks are complete.
- Distinguish local implementation, PR open, merged, and deployed in the details. Never imply a local change is already visible in the running UI.
- Preserve history and reuse relevant items. Read back updates to verify they saved.
- If the tracker is unavailable, record the pending update in `docs/ai/pending-tracking-updates.md`, report the failure, and reconcile when access returns. Use the durable fallback below to continue commits and PRs without requiring a missing operator runtime. Never claim the tracker was updated when it was not.

### Durable fallback when the live tracker is unavailable

Use a real saved 12-character KITE ID whenever the tracker is available. If its
configured runtime, database, or authenticated access is unavailable, do not
invent a live ID, initialize a substitute database, or remove the work-record
check. Save a uniquely named `pending:<task-slug>` reference instead. This records
deferred tracking, not live tracking or permission to deploy.

The commit and PR body must contain:

```text
Todo ID: pending:task-slug
Tracking status: unavailable
Tracking record: docs/ai/pending-tracking-updates.md
```

Include exactly one matching fenced block in that Markdown file, using this
schema with concrete task values (the example placeholders are not valid):

```sterling-work-record
{
  "id": "pending:task-slug",
  "status": "pending",
  "title": "<task title>",
  "branch": "<feature branch>",
  "goal": "<intended result>",
  "scope": "<affected areas>",
  "blocker": "<actual tracker failure and unavailable access>",
  "plan": ["<implementation steps>"],
  "verification": ["<user action and expected visible result>"],
  "validation": ["<checks actually run, results and remaining gaps>"],
  "reconciliation": "<find/create the real KITE item, save these details and read it back>"
}
```

Keep release fields and truthful delivery status in the body as usual. Stage the
pending record with the code: the commit hook reads the Git index, and CI reads
the checked-out commit. A local-only file cannot satisfy either publication
gate. By default, `--file` validates the index and Git commit messages validate
HEAD. Use `--tracking-source worktree` only for local review of unstaged work.
Missing, duplicate, malformed or incomplete pending records fail validation.

When live access returns, reconcile and read back the real item. Preserve this
record's history, set its status to `reconciled`, and add the actual saved
`todo_id`. Future changes should reference the real ID. Existing pending
references remain valid only with the matching complete record and real ID when
reconciled. Pending tracking never means a local change is deployed or a live
tracker update succeeded.

### Detailed release explanations are required for every change
- Cover fixes, features, maintenance, and documentation. While work is uncommitted or under review, record the release explanation in To-do details and the PR body. Published release history describes shipped changes only.
- Sterling's release UI is generated from Git history through `frontend/buildChangelog.ts`. Preserve supported author fields in the final merge/squash commit body; a PR description alone does not populate that UI.
- Use `User summary:`, up to four `User detail:` lines, and `Why it matters:`. Keep each field within 280 characters (the parser truncates them). Include full organized details and verification instructions in the PR body and To-do item.
- Write in simple English, with the same substance as the final user explanation: original problem, what changed, resulting behavior, why it helps, affected areas, and remaining limitations.
- Include numbered user verification steps: starting screen/navigation, prerequisites or sample input, action, and expected visible result. Identify the build/environment and whether the change is deployed.
- Record actual validation results separately from suggested user checks. Never invent test passes, screenshots, UI checks, PR links, or deployment status.
- For changes with no visible UI effect, say so explicitly and give document or operational verification steps instead.
- After release, verify the intended build's release log contains the explanation. If access is unavailable, explicitly report this check as pending.

### Required handoff check
Before every final response, confirm the To-do reflects current status and PR
references; release explanations are saved for the current delivery stage;
verification instructions and actual check results are recorded; and the final
user summary agrees with those records. Clearly disclose pending updates,
unavailable systems, and unverified results. Never silently skip these duties.

These are mandatory contributor instructions. Automated enforcement requires
separate checks; a rules file alone cannot guarantee every AI will comply.

### Automated enforcement
The advisory GitHub `Work record` check validates every PR description and the
latest main commit for a saved To-do ID or complete durable unavailable-tracker record, supported release fields, numbered
verification, actual validation, and delivery status. Use the PR template and
preserve its fields in the merge/squash commit. Run
`python3 scripts/check_work_record.py --file <commit-message-file> --tracking-source head` before merge (use `index` for a staged candidate).
The check validates structure; it cannot access the private runtime database or
prove that UI steps were performed. Contributors must still save/read back the
live To-do and provide truthful evidence. Never treat passing syntax as proof
of deployment or UI correctness.
Run `python3 scripts/install_work_record_hook.py` once in each clone to enforce
these fields on local commits too. Existing unrelated hooks are never overwritten.
GitHub Actions requires working account billing. On 6 November 2026 the user
explicitly authorized making `Work record` advisory and merging PR #539 while
remote CI is unavailable. Keep the workflow, local validation, tracking and
release fields; these support release information in the UI. Do not make
`Work record` or its Travis replacement a required merge check without renewed
authorization. Preserve all other branch protections. Advisory or unavailable
CI is not a passing CI result, deployment approval or permission for live trading.
