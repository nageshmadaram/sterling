"""To-do list API: plan, track and review work, with full change history.

People write through the To-do pane (actor "user"); AI sessions write through
``scripts/sterling_todo.py`` (actor "ai"). See app/services/todo_store.py.
"""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.core.auth import UserContext, get_current_user
from app.services import todo_store as store

router = APIRouter(prefix="/todo", tags=["todo"])

StatusField = Literal["next", "in_progress", "done", "later"]


class TodoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=store.MAX_TITLE)
    details: str = Field(default="", max_length=store.MAX_DETAILS)
    status: StatusField = "next"
    topic: str = Field(default="", max_length=store.MAX_TOPIC)


class TodoPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Optional[str] = Field(default=None, min_length=1, max_length=store.MAX_TITLE)
    details: Optional[str] = Field(default=None, max_length=store.MAX_DETAILS)
    status: Optional[StatusField] = None
    topic: Optional[str] = Field(default=None, max_length=store.MAX_TOPIC)
    position: Optional[float] = None
    archived: Optional[bool] = None


def _owner(user: UserContext) -> str:
    """The person, not the view: Simulation and Live share one to-do list."""
    uid = user.user_id
    return uid[4:] if uid.startswith("sim:") else uid


def _fail(exc: store.TodoError) -> HTTPException:
    message = str(exc)
    return HTTPException(404 if message.startswith("No such") else 422, message)


@router.get("")
async def list_todo(include_archived: bool = False, user: UserContext = Depends(get_current_user)):
    items = store.list_items(_owner(user), include_archived=include_archived)
    return {"items": [store.as_dict(i) for i in items],
            "topics": sorted({i.topic for i in items if i.topic and not i.archived}, key=str.lower)}


@router.post("", status_code=201)
async def create_todo(body: TodoCreate, user: UserContext = Depends(get_current_user)):
    try:
        return store.as_dict(store.create(_owner(user), title=body.title, details=body.details,
                                          status=body.status, topic=body.topic, actor="user"))
    except store.TodoError as exc:
        raise _fail(exc) from None


@router.patch("/{item_id}")
async def update_todo(item_id: str, body: TodoPatch, user: UserContext = Depends(get_current_user)):
    changes = body.model_dump(exclude_none=True)
    archived = changes.pop("archived", None)
    try:
        item = store.update(_owner(user), item_id, changes, actor="user") if changes else None
        if archived is not None:
            item = store.set_archived(_owner(user), item_id, archived, actor="user")
        if item is None:
            item = next((i for i in store.list_items(_owner(user), True) if i.id == item_id), None)
            if item is None:
                raise store.TodoError("No such to-do item.")
        return store.as_dict(item)
    except store.TodoError as exc:
        raise _fail(exc) from None


@router.get("/history")
async def todo_history(limit: int = Query(200, ge=1, le=500), before_id: Optional[int] = None,
                       item_id: Optional[str] = None, user: UserContext = Depends(get_current_user)):
    return {"events": store.history(_owner(user), limit=limit, before_id=before_id, item_id=item_id)}
