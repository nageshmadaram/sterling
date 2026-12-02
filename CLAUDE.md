> **Development fast-track — owner-directed, 2026-12-02.** The project is in private development. [Current development release policy](docs/operations/DEVELOPMENT_FAST_TRACK.md) supersedes conflicting mandatory contributor process in this document. Tests, TDD, CI/CD, independent PR review, work-record hooks, and mandatory PRs are optional for development delivery; do not run them by default. Preserve test definitions and historical evidence for restoration before customer launch. Never claim unexecuted checks passed. This changes delivery procedure only; no live broker orders, authentication/tenant isolation, runtime risk controls, recovery safeguards, or customer release authorization are waived.

# Sterling — Project Instructions

## A. Tool Priority (All Projects)

### 1) Code exploration & impact → code-review-graph FIRST
ALWAYS use code-review-graph MCP tools before Grep/Glob/Read.

- Exploring → `semantic_search_nodes` or `query_graph`
- Impact → `get_impact_radius` or `get_affected_flows`
- Review → `detect_changes` + `get_review_context`
- Architecture map → `get_architecture_overview` + `list_communities`
- Relationships → `query_graph` (callers_of / callees_of / tests_for / imports_of)

Fall back to `rg` / `fd` / `sg` only when the graph cannot answer.

### 2) Architecture quality → TrueCourse
Use TrueCourse for:
- Circular dependencies, layer violations
- God modules / dead modules / coupling
- Cross-service flows (frontend ↔ backend)
- Spec / intent drift, architecture health

Commands: `truecourse analyze` | `truecourse list` | `truecourse dashboard`

**Rule:** code-review-graph = daily coding & impact. TrueCourse = architecture health.

### 3) Preferred CLI
`rg` (not grep) · `fd` (not find) · `sg` (ast-grep) · `jq` · `yq` · `gh` · `tsc --noEmit`

---

## B. Dynamic Skill Usage (Universal — Token Efficient)

**Rules**
1. Prefer **1–3 skills max** per task. Never load many skills.
2. Match skill to **task type** (table below). If none fit, use tools only.
3. Prefer a good skill over long free-form reasoning.
4. After skills, return to code-review-graph for code exploration.
5. Do **not** use content/social skills (baoyu-post-*, comic, wechat, etc.) unless the user explicitly asks for content/publishing.

### Routing table
| Task type | Tools first | Skills (pick 1–3) |
|-----------|-------------|-------------------|
| Explore / impact / PR review | code-review-graph | `architecture-review`, `requesting-code-review` |
| Architecture (cycles, layers, god modules) | TrueCourse | `architecture-review` |
| Bug / regression | graph if code | `investigate-bug`, `systematic-debugging`, then `verification-before-completion` |
| New feature | graph | `writing-plans` / `make-plan` → `implement-feature` → `test-driven-development` → `verification-before-completion` |
| Planning only | — | `brainstorming`, `writing-plans` |
| Frontend / UI | graph if code | `frontend-design`, `ui-ux-pro-max`, `react-best-practices` (if React) |
| Security-sensitive | graph | `security-review` |
| Docs / slides / sheets | — | `docx` / `pdf` / `pptx` / `xlsx` |
| Context / long session | — | `context-optimization` |
| Unfamiliar area | graph | `smart-explore`, `learn-codebase`, `pathfinder` |

### Core skills (default toolbox)
`systematic-debugging`, `investigate-bug`, `test-driven-development`, `verification-before-completion`, `writing-plans`, `executing-plans`, `implement-feature`, `requesting-code-review`, `architecture-review`, `brainstorming`, `smart-explore`, `learn-codebase`, `context-optimization`, `using-superpowers`, `security-review`

Domain skills (frontend, finance, supabase, baoyu-*, obsidian, etc.) = **on demand only**.

---

## C. Sterling Critical Invariants (Never Violate)

