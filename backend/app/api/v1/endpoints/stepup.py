"""Authenticated read-only StepUp ladder signal endpoints. No order execution."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Response

from app.core.auth import UserContext, get_current_user
from app.engines.stepup import (
    EQUITY_STOP_BANDS,
    INDEX_STOP_DISTANCES,
    STEPUP_UNIVERSE_42,
    V4_FACTORS,
)
from app.services import stepup_signals

router = APIRouter(prefix="/stepup", tags=["stepup"])


@router.get("/signals")
async def get_stepup_signals(
    response: Response,
    user: UserContext = Depends(get_current_user),
    account_id: Optional[str] = Query(None, max_length=128),
    refresh: bool = Query(False),
    history_date: Optional[str] = Query(None, max_length=10),
) -> dict[str, Any]:
    """Return StepUp V4 BUY/SELL signal tables computed from active Kite session data."""
    response.headers["Cache-Control"] = "no-store, private"
    if history_date is not None:
        return await stepup_signals.get_history(user, history_date, account_id=account_id)
    return await stepup_signals.get_signals(user, account_id=account_id, refresh=refresh)


@router.get("/contract")
async def get_stepup_contract(
    response: Response,
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Return read-only StepUp V4 mathematical ladder and stop-distance specification."""
    response.headers["Cache-Control"] = "no-store, private"
    return {
        "strategy": "stepup",
        "version": "v4",
        "live_execution": False,
        "universe": list(STEPUP_UNIVERSE_42),
        "factors": {
            kind: {str(k): str(v) for k, v in table.items()}
            for kind, table in V4_FACTORS.items()
        },
        "index_stop_distances": {k: str(v) for k, v in INDEX_STOP_DISTANCES.items()},
        "equity_stop_bands": [
            {"max_entry": "Infinity" if str(cap) == "Infinity" else str(cap), "distance": str(dist)}
            for cap, dist in EQUITY_STOP_BANDS
        ],
    }
