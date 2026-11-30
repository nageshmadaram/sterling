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


def main():
    report("Actual persisted Apex emissions (latest 30 dates)",
           state_path("data/apex-signals.sqlite3"),
           """SELECT session_date, count(*) FROM apex_signals
              GROUP BY session_date ORDER BY session_date DESC LIMIT 30""",
           ("session_date","signals"))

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