The SuperTrend entry path is `kite_engine/service.py::_make_place_cb._cb` (there is no `evaluate()` / `paper_store`).

- Correlation: `state.feed_correlation()` → `CorrelationTracker.update()` with **finalized** 1H closes only (never a live LTP), at most once per bar (`bar_ts_ms` dedupe), from every scan pass
- Drawdown breaker: `state.drawdown_multiplier()` → `DrawdownCircuitBreaker.update()` **FIRST** in `_cb`, fed **account equity** (`service.account_equity_inr`: opening balance + payin − payout + realized + unrealized MTM), never F&O margin; HALT/RESET blocks the entry. `wire_risk_infra` defaults **True**
- Daily loss: realized **+ unrealized MTM** (`live_safety.refresh_open_mtm` / `open_mtm_inr`) ≤ limit blocks new entries; exits are **never** blocked; `DailyLossConfig.flatten_on_breach` (default False) requests exits via `monitor._exit_position`
- `risk_pct` capped at 2.0% (`schemas.MAX_RISK_PCT`)
- `CalibrationService.record_trade()` on **every** SuperTrend position close (`kite_engine.positions.close`, paper/sim/live)
- Walk-forward: **no lookahead** (never use test window for threshold selection)
- Sensitivity sweep: **NOT implemented** (`db.save_sensitivity` has no callers) — do not assume cached sensitivity results exist
- Per-user breaker/tracker instances live in `kite_engine/state.py` (`_breakers`, `_correlation`); `calibration_service` is a lazy singleton
- Obtain `CalibrationService` only via `get_calibration_service` (FastAPI `Depends` / the provider injected into `positions`) — never construct it directly
- Do **not** Grep v3 modules (`engines/analytics/`, `engines/risk/`, `services/calibration.py`) — use graph

---

## D. Style
- Precise and concise
- Small verifiable steps
- Re-check invariants when touching `evaluate()`, risk, or paper_store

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
| ------ | ---------- |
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

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).

## Capability ownership

| Need | Use |
|------|-----|
| Daily coding, callers, impact, PR risk, MCP token savings | **code-review-graph** |
| Architecture: cycles, layers, god modules, violation dashboard | **TrueCourse** |
| Knowledge graph over code + docs (+ `/graphify`, broader context) | **Graphify** |
| Plan / debug / implement / verify process | **Skills** (1–3 max) |

Do not use all three graphs for the same question. Pick one owner from the table.
Graphify skill is global (`~/.claude/skills/graphify`); per-repo data lives in `graphify-out/`.
## Context & token discipline

1. **Graph before tools:** code-review-graph for code impact; Graphify for code+docs knowledge; TrueCourse for architecture health only.
2. **Plan first:** Non-trivial work → plan (writing-plans / brainstorming) → user approves → prefer **new session** before large implementation.
3. **Small scope:** Small feature branches and focused PRs; new session if the thread drifts or context is heavy.
4. **No repo dumps:** Never paste entire trees; use graph tools + minimal reads.
5. **Skills:** 1–3 max per task.
6. **MCP:** Keep few servers enabled (code-review-graph essential). Disable unused MCPs.
7. **Model routing (guidance):**
   - Research/docs/summaries → smaller/faster model
   - Normal coding → mid-tier model
   - Hard architecture / risk invariants → strongest model only when needed
8. **Docs as cache:** Prefer focused files under `docs/` (and `docs/ai/`) over wide search.
9. **Standards live in repo:** CLAUDE.md + docs/ai — don’t re-prompt the same rules every session.

## AI docs (detail)
- Token/session: `docs/ai/CONTEXT.md`
- Workflows: `docs/ai/WORKFLOWS.md`


## Mandatory Sterling tracking policy
Read and follow root `AGENTS.md`, especially "Mandatory AI tracking, release notes, and verification", before starting work and before every handoff. It governs all To-do updates, PR tracking, release explanations, and UI verification instructions.
