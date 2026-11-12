#!/usr/bin/env python3
"""Read-only, tenant-redacted readiness diagnostic for a blocked maintenance gate.

Usage: python3 scripts/diagnose_kite_inventory.py BACKUP/coverage.json

The report does not call Kite, read/decrypt passwords, print owner identifiers,
change a broker session, or authorize a restart. Only an actual owner-authorized
broker read and the existing `sterlingctl maintenance-check` can resolve UNKNOWN.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

IST = timezone(timedelta(hours=5, minutes=30))
NEEDED = frozenset({
    "is_paper", "is_active", "api_key", "api_secret_enc", "access_token_enc",
    "token_expires_at_ms", "last_login_at_ms",
})


def token_expiry_ms(issued_ms: int) -> int:
    """Next Kite token-reset boundary after issued time, 06:00 IST."""
    at = datetime.fromtimestamp(issued_ms / 1000, tz=IST)
    reset = at.replace(hour=6, minute=0, second=0, microsecond=0)
    if at >= reset:
        reset += timedelta(days=1)
    return int(reset.timestamp() * 1000)


def summarize_accounts(rows: list[dict], now_ms: int) -> dict[str, int]:
    """Count readiness reasons, never return identity, credential or holdings."""
    counts: Counter[str] = Counter()
    for a in rows:
        if bool(a["is_paper"]):
            counts["paper_skipped"] += 1
            continue
        if not bool(a["is_active"]):
            counts["inactive_skipped"] += 1
            continue
        counts["active_live_profiles"] += 1
        if not a["api_key"] or not a["api_secret_enc"]:
            counts["missing_api_credentials"] += 1
        if not a["access_token_enc"]:
            counts["missing_stored_access_token"] += 1
            continue
        expiry = a["token_expires_at_ms"]
        if not expiry and a["last_login_at_ms"]:
            expiry = token_expiry_ms(int(a["last_login_at_ms"]))
        if not expiry:
            counts["token_expiry_unknown"] += 1
        elif int(expiry) <= now_ms:
            counts["token_expired_by_local_clock"] += 1
        else:
            counts["token_within_stored_window_broker_unverified"] += 1
    return dict(sorted(counts.items()))


def summarize_coverage(coverage: Path, now_ms: int | None = None) -> dict[str, int]:
    rows = json.loads(coverage.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("Invalid backup coverage format")
    ledger = [r for r in rows if isinstance(r, dict)
              and r.get("name") == "canonical_intent_journal"]
    if len(ledger) != 1 or ledger[0].get("coverage") != "COPIED":
        raise ValueError("Canonical runtime ledger not proven backed up")
    source = ledger[0].get("path")
    if not isinstance(source, str) or not source or not Path(source).is_absolute():
        raise ValueError("Canonical runtime database path is unavailable")
    db_path = Path(source)
    if not db_path.is_file():
        raise ValueError("Canonical runtime database is unavailable")
    uri = "file:" + quote(str(db_path), safe="/") + "?mode=ro"
    with sqlite3.connect(uri, uri=True, timeout=3) as db:
        db.execute("PRAGMA query_only=ON")
        columns = {str(row[1]) for row in db.execute("PRAGMA table_info(kite_accounts)")}
        if not NEEDED.issubset(columns):
            raise ValueError("Kite account registry schema is unavailable")
        # Column whitelist is static. Only counts and booleans leave this process.
        wanted = ",".join(sorted(NEEDED))
        db.row_factory = sqlite3.Row
        records = [dict(row) for row in db.execute(f"SELECT {wanted} FROM kite_accounts")]
    return summarize_accounts(records, now_ms=now_ms if now_ms is not None
                              else int(datetime.now(timezone.utc).timestamp() * 1000))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("coverage", type=Path)
    args = parser.parse_args()
    try:
        counts = summarize_coverage(args.coverage)
    except (OSError, ValueError, sqlite3.Error, OverflowError, TypeError) as exc:
        # No paths, owner names, account ids, credentials or raw DB errors.
        print("LOCAL KITE SESSION INVENTORY: UNKNOWN")
        print("Diagnostic failure category:", type(exc).__name__)
        return 2
    print("LOCAL KITE SESSION INVENTORY — read-only, anonymized")
    for key, count in counts.items():
        print(f"{key}: {count}")
    print("Broker positions/orders/GTTs/alerts: NOT CHECKED")
    print("Production maintenance restart: NOT AUTHORIZED by this diagnostic")
    if not counts.get("active_live_profiles"):
        print("No active live Kite profile could be established; broker inventory remains UNKNOWN")
    elif counts.get("missing_stored_access_token") or counts.get("token_expired_by_local_clock"):
        print("Next: affected Sterling users must authenticate their own broker sessions")
    else:
        print("Next: investigate owner-authorized Kite read failures; a stored token is not broker proof")
    return 0


if __name__ == "__main__":
    sys.exit(main())
