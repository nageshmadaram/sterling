"""To-do list with a full change history, per Sterling user.

Items are what is planned, running, done or deliberately left for later on a
piece of work. Both people (the To-do pane) and AI sessions
(``scripts/sterling_todo.py``) write here; every write records who made it.
Every change is appended to ``todo_events`` and never rewritten, so the history
pane can show exactly how a plan evolved. Archiving hides an item but keeps it
and its history.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from dataclasses import asdict, dataclass
from typing import Any, Literal, Optional

from app.services import db

Status = Literal["next", "in_progress", "done", "later"]
Actor = Literal["user", "ai"]
STATUSES: tuple[str, ...] = ("next", "in_progress", "done", "later")
ACTORS: tuple[str, ...] = ("user", "ai")
MAX_TITLE = 200
MAX_DETAILS = 4000
MAX_TOPIC = 60
MAX_ITEMS = 2000
EDITABLE = ("title", "details", "status", "topic", "position")

_lock = threading.Lock()
_ready = False


class TodoError(ValueError):
    """A request the store refuses (bad input, unknown item, list full)."""


@dataclass
class TodoItem:
    id: str
    title: str
    details: str
    status: str
    topic: str
    source: str
    position: float
    created_ms: int
    updated_ms: int
    done_ms: Optional[int]
    archived: bool


def _now_ms() -> int:
    return int(time.time() * 1000)


def _ensure() -> None:
    global _ready
    if _ready:
        return
    with db._conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS todo_items (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                title TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                topic TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL,
                position REAL NOT NULL,
                created_ms INTEGER NOT NULL,
                updated_ms INTEGER NOT NULL,
                done_ms INTEGER,
                archived INTEGER NOT NULL DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS todo_items_user ON todo_items(user_id, archived, position);
            CREATE TABLE IF NOT EXISTS todo_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                item_id TEXT NOT NULL,
                ts_ms INTEGER NOT NULL,
                actor TEXT NOT NULL,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                changes TEXT NOT NULL DEFAULT '{}'
            );
            CREATE INDEX IF NOT EXISTS todo_events_user ON todo_events(user_id, id);
            """
        )
    _ready = True


def _clean(field: str, value: Any) -> Any:
    if field == "title":
        text = " ".join(str(value or "").split())
        if not text:
            raise TodoError("Title is required.")
        if len(text) > MAX_TITLE:
            raise TodoError(f"Title is longer than {MAX_TITLE} characters.")
        return text
    if field == "details":
        text = str(value or "").strip()
        if len(text) > MAX_DETAILS:
            raise TodoError(f"Details are longer than {MAX_DETAILS} characters.")
        return text
    if field == "topic":
        text = " ".join(str(value or "").split())
        if len(text) > MAX_TOPIC:
            raise TodoError(f"Topic is longer than {MAX_TOPIC} characters.")
        return text
    if field == "status":
        if value not in STATUSES:
            raise TodoError(f"Status must be one of: {', '.join(STATUSES)}.")
        return value
    if field == "position":
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise TodoError("Position must be a number.") from None
        if number != number or abs(number) > 1e12:
            raise TodoError("Position is out of range.")
        return number
    raise TodoError(f"Unknown field {field}.")


def _row(r: Any) -> TodoItem:
    return TodoItem(id=r["id"], title=r["title"], details=r["details"], status=r["status"], topic=r["topic"],
                    source=r["source"], position=r["position"], created_ms=r["created_ms"],
                    updated_ms=r["updated_ms"], done_ms=r["done_ms"], archived=bool(r["archived"]))


def _event(c: Any, user_id: str, item_id: str, actor: str, kind: str, title: str, changes: dict) -> None:
    c.execute(
        "INSERT INTO todo_events (user_id, item_id, ts_ms, actor, kind, title, changes) VALUES (?,?,?,?,?,?,?)",
        (user_id, item_id, _now_ms(), actor, kind, title, json.dumps(changes, separators=(",", ":"))),
    )


def _actor(actor: str) -> str:
    if actor not in ACTORS:
        raise TodoError("Actor must be user or ai.")
    return actor


def list_items(user_id: str, include_archived: bool = False) -> list[TodoItem]:
    _ensure()
    with db._conn() as c:
        c.row_factory = sqlite3.Row
        rows = c.execute(
            "SELECT * FROM todo_items WHERE user_id=?" + ("" if include_archived else " AND archived=0")
            + " ORDER BY position, created_ms",
            (user_id,),
        ).fetchall()
    return [_row(r) for r in rows]


