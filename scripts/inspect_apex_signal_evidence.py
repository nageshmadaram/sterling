#!/usr/bin/env python3
"""Read-only aggregate inventory; never imports research as live signals."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3

from app.core.runtime_env import load_sterling_env
from app.core.state_paths import state_path

load_sterling_env()


def report(label, path, query, columns):
    print(label, flush=True)
    if path is None:
        print("  NOT_CONFIGURED")
        return
    path = Path(path).expanduser()
    try:
        path.stat()
    except FileNotFoundError:
        print("  ABSENT")
        return
    try:
        with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",
                                     uri=True, timeout=2)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            rows = db.execute(query).fetchall()
        print("  "+" | ".join(columns))
        if not rows:
            print("  NO_RECORDS")
        for row in rows:
            print("  "+" | ".join(str(value) for value in row))
    except (OSError, sqlite3.Error):
        print("  UNAVAILABLE_OR_UNRECOGNIZED_SCHEMA")



def scoped_recent_coverage():
    """Match durable history to current owned real accounts, without identities in stdout."""
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from types import SimpleNamespace
    import json
    from app.services import db as registry
    from app.services.exchanges.kite.accounts import is_sim_account
    from app.engines.apex.research_view import scope_key
    from app.services.kite_engine.market_hours import calendar_covers, is_trading_day
    from app.core.exchange_calendar import special_session

    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    dates = []
    for offset in range(1, 32):
        day = today - timedelta(days=offset)
        if not calendar_covers(day):
            break
        if is_trading_day(day, exchange="NFO") or special_session(day) is not None:
            dates.append(day.isoformat())
            if len(dates) == 5:
                break
    print("\nAccount-scoped history and scanner coverage (previous verified sessions)", flush=True)
    print("Calendar:", "VERIFIED" if len(dates) == 5 else "INCOMPLETE")
    def readonly(path):
        conn = sqlite3.connect(Path(path).resolve(strict=True).as_uri()+"?mode=ro",
                               uri=True, timeout=2)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        return conn

    with closing(readonly(registry._DB_PATH)) as accounts:
        rows = accounts.execute("""
            SELECT a.id,a.user_id,a.is_paper,a.is_active,u.is_active AS owner_active
            FROM kite_accounts a JOIN users u ON a.user_id=u.id ORDER BY a.id
        """).fetchall()
    real = [row for row in rows if not row["is_paper"] and not is_sim_account(
        SimpleNamespace(id=row["id"], user_id=row["user_id"]))]
    scopes = {scope_key(row["user_id"],row["id"]) for row in real}
    with closing(readonly(state_path("data/apex-signals.sqlite3"))) as ledger:
        tables = {row[0] for row in ledger.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "apex_signals" not in tables:
            raise ValueError("Signal ledger schema unavailable")
        for index, account in enumerate(real, 1):
            scope = scope_key(account["user_id"], account["id"])
            print("ACCOUNT", index, "selected", bool(account["is_active"]),
                  "owner_active", bool(account["owner_active"]))
            for day in dates:
                count = ledger.execute(
                    "SELECT COUNT(*) FROM apex_signals WHERE scope=? AND session_date=?",
                    (scope,day)).fetchone()[0]
                runs = []
                if "apex_session_runs" in tables:
                    runs = [json.loads(row[0]) for row in ledger.execute(
                        "SELECT payload FROM apex_session_runs WHERE scope=? AND session_date=? ORDER BY updated_ms DESC,run_id DESC",
                        (scope,day))]
                frames = sum(run["frames"] for run in runs)
                state = "OBSERVED_FRAMES" if frames else "NO_OBSERVED_FRAMES" if runs else "UNKNOWN"
                latest_reason = runs[0].get("reason") if runs else None
                # Show only machine reason codes, not arbitrary stored error text.
                reason = latest_reason if isinstance(latest_reason,str) and latest_reason.isascii() and latest_reason.replace("_","").isalnum() and len(latest_reason)<=80 else None
                print(" ",day,"signals",count,"coverage",state,"frames",frames,
                      "reason",reason or "-")
        for day in dates:
            unmatched = sum(row["n"] for row in ledger.execute(
                "SELECT scope, COUNT(*) AS n FROM apex_signals WHERE session_date=? GROUP BY scope",
                (day,)) if row["scope"] not in scopes)
            if unmatched:
                print("UNMATCHED_CURRENT_ACCOUNT_SCOPE",day,"signals",unmatched)
    print("Scope inventory complete; no account identities disclosed.")


def main():
    report("Actual persisted Apex emissions (latest 30 dates)",
           state_path("data/apex-signals.sqlite3"),
           """SELECT session_date, count(*) FROM apex_signals
              GROUP BY session_date ORDER BY session_date DESC LIMIT 30""",
           ("session_date","signals"))

    try:
        scoped_recent_coverage()
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as exc:
        print("Scope or coverage inventory unavailable:", type(exc).__name__)

    canonical = os.getenv("STERLING_APEX_DB")
    legacy = os.getenv("STERLING_POINTGUARD_DB")
    if canonical is not None and legacy is not None and canonical != legacy:
        print("Historical research journal: CONFLICTING_CONFIGURATION")
        return
    journal = canonical if canonical is not None else legacy
    report("Historical research evidence ONLY (not live emissions)",
           journal or None,
           """WITH sessions AS (
                SELECT id, json_extract(config,'$.settings.session_date') AS day FROM runs
              ), frame_counts AS (
                SELECT run,count(*) AS n FROM frames GROUP BY run
              ), signal_counts AS (
                SELECT run,count(*) AS n FROM events
                WHERE json_extract(payload,'$.kind')='PAPER_SIGNAL' GROUP BY run
              )
              SELECT s.day,count(*),coalesce(sum(f.n),0),coalesce(sum(e.n),0)
              FROM sessions s LEFT JOIN frame_counts f ON f.run=s.id
              LEFT JOIN signal_counts e ON e.run=s.id
              GROUP BY s.day ORDER BY s.day DESC LIMIT 30""",
           ("session_date","research_runs","captured_frames","research_signals"))
    print("No records created, copied, replayed or promoted.")


if __name__ == "__main__":
    main()
