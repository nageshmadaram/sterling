#!/usr/bin/env python3
"""Add and update Sterling to-do items from an AI session or a terminal.

Items written here show in KITE > To-do marked "AI", with full history. Use it
before and during implementation: add the plan, move items as they run and
finish, and leave follow-ups as "later".

  scripts/sterling_todo.py add "Title" [--details TEXT] [--topic TOPIC] [--status next|in_progress|done|later]
  scripts/sterling_todo.py set ID [--status S] [--title T] [--details D] [--topic T]
  scripts/sterling_todo.py archive ID | restore ID
  scripts/sterling_todo.py list [--topic TOPIC] [--status S] [--all] [--json]
  scripts/sterling_todo.py history [--limit N] [--json]

Common: --user USER_ID (default: the operator account), --as user|ai (default ai).
Run with the backend runtime python so it writes the live database:
  ~/.local/share/sterling/runtimes/<runtime>/bin/python scripts/sterling_todo.py ...
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)


def _open():
    from app.core.runtime_env import load_sterling_env
    load_sterling_env()
    from app.services import db
    if not db.init():
        sys.exit("Sterling database is unavailable.")
    from app.services import todo_store
    return todo_store


def _default_user() -> str:
    from app.core.auth import DEFAULT_USER_ID
    return DEFAULT_USER_ID


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--user", default=None, help="Sterling user id (default: operator)")
    ap.add_argument("--as", dest="actor", choices=("ai", "user"), default="ai")
    sub = ap.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add")
    add.add_argument("title")
    add.add_argument("--details", default="")
    add.add_argument("--topic", default="")
    add.add_argument("--status", default="next", choices=("next", "in_progress", "done", "later"))
    st = sub.add_parser("set")
    st.add_argument("id")
    for flag in ("--title", "--details", "--topic"):
        st.add_argument(flag)
    st.add_argument("--status", choices=("next", "in_progress", "done", "later"))
    for name in ("archive", "restore"):
        sub.add_parser(name).add_argument("id")
    ls = sub.add_parser("list")
    ls.add_argument("--topic")
    ls.add_argument("--status")
    ls.add_argument("--all", action="store_true", help="include archived")
    ls.add_argument("--json", action="store_true")
    hi = sub.add_parser("history")
    hi.add_argument("--limit", type=int, default=50)
    hi.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    store = _open()
    user = args.user or _default_user()
    try:
        if args.cmd == "add":
            item = store.create(user, title=args.title, details=args.details, topic=args.topic,
                                status=args.status, actor=args.actor)
            print(f"{item.id}  [{item.status}]  {item.title}")
        elif args.cmd == "set":
            changes = {k: v for k, v in (("title", args.title), ("details", args.details), ("topic", args.topic),
                                         ("status", args.status)) if v is not None}
            item = store.update(user, args.id, changes, actor=args.actor)
            print(f"{item.id}  [{item.status}]  {item.title}")
        elif args.cmd in ("archive", "restore"):
            item = store.set_archived(user, args.id, args.cmd == "archive", actor=args.actor)
            print(f"{item.id}  {'archived' if item.archived else 'restored'}  {item.title}")
        elif args.cmd == "list":
            items = [i for i in store.list_items(user, include_archived=args.all)
                     if (not args.topic or i.topic == args.topic) and (not args.status or i.status == args.status)]
            if args.json:
                print(json.dumps([store.as_dict(i) for i in items], indent=1))
            for i in items if not args.json else []:
                print(f"{i.id}  [{i.status:<11}] {('(' + i.topic + ') ') if i.topic else ''}{i.title}")
        elif args.cmd == "history":
            events = store.history(user, limit=args.limit)
            if args.json:
                print(json.dumps(events, indent=1))
            for e in events if not args.json else []:
                when = datetime.fromtimestamp(e["ts_ms"] / 1000).strftime("%Y-%m-%d %H:%M")
                print(f"{when}  {e['actor']:<4} {e['kind']:<8} {e['title']}")
    except store.TodoError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
