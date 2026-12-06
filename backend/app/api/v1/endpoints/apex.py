"""Authenticated Sterling Apex paper control. No live execution endpoint."""
import asyncio
import sqlite3
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, StrictBool, StrictInt, StrictStr
from app.core.auth import UserContext, get_current_user
from app.services import apex_worker as worker, apex_signals

_paper_routes = APIRouter()
_PRIVATE = {"Cache-Control":"no-store, private"}
_STORAGE_FAILURES = (sqlite3.Error, OSError, ValueError, KeyError, TypeError, ArithmeticError)


def owner(user):
    if user.view == "simulation":
        return user.owner_uid
    return user.user_id


def _has_access(user):
    # Administrator policy is retained for existing operator workflows.
    # Standard users can operate only a server-declared experiment owned by
    # their authenticated identity, or finalize their own existing worker.
    if user.role == "admin":
        return True
    uid = owner(user)
    if not uid:
        return False
    if worker.has_active_worker(uid):
        return True
    try:
        worker._read_config(uid)
        return True
    except (OSError, ValueError, TypeError, KeyError):
        return False


def _require_access(user):
    if not _has_access(user):
        raise HTTPException(403, detail="Apex paper access requires an owner-bound server configuration", headers=_PRIVATE)


@_paper_routes.get("/status")
async def status(response: Response, user: UserContext = Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store, private'
    if not _has_access(user):
        # Missing and foreign declarations are indistinguishable. Do not
        # expose another tenant's configuration, broker or journal readiness.
        return {"phase":"IDLE","mode":"PAPER","live_execution":False,
                "configured":False,"runtime":None,"capture":None,"run":None,
                "account_scope":None,"start_blockers":["OWNER_PROVISIONING_REQUIRED"]}
    try:
        return worker.status(owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex worker status is temporarily unavailable", headers=_PRIVATE) from exc


@_paper_routes.get("/report")
async def report(response: Response, user: UserContext = Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store, private'
    if not _has_access(user):
        return {"recent_events":[],"recorded_frames":None,"account_scope":None,
                "history_state":"OWNER_PROVISIONING_REQUIRED"}
    try:
        return await worker.report(owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex recorded evidence is temporarily unavailable",
                            headers={"Cache-Control":"no-store, private"}) from exc


@_paper_routes.post("/validation")
async def validation(response: Response, user: UserContext = Depends(get_current_user),
                account_scope: str | None = Query(None, min_length=1, max_length=128)):
    response.headers.update(_PRIVATE)
    _require_access(user)
    try:
        return await worker.validation(owner(user), expected_scope=account_scope) if account_scope is not None else await worker.validation(owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex research validation is temporarily unavailable", headers=_PRIVATE) from exc


@_paper_routes.post("/start")
async def start(response: Response, user: UserContext = Depends(get_current_user),
                account_scope: str | None = Query(None, min_length=1, max_length=128)):
    response.headers.update(_PRIVATE)
    _require_access(user)
    try:
        return await worker.start(owner(user), expected_scope=account_scope) if account_scope is not None else await worker.start(owner(user))
    except sqlite3.Error as exc:
        raise HTTPException(503, detail="Apex journal is temporarily unavailable", headers=_PRIVATE) from exc
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError, AttributeError) as e:
        # Only fixed, reviewed messages are public. Never expose raw config
        # values, broker responses, paths or exception internals.
        reasons = {
            "Apex paper account changed":"The selected paper account changed. Refresh before retrying.",
            "Pause the quote-only scanner before paper start":"Pause the quote-only scanner for the session before starting paper execution.",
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
async def stop(response: Response, user: UserContext = Depends(get_current_user),
                account_scope: str | None = Query(None, min_length=1, max_length=128)):
    response.headers.update(_PRIVATE)
    _require_access(user)
    try:
        return await worker.stop(owner(user), expected_scope=account_scope) if account_scope is not None else await worker.stop(owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex finalization status is temporarily unavailable; refresh before retrying", headers=_PRIVATE) from exc


# Quote-only scanner is independent of paper authorization and declarations.
class SignalPreferences(BaseModel):
    account_scope: StrictStr
    enabled: StrictBool
    minimum: StrictInt


@_paper_routes.get("/signals/settings")
async def signal_settings(response: Response, user: UserContext = Depends(get_current_user)):
    response.headers.update(_PRIVATE)
    try:
        return await asyncio.to_thread(apex_signals.settings, owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503,detail="Apex settings unavailable",headers=_PRIVATE) from exc


@_paper_routes.post("/signals/settings")
async def save_signal_settings(body: SignalPreferences, response: Response, user: UserContext = Depends(get_current_user)):
    response.headers.update(_PRIVATE)
    if not 1 <= body.minimum <= 2147483647:
        raise HTTPException(422,detail="Minimum lot quantity must be a positive integer",headers=_PRIVATE)
    try:
        return await apex_signals.update_settings(owner(user),body.account_scope,body.enabled,body.minimum)
    except ValueError as exc:
        raise HTTPException(409,detail="Apex account or settings changed; reload before retrying",headers=_PRIVATE) from exc
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503,detail="Apex settings unavailable",headers=_PRIVATE) from exc


@_paper_routes.get("/signals/status")
async def signals_status(response: Response, user: UserContext = Depends(get_current_user)):
    response.headers.update(_PRIVATE)
    return await apex_signals.status_with_automation_authority(owner(user))


@_paper_routes.post("/signals/start")
async def signals_start(response: Response, user: UserContext = Depends(get_current_user)):
    response.headers.update(_PRIVATE)
    try:
        return await apex_signals.start(owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex scanner state is temporarily unavailable", headers=_PRIVATE) from exc


@_paper_routes.post("/signals/stop")
async def signals_stop(response: Response, user: UserContext = Depends(get_current_user)):
    response.headers.update(_PRIVATE)
    try:
        return await apex_signals.stop(owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex scanner state is temporarily unavailable", headers=_PRIVATE) from exc


@_paper_routes.get("/signals/history/sessions")
async def signal_history_sessions(response: Response, user: UserContext = Depends(get_current_user)):
    response.headers.update(_PRIVATE)
    try:
        return await asyncio.to_thread(apex_signals.history_sessions, owner(user))
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex session history is temporarily unavailable", headers=_PRIVATE) from exc


@_paper_routes.get("/signals/history/recent")
async def signal_recent_history(response: Response,
                                limit: int = Query(100, ge=1, le=100),
                                offset: int = Query(0, ge=0),
                                user: UserContext = Depends(get_current_user)):
    response.headers.update(_PRIVATE)
    try:
        return await asyncio.to_thread(apex_signals.recent_history, owner(user), limit, offset)
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex recent history is temporarily unavailable", headers=_PRIVATE) from exc


@_paper_routes.get("/signals/adaptive-history")
async def adaptive_signal_history(response: Response, session_date: date | None = None,
                                  limit: int = Query(100,ge=1,le=100),
                                  offset: int = Query(0,ge=0),
                                  user: UserContext = Depends(get_current_user)):
    response.headers.update(_PRIVATE)
    try:
        return await asyncio.to_thread(apex_signals.adaptive_history,owner(user),session_date,limit,offset)
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503,detail="Apex adaptive history unavailable",headers=_PRIVATE) from exc


@_paper_routes.get("/signals/history")
async def signals_history(response: Response, session_date: date | None = None,
                          limit: int = Query(100, ge=1, le=100),
                          offset: int = Query(0, ge=0),
                          user: UserContext = Depends(get_current_user)):
    response.headers.update(_PRIVATE)
    try:
        return await asyncio.to_thread(apex_signals.history, owner(user), session_date, limit, offset)
    except _STORAGE_FAILURES as exc:
        raise HTTPException(503, detail="Apex signal history is temporarily unavailable", headers=_PRIVATE) from exc


# Canonical API and compatibility alias share the same authenticated worker.
apex_router = APIRouter(prefix="/apex", tags=["apex"])
apex_router.include_router(_paper_routes)
router = APIRouter(prefix="/pointguard", tags=["apex"], include_in_schema=False)
router.include_router(_paper_routes)
