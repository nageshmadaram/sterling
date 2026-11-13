# P0 Preflight — 2026-11-13 (Friday)

**Clock:** 12:00 IST, weekday → **market hours (NSE open)**. Extra-conservative mode: code, fixtures, mocks and GET-only.

## Environment map (verified)
| Surface | Where | Notes |
|---|---|---|
| Backend | `uvicorn main:app` on `127.0.0.1:8000`, cwd `/home/nageshmadaram/Sterling/backend` (main checkout), runtime `py312-20261019-5dd83443` | `GET /health` → `environment: production`, `live_execution: false`, `exchange_adapter: zerodha`, version 0.4.0 |
| Frontend (prod gateway) | `scripts/serve_frontend.mjs`, `127.0.0.1:5180` (+5173 listener returns 404) | serves `.runtime/stack/published` (release `91b548d3…`, backend `56e9300f…`) |
| `.claude/launch.json` | "Frontend" `npm run dev` :5173, "Backend" `python3 main.py` :8000 | **Stale**: :5173 is owned by the prod gateway process and 404s; the real UI is :5180 |
| DB | SQLite `backend/sterling_paper.db` (1.1 GB) | read here only via `file:…?mode=ro` + `PRAGMA query_only=ON` |
| Process env | `STERLING_LIVE_EXECUTION=false` | live order placement globally off at process level |
| Audit worktree | `.claude/worktrees/cool-hellman-f530fe`, no `backend/.env`, conftest isolates `STERLING_DB_PATH` to a temp file | tests run here cannot reach prod DB or broker credentials |

## Access
- UI at :5180 shows the **Sign in** form. Signing in is forbidden → authenticated UI journeys are walked from code, component tests and mocked Playwright fixtures; unauthenticated surfaces (sign-in, loader) were viewed live.
- Every backend data route needs `Bearer` auth (gateway returns 401 otherwise) → only `/health` exercised live.
- Claude in Chrome not connected; built-in browser used for localhost only.

## Start state snapshot
`evidence/state-snapshot-start.json` (read-only SQLite). Highlights:
- Kill switch: `execution_control` uid `default` = **HALTED** (`kill_switch`, legacy uid); owner `USR-0FD8F15C82`/`KITE-4DDDB5FE4E` = RUNNING/CLEAN; all `sim:*` RUNNING.
- Strategy modes (derived per SIMULATION_MODE.md): owner engine master `auto_execute=false` → Supertrend, Snapback, Gamma all **MANUAL**; no sim engine config keys → sim not armed. Price Rules (ema_trend) settings `PAPER_ONLY` for both owners. Adaptive Edge disabled.
- Positions/orders recorded in Sterling: 0 open positions, 0 sim positions, 0 open sim orders, 0 active sim GTTs, 0 non-terminal order intents, 0 non-zero broker inventory rows. (Broker-side Zerodha book not readable without auth — limitation.)
- 28 Price-Rules signal documents in `armed` status (signal watch state, app-managed; can change by itself during the day).

## Tracking
Live To-do write skipped (would write the production DB). Durable fallback `pending:e2e-audit-20261113` added to `docs/ai/pending-tracking-updates.md`.
