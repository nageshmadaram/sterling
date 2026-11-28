"""Authenticated Sterling Apex paper control. No live execution endpoint."""
import sqlite3
from fastapi import APIRouter, Depends, HTTPException, Response
from app.core.auth import UserContext, require_admin
from app.services import apex_worker as worker

_paper_routes = APIRouter()


def owner(user):
    if user.view == "simulation":
        return user.owner_uid
    return user.user_id


@_paper_routes.get("/status")
async def status(response: Response, user: UserContext = Depends(require_admin)):
    response.headers['Cache-Control'] = 'no-store, private'
    return worker.status(owner(user))


@_paper_routes.get("/report")
async def report(response: Response, user: UserContext = Depends(require_admin)):
    response.headers['Cache-Control'] = 'no-store, private'
    try:
        return await worker.report(owner(user))
    except (sqlite3.Error, OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, detail="Apex recorded evidence is temporarily unavailable") from exc


@_paper_routes.post("/validation")
async def validation(user: UserContext = Depends(require_admin)):
    return await worker.validation(owner(user))


@_paper_routes.post("/start")
async def start(user: UserContext = Depends(require_admin)):
    try:
        return await worker.start(owner(user))
    except (ValueError, KeyError, TypeError, OSError) as e:
        raise HTTPException(409,detail="Apex configuration, account or feed is not ready") from e


@_paper_routes.post("/stop")
async def stop(user: UserContext = Depends(require_admin)):
    return await worker.stop(owner(user))


# Canonical API and compatibility alias share the same authenticated worker.
apex_router = APIRouter(prefix="/apex", tags=["apex"])
apex_router.include_router(_paper_routes)
router = APIRouter(prefix="/pointguard", tags=["apex"], include_in_schema=False)
router.include_router(_paper_routes)
