# Sterling → OpenAlgo-style platform: controlled migration

## Baseline and constraints

The proposed upgrade is additive. Sterling's live execution engine, persisted
orders, broker-account ownership, kill switch, SAFE_MODE, simulation tenant,
risk checks, and deployed release identity remain authoritative. This document
does not authorize trading or certify a release. OpenAlgo is an architectural
reference, not a replacement broker/execution engine.

Source audit for this first slice:
- `backend/main.py` already mounts many versioned `/api/v1` routers.
  A single *normalized broker contract* across them is **not established**.
- `frontend/src/pages/WorkspaceRouter.tsx` admits only Kite, TV, Radio,
  administration, and home; target `/python`, `/flow`, `/strategy`,
  `/tools`, `/trading`, and `/scalping` are **not** global workspaces.
- Kite already has charts, a tools menu, strategies and a live ticker; these
  existing features must not be described as absent or duplicated.
- Existing users can have separate account identities and simulation tenants.
  The request for a "single user / single broker session" must therefore mean
  **one authoritative session per account**, not one session for every user.

## Slice 0 — observable, non-authorizing inventory

`GET /api/v1/platform/surfaces` is an authenticated, Kite-feature-gated,
non-cacheable read-only endpoint that lists the proposed surface paths and
distinguishes the **existing partial API** from **planned UI routes**.
It never mounts those paths or enables execution. No new order route, worker,
credential, scheduler, websocket subscription, or broker contact is introduced.

The snapshot is *not* a permission token. Every future surface must independently
enforce identity, tenant scope, workspace grants, configuration authority,
risk gates, broker account binding, kill switch, reconciliation, and audit.

## Subsequent slices — each needs its own review and exact-SHA validation

| Slice | Deliverable | Non-negotiable acceptance |
| --- | --- | --- |
| 1 | Inventory existing sessions, order DTOs, WebSocket subscriptions, API routes and capability policies; define versioned read contracts | Parity tests prove no new broker calls or cross-tenant exposure |
| 2 | Shared account-scoped read facade and normalized responses under existing `/api/v1/` | Real/Simulation isolation, stale-feed and reconnect behavior, backwards compatibility |
| 3 | Central tool registry, discoverable read-only /tools UI in the existing Kite dock | Every tool gated by actual workspace permission; no new order capabilities |
| 4 | Isolated Python strategy editor and scheduler, offline only | No host filesystem/network/broker access by default; bounded CPU/memory/time, isolated runner and durable audit |
| 5 | Flow graph schema/validator and dry-run interpreter | Explicit allowlist of nodes, acyclic bounded execution, unknown nodes refused, broker actions disabled |
| 6 | Shared strategy/RMS read surface and simulated order intent adapter | All entry surfaces demonstrably use the same canonical risk and idempotency gate |
| 7 | Chart and scalping UI with read-only market data first | No keyboard/live submission without separate explicit order permission and end-to-end safety tests |
| 8 | Independent production acceptance | Every route, desktop/mobile, rollback, recovery, auth, safety drill and exact-SHA release reviewed and signed |

## Invariants and failure modes

1. Do not duplicate broker sessions or subscribe once per UI tab: use the
   account-scoped existing ticker manager, measure subscriptions first.
2. Do not combine Simulation and live routing by inference from a UI toggle;
   preserve explicit validated tenant identity in every request and event.
3. Do not let a Python/Flow process directly import a live broker client.
   Script and graph execution are future isolated offline capabilities only.
4. Reject stale/ambiguous fill evidence; never infer an order succeeded or
   failed solely from a network timeout.
5. Kill switch and SAFE_MODE block new entries across all surfaces while
   protective exits and reconciliation retain their existing authority.
6. Access is backend-enforced, not merely hidden in React navigation.
7. Old routes remain backward compatible until adapter parity tests prove
   retirement safe. Treat route aliases, feature flags and migration scripts
   as independent review items.

**Current acceptance:** Slice 0 is proposed for review. Runtime tests, mobile
verification, multi-account isolation tests, and all later slices are pending.
A merged commit, passing offline smoke test, or a UI route is not permission
to enable funded broker execution.
