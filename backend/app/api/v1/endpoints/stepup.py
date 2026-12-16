"""Authenticated StepUp signals and universe preferences. No order execution."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field

from app.core.auth import UserContext, get_current_user
from app.engines.stepup import (
    EQUITY_STOP_BANDS,
    INDEX_STOP_DISTANCES,
    STEPUP_UNIVERSE_42,
)
from app.engines.stepup.php_directional import DEFAULT_PROFILE, PROFILES, create_php_engine
from app.engines.stepup.hybrid_exit import POLICY, EXIT_GEOMETRY, EXIT_GEOMETRIES, QUALIFICATION
from app.services import stepup_signals, stepup_paper_history, strategy_universe_config, stepup_dynamic_scan, stepup_unified_history, stepup_next_observed_history

router = APIRouter(prefix="/stepup", tags=["stepup"])


@router.get("/signals")
async def get_stepup_signals(
    response: Response,
    user: UserContext = Depends(get_current_user),
    account_id: Optional[str] = Query(None, max_length=128),
    refresh: bool = Query(False),
    history_date: Optional[str] = Query(None, max_length=10),
    minute_only: bool = Query(False),
) -> dict[str, Any]:
    """Return StepUp V4 BUY/SELL signal tables computed from active Kite session data."""
    response.headers["Cache-Control"] = "no-store, private"
    if history_date is not None:
        if minute_only or refresh:
            return await stepup_signals.get_history(user, history_date, account_id=account_id, minute_only=minute_only, refresh=refresh)
        return await stepup_signals.get_history(user, history_date, account_id=account_id)
    return await stepup_signals.get_signals(user, account_id=account_id, refresh=refresh)


@router.get("/contract")
async def get_stepup_contract(
    response: Response,
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Return the actual PHP reconstruction profile and candidate hybrid exit policy."""
    response.headers["Cache-Control"] = "no-store, private"
    return {
        "strategy": "stepup",
        "version": "php-reconstruction",
        "profile": DEFAULT_PROFILE,
        "publisher_parity_verified": False,
        "stop_band_source": "observed_transition_price",
        "inclusive_stop": create_php_engine().inclusive_stop,
        "inclusive_target": create_php_engine().inclusive_target,
        "hybrid_exit": {"policy": POLICY, "geometry": EXIT_GEOMETRY,
                        "qualification": QUALIFICATION, "entry_policy": "unchanged_php",
                        "factors": {kind: {str(k): str(v) for k,v in table.items()}
                                    for kind,table in EXIT_GEOMETRIES[EXIT_GEOMETRY].items()}},
        "live_execution": False,
        "universe": list(STEPUP_UNIVERSE_42),
        "factors": {
            kind: {str(k): str(v) for k, v in table.items()}
            for kind, table in PROFILES[DEFAULT_PROFILE].items()
        },
        "index_stop_distances": {k: str(v) for k, v in INDEX_STOP_DISTANCES.items()},
        "equity_stop_band_price": "observed_transition_price",
        "equity_stop_bands": [
            {"max_entry": "Infinity" if str(cap) == "Infinity" else str(cap), "distance": str(dist)}
            for cap, dist in EQUITY_STOP_BANDS
        ],
    }

@router.get("/paper-history")
async def get_stepup_paper_history(
    response: Response,
    session_date: str = Query(..., min_length=10, max_length=10),
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, private"
    return await stepup_paper_history.get_history(user,session_date,account_id)


class UniverseUpdate(BaseModel):
    config: dict[str, Any]
    expected_revision: str = Field(min_length=64, max_length=64)


@router.get("/universe")
async def get_stepup_universe(
    response: Response,
    account_id: str = Query(..., min_length=1, max_length=128),
    search: str = Query("", max_length=200),
    segment: str = Query("", max_length=8),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, private"
    return await strategy_universe_config.get_universe(
        user, account_id, search=search, segment=segment, offset=offset, limit=limit)


@router.put("/universe")
async def put_stepup_universe(
    update: UniverseUpdate,
    response: Response,
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, private"
    return await strategy_universe_config.save_universe(
        user, account_id, update.config, update.expected_revision)


@router.get("/dynamic-scan")
async def get_dynamic_stepup_scan(
    response: Response,
    mode: str = Query("unified", pattern="^(market|sector|unified)$"),
    source: str = Query("experimental", pattern="^(experimental|original)$"),
    snapshot_only: bool = Query(False),
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, private"
    if snapshot_only and mode=="unified" and source=="original":
        return stepup_dynamic_scan.read_unified_snapshot(user, account_id)
    return await stepup_dynamic_scan.scan(user, account_id, mode=mode, source=source)


@router.put("/classification")
async def put_stepup_classification(
    document: dict[str, Any],
    response: Response,
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, private"
    return await strategy_universe_config.save_classification(user, account_id, document)


class ClassificationURL(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


@router.post("/classification-url")
async def load_stepup_classification_url(
    body: ClassificationURL,
    response: Response,
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Preview a public classification JSON; never writes configuration."""
    response.headers["Cache-Control"] = "no-store, private"
    return await strategy_universe_config.preview_classification_url(user, account_id, body.url)


@router.get("/unified-history")
async def get_unified_history(
    response: Response,
    session_date: str = Query(..., min_length=10, max_length=10),
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, private"
    return await stepup_unified_history.get_history(user, session_date, account_id)


@router.get("/next-observed-history")
async def get_next_observed_history(
    response: Response,
    session_date: str = Query(..., min_length=10, max_length=10),
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, private"
    return await stepup_next_observed_history.get_history(user,session_date,account_id)


@router.get("/next-observed-history-range")
async def get_next_observed_history_range(
    response: Response,
    from_date: str = Query(..., min_length=10, max_length=10),
    to_date: str = Query(..., min_length=10, max_length=10),
    account_id: str = Query(..., min_length=1, max_length=128),
    offset: int = Query(0, ge=0, le=89),
    mode: str = Query("unified", pattern="^(unified|sectoral)$"),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, private"
    return await stepup_next_observed_history.get_range(user,from_date,to_date,account_id,offset,mode)


@router.get("/next-legacy-records")
async def get_next_legacy_records(
    response: Response,
    session_date: str = Query(..., min_length=10, max_length=10),
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, private"
    return await stepup_next_observed_history.get_legacy_records(user,session_date,account_id)


@router.get("/next-runtime-status")
async def get_next_runtime_status(
    response: Response,
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store, private"
    return stepup_dynamic_scan.runtime_status(user,account_id)


class DynamicMinuteRecovery(BaseModel):
    retry_failed: bool = False


@router.get("/dynamic-minute-history")
async def get_dynamic_minute_history(
    response: Response,
    session_date: str = Query(..., min_length=10, max_length=10),
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Passive read of retrospective current-universe research only."""
    from app.services import stepup_dynamic_minute_history as history
    response.headers["Cache-Control"] = "no-store, private"
    return await history.get(user,session_date,account_id)


@router.post("/dynamic-minute-history/recover")
async def recover_dynamic_minute_history(
    body: DynamicMinuteRecovery,
    response: Response,
    session_date: str = Query(..., min_length=10, max_length=10),
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Explicit bounded historical broker request; never orders or live scans."""
    from app.services import stepup_dynamic_minute_history as history
    response.headers["Cache-Control"] = "no-store, private"
    return await history.recover(user,session_date,account_id,retry_failed=body.retry_failed)
