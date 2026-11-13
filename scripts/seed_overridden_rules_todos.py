#!/usr/bin/env python3
"""Idempotently register development release exceptions in the actual Sterling To-do.

Only updates To-do items for the selected operator. Does not change runtime
configuration, broker accounts, user permissions, or deployment controls.

Run with Sterling's configured backend Python:
  <sterling-runtime-python> scripts/seed_overridden_rules_todos.py
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sterling_todo import _default_user, _open

TOPIC = "Overridden Rules"

# Records are debt items, NOT evidence of an active waiver. Preserve owner edits.
RULES: tuple[tuple[str, str], ...] = (
    (
        "P0: Separate API and frontend release lifecycle from Kite execution",
        "State: REQUESTED, NOT IMPLEMENTED. Development goal: publish app updates independently of broker login readiness. "
        "Scope: split trading worker/service lifecycle from API and web, preserve auth contracts and rollback. "
        "Failure mode: global release outage from one tenant's expired token. "
        "Restore before production: demonstrate zero interruption of open-position protection under multi-tenant canary and rollback.",
    ),
    (
        "P0: Tenant-scoped broker session and inventory readiness",
        "State: REQUESTED, NOT IMPLEMENTED. Broker token missing/expired must mark only its own tenant RECOVERY_REQUIRED. "
        "Never treat UNKNOWN as zero positions or authorize new orders. "
        "Restore before production: tests with disconnected tenant A and active trading tenant B, including positions, orders, GTTs, alerts, and reconnect.",
    ),
    (
        "P0: Crash-safe execution worker handoff and restart recovery",
        "State: REQUIRED, NO WAIVER. Maintain durable journal, idempotency keys, fencing leases and protective stop ownership. "
        "Test unknown broker order outcomes, fills during restart, partial exits, orphaned GTT, leader replacement, and no duplicate order submission. "
        "Restart trading worker only when its tenant-specific handoff is proven.",
    ),
    (
        "P0: Isolate development simulation from real Kite transport",
        "State: REQUIRED. A config label 'development' is not proof of a paper broker. "
        "Define immutable simulation adapter and separate test identities, databases and environments. "
        "Do not weaken safeguards on hosts holding real Kite sessions. "
        "Restore before production: server-side environment attestation, zero cross-mode routing, and negative tests.",
    ),
    (
        "P0: Replace global maintenance-flatness requirement with scoped continuity",
        "State: REQUESTED, NOT IMPLEMENTED. Existing maintenance gate requires all live sessions readable and no managed positions, "
        "so one disconnected tenant blocks everybody. Separate application rollout authorization from worker-handoff authorization. "
        "Keep SAFE_MODE/HALT and account-level UNKNOWN protections. "
        "Restore before production: 1,000,000-user conceptual scale, actual multi-tenant fault-injection tests, recovery and rollback.",
    ),
    (
        "P1: Broker connection archive versus permanent removal",
        "State: REQUESTED, NOT IMPLEMENTED. Admin currently receives HTTP 423 when broker flatness cannot be proven. "
        "Design a reversible hidden/archived presentation state that retains full durable identity, audit and reconciliation liability. "
        "Allow permanent removal only after account-level exposure proof; never make delete/deactivate a way around global gates.",
    ),
    (
        "P1: Time-bounded development process waiver ledger",
        "State: REQUESTED, NOT ACTIVE. Record each deferred CI, CD, reviewer, billing or release-signoff check with reason, "
        "actor, timestamp, branch, SHA, scope, rollback, expiry and re-enable criteria. "
        "No exception may grant live trading, bypass tenant access, alter secrets, or suppress UNKNOWN broker exposure. "
        "Restore before production: approval, non-bypassable audit log and automatically expiring exceptions.",
    ),
    (
        "P1: Compatible schema migrations and blue-green release",
        "State: REQUESTED, NOT IMPLEMENTED. Use expand-migrate-contract schema patterns and versioned API contracts. "
        "Run old/new API concurrently while existing execution workers remain on pinned source. "
        "Restore before production: canary, frontend/backend compatibility tests, bounded rollout, health and instant rollback.",
    ),
    (
        "P1: Observability for deferred release/security controls",
        "State: REQUESTED, NOT IMPLEMENTED. Surface current backend/frontend SHA, active waiver list, pending production gates, "
        "per-tenant readiness aggregate (without revealing credentials or personal broker data), restore proof and incidents. "
        "Restore before production: alerts, immutable audit trail, ownership, expiry and independent release checks.",
    ),
    (
        "P1: Re-enable production quality and approval controls",
        "State: DEFERRED BY REQUEST FOR DEVELOPMENT PROCEDURE ONLY; hosted CI failures are not passing tests. "
        "Track CI/CD, exact-SHA application tests, independent security review, penetration tests, "
        "Cloudflare exposure, credential recovery, security controls, 2 GiB+ disk reserve and verified rollback. "
        "Restore before production: passing job-step evidence and release review, separate from broker execution authority.",
    ),
    (
        "P1: Reconcile existing development release with pending backend",
        "State: PENDING; NOT DEPLOYED. Frontend ca2098cd95601a402bebb12292644f029884dd80 verified; "
        "backend running 56e9300fa23a6b33861dcb99431a8c5e3cf7f077; "
        "main candidate 7061562f8622810b10ea6583404eac88fe659509. "
        "Global broker inventory UNKNOWN: two active live profiles, one missing access token and one locally-valid/unverified. "
        "Do not call latest backend deployed until runtime SHA and public health are verified.",
    ),
)

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--user", default=None, help="Sterling user ID; default is operator")
    p.add_argument("--dry-run", action="store_true", help="Show intended changes without writing")
    args = p.parse_args(argv)
    if args.dry_run:
        for title, _ in RULES:
            print(f"WOULD REGISTER ({TOPIC}): {title}")
        return 0
    store = _open()
    uid = args.user or _default_user()
    existing = {item.title: item for item in store.list_items(uid, include_archived=True) if item.topic == TOPIC}
    for title, detail in RULES:
        if title in existing:
            print(f"UNCHANGED: {existing[title].id} {title}")
            continue
        item = store.create(uid, title=title, details=detail, topic=TOPIC, status="later", actor="ai")
        print(f"CREATED: {item.id} {title}")
    saved = store.list_items(uid, include_archived=True)
    found = {item.title for item in saved if item.topic == TOPIC}
    missing = [title for title, _ in RULES if title not in found]
    if missing:
        print(f"ERROR: {len(missing)} expected To-do items could not be read back", file=sys.stderr)
        return 2
    print(f"VERIFIED: {len(RULES)} requested exception/debt items in the real To-do database.")
    print("NO RUNTIME OVERRIDE OR BROKER CHANGE PERFORMED.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