def _get(c: Any, user_id: str, item_id: str) -> TodoItem:
    r = c.execute("SELECT * FROM todo_items WHERE user_id=? AND id=?", (user_id, item_id)).fetchone()
    if r is None:
        raise TodoError("No such to-do item.")
    return _row(r)


def create(user_id: str, *, title: str, details: str = "", status: str = "next", topic: str = "",
           actor: str = "user") -> TodoItem:
    _ensure()
    actor = _actor(actor)
    values = {"title": _clean("title", title), "details": _clean("details", details),
              "status": _clean("status", status), "topic": _clean("topic", topic)}
    now = _now_ms()
    item_id = uuid.uuid4().hex[:12]
    with _lock, db._conn() as c:
        c.row_factory = sqlite3.Row
        count, top = c.execute(
            "SELECT COUNT(*), COALESCE(MAX(position), 0) FROM todo_items WHERE user_id=? AND archived=0", (user_id,)
        ).fetchone()
        if count >= MAX_ITEMS:
            raise TodoError(f"The list already has {MAX_ITEMS} items. Archive some first.")
        c.execute(
            "INSERT INTO todo_items (id, user_id, title, details, status, topic, source, position, created_ms,"
            " updated_ms, done_ms, archived) VALUES (?,?,?,?,?,?,?,?,?,?,?,0)",
            (item_id, user_id, values["title"], values["details"], values["status"], values["topic"], actor,
             float(top) + 1.0, now, now, now if values["status"] == "done" else None),
        )
        _event(c, user_id, item_id, actor, "created", values["title"], values)
        return _get(c, user_id, item_id)


def update(user_id: str, item_id: str, changes: dict[str, Any], *, actor: str = "user") -> TodoItem:
    _ensure()
    actor = _actor(actor)
    unknown = set(changes) - set(EDITABLE)
    if unknown:
        raise TodoError(f"Cannot change: {', '.join(sorted(unknown))}.")
    cleaned = {k: _clean(k, v) for k, v in changes.items()}
    with _lock, db._conn() as c:
        c.row_factory = sqlite3.Row
        before = _get(c, user_id, item_id)
        diff = {k: {"from": getattr(before, k), "to": v} for k, v in cleaned.items() if getattr(before, k) != v}
        if not diff:
            return before
        sets = {k: d["to"] for k, d in diff.items()}
        sets["updated_ms"] = _now_ms()
        if "status" in diff:
            sets["done_ms"] = sets["updated_ms"] if diff["status"]["to"] == "done" else None
        c.execute(
            "UPDATE todo_items SET " + ", ".join(f"{k}=?" for k in sets) + " WHERE user_id=? AND id=?",
            (*sets.values(), user_id, item_id),
        )
        # Reordering alone is noise in the history; anything else is recorded.
        if set(diff) != {"position"}:
            kind = "status" if set(diff) - {"position"} == {"status"} else "edited"
            _event(c, user_id, item_id, actor, kind, cleaned.get("title", before.title),
                   {k: v for k, v in diff.items() if k != "position"})
        return _get(c, user_id, item_id)


def set_archived(user_id: str, item_id: str, archived: bool, *, actor: str = "user") -> TodoItem:
    _ensure()
    actor = _actor(actor)
    with _lock, db._conn() as c:
        c.row_factory = sqlite3.Row
        before = _get(c, user_id, item_id)
        if before.archived == archived:
            return before
        c.execute("UPDATE todo_items SET archived=?, updated_ms=? WHERE user_id=? AND id=?",
                  (1 if archived else 0, _now_ms(), user_id, item_id))
        _event(c, user_id, item_id, actor, "archived" if archived else "restored", before.title, {})
        return _get(c, user_id, item_id)


def history(user_id: str, *, limit: int = 200, before_id: Optional[int] = None,
            item_id: Optional[str] = None) -> list[dict[str, Any]]:
    _ensure()
    limit = max(1, min(int(limit), 500))
    sql = "SELECT * FROM todo_events WHERE user_id=?"
    args: list[Any] = [user_id]
    if before_id:
        sql += " AND id<?"
        args.append(int(before_id))
    if item_id:
        sql += " AND item_id=?"
        args.append(item_id)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with db._conn() as c:
        c.row_factory = sqlite3.Row
        rows = c.execute(sql, args).fetchall()
    return [{"id": r["id"], "item_id": r["item_id"], "ts_ms": r["ts_ms"], "actor": r["actor"], "kind": r["kind"],
             "title": r["title"], "changes": json.loads(r["changes"] or "{}")} for r in rows]


def as_dict(item: TodoItem) -> dict[str, Any]:
    return asdict(item)
