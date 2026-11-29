"""Authenticated Sterling Apex paper control. No live execution endpoint."""
import sqlite3
from fastapi import APIRouter, Depends, HTTPException, Response
from app.core.auth import UserContext, require_admin
from app.services import apex_worker as worker

_paper_routes = APIRouter()
_PRIVATE = {"Cache-Control":"no-store, private"}
_STORAGE_FAILURES = (sqlite3.Error, OSError, ValueError, KeyError, TypeError, ArithmeticError)


def owner(user):
    if user.view == "simulation":
        return user.owner_uid
    return user.user_id


@_paper_routes.get("/status")
async def status(response: Response, user: UserContext = Depends(require_admin)):
    response.headers['Cache-Control'] = 'no-store, private'
    try:
        return worker.status(owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex worker status is temporarily unavailable", headers=_PRIVATE) from exc


@_paper_routes.get("/report")
async def report(response: Response, user: UserContext = Depends(require_admin)):
    response.headers['Cache-Control'] = 'no-store, private'
    try:
        return await worker.report(owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex recorded evidence is temporarily unavailable",
                            headers={"Cache-Control":"no-store, private"}) from exc


@_paper_routes.post("/validation")
async def validation(response: Response, user: UserContext = Depends(require_admin)):
    response.headers.update(_PRIVATE)
    try:
        return await worker.validation(owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex research validation is temporarily unavailable", headers=_PRIVATE) from exc


@_paper_routes.post("/start")
async def start(response: Response, user: UserContext = Depends(require_admin)):
    response.headers.update(_PRIVATE)
    try:
        return await worker.start(owner(user))
    except sqlite3.Error as exc:
        raise HTTPException(503, detail="Apex journal is temporarily unavailable", headers=_PRIVATE) from exc
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError, AttributeError) as e:
        # Only fixed, reviewed messages are public. Never expose raw config
        # values, broker responses, paths or exception internals.
        reasons = {
            "Apex validation is still running":"Research validation is still running.",
            "Apex already running":"A paper worker is already running.",
            "Apex live discovery requires continuous market session":"Wait for the continuous market session.",
            "Interrupted Apex run requires operator reconciliation before restart":"An interrupted paper run requires operator reconciliation.",
            "Unresolved Apex exposure requires operator reconciliation":"Unresolved paper exposure requires operator reconciliation.",
            "Previous Apex run requires operator reconciliation":"The previous paper run requires operator reconciliation.",
            "Apex allows one paper run per account per session":"A paper run already exists for this account and session.",
            "instrument universe is not current for this session":"The instrument universe is out of date.",
            "Apex active account changed before capture start":"The active broker account changed before capture started.",
        }
        detail = reasons.get(str(e),"Apex configuration, account or feed is not ready") if isinstance(e,ValueError) else "Apex configuration, account or feed is not ready"
        raise HTTPException(409,detail=detail,headers={"Cache-Control":"no-store, private"}) from e


@_paper_routes.post("/stop")
async def stop(response: Response, user: UserContext = Depends(require_admin)):
    response.headers.update(_PRIVATE)
    try:
        return await worker.stop(owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex finalization status is temporarily unavailable; refresh before retrying", headers=_PRIVATE) from exc


# Canonical API and compatibility alias share the same authenticated worker.
apex_router = APIRouter(prefix="/apex", tags=["apex"])
apex_router.include_router(_paper_routes)
router = APIRouter(prefix="/pointguard", tags=["apex"], include_in_schema=False)
router.include_router(_paper_routes)
