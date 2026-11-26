"""Authenticated PointGuard paper control. No live execution endpoint."""
from fastapi import APIRouter, Depends, HTTPException
from app.core.auth import UserContext, require_admin
from app.services import pointguard_worker as worker

router = APIRouter(prefix="/pointguard",tags=["pointguard"])


def owner(user):
    if user.view == "simulation":
        return user.owner_uid
    return user.user_id


@router.get("/status")
async def status(user: UserContext = Depends(require_admin)):
    return worker.status(owner(user))


@router.get("/report")
async def report(user: UserContext = Depends(require_admin)):
    return await worker.report(owner(user))


@router.post("/start")
async def start(user: UserContext = Depends(require_admin)):
    try:
        return await worker.start(owner(user))
    except (ValueError, KeyError, TypeError, OSError) as e:
        raise HTTPException(409,detail="PointGuard configuration, account or feed is not ready") from e


@router.post("/stop")
async def stop(user: UserContext = Depends(require_admin)):
    return await worker.stop(owner(user))
