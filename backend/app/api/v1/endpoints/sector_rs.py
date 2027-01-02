"""Authenticated read-only Sector RS strategy API endpoints."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from app.core.auth import UserContext, get_current_user
from app.services import sector_rs_service as svc

router = APIRouter(prefix="/sector-rs", tags=["sector-rs"])
_NO_STORE = "no-store, private"


@router.get("/signals")
async def get_signals_feed(
    response: Response,
    account_id: Optional[str] = Query(None, max_length=128),
    session_date: Optional[str] = Query(None, max_length=16),
    scope: Literal["all", "picked", "live"] = Query("all"),
    force: bool = Query(False),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Multi-day historical + live Sector RS signal feed matching Nifty Regime."""
    response.headers["Cache-Control"] = _NO_STORE
    return svc.get_signals_feed(
        user_id=user.user_id,
        account_id=account_id,
        session_date=session_date,
        scope_filter=scope,
        force=force,
    )


class SectorRsConfigUpdate(BaseModel):
    clv_bull: float = Field(0.60, ge=0.50, le=0.95)
    clv_bear: float = Field(0.40, ge=0.05, le=0.50)
    min_body_ratio: float = Field(0.45, ge=0.15, le=0.90)
    top_sectors: int = Field(3, ge=1, le=10)
    per_sector_stocks: int = Field(3, ge=1, le=8)
    max_exhaustion_pct: float = Field(4.5, ge=1.0, le=15.0)
    max_stop_pct: float = Field(1.5, ge=0.3, le=5.0)
    min_effective_rr: float = Field(1.5, ge=1.0, le=5.0)
    max_concurrent_picks: int = Field(1, ge=1, le=3)
    allow_overlap_bank_fin: bool = False
    anchor_index: str = Field("NSE:NIFTY 50", min_length=4, max_length=64)
    sector_keys: list[str] = Field(..., min_length=1, max_length=20)
    sector_members: dict[str, list[str]] = Field(default_factory=dict)


@router.get("/snapshot")
async def get_snapshot(
    response: Response,
    account_id: str = Query(..., min_length=1, max_length=128),
    session_date: Optional[date] = Query(None),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Run Sector RS 6-stage evaluation for the requested regular NSE session."""
    response.headers["Cache-Control"] = _NO_STORE
    return await svc.evaluate_live_or_session(
        user_id=user.user_id,
        account_id=account_id,
        session_date=session_date,
    )


@router.get("/config")
async def get_config(
    response: Response,
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Return account-scoped Sector RS settings and all discovered NSE indices."""
    response.headers["Cache-Control"] = _NO_STORE
    _, catalog, selected, uni_key, uni_fp = await svc.acquire_account_context(user.user_id, account_id)
    cfg = svc.load_account_config(user.user_id, account_id)
    now = datetime.now(svc.IST)
    classification_doc, classification_issue = svc._load_sector_classification(uni_key, now)
    all_index_keys = [
        v["key"]
        for v in catalog.values()
        if v.get("kind") == "index" and v.get("exchange") == "NSE"
    ]
    resolved_members, mapping_source = svc.resolve_sector_members(
        catalog,
        selected,
        all_index_keys,
        cfg.get("sector_members") or {},
        classification_doc,
    )
    active_set = set(cfg.get("sector_keys") or [])
    manual_map = cfg.get("sector_members") or {}
    indices = []
    for v in catalog.values():
        if v.get("kind") != "index" or v.get("exchange") != "NSE":
            continue
        key = v["key"]
        manual_list = manual_map.get(key) or []
        resolved_list = resolved_members.get(key) or []
        if manual_list:
            row_source = "manual"
        elif resolved_list:
            row_source = "classification"
        else:
            row_source = "none"
        indices.append(
            {
                "key": key,
                "symbol": v["symbol"],
                "name": v["name"],
                "selected": key in selected,
                "enabled": key in active_set,
                "is_anchor": key == cfg.get("anchor_index"),
                "resolved_count": len(resolved_list),
                "manual_count": len(manual_list),
                "source": row_source,
            }
        )
    indices.sort(key=lambda row: (not row["enabled"], not row["is_anchor"], row["resolved_count"] == 0, row["key"]))
    cls_rows = classification_doc.get("rows") if isinstance(classification_doc, dict) else []
    return {
        "config": cfg,
        "available_indices": indices,
        "mapping_source": mapping_source,
        "classification_summary": {
            "source": str(classification_doc.get("source")) if isinstance(classification_doc, dict) else None,
            "total_rows": len(cls_rows) if isinstance(cls_rows, list) else 0,
            "known_at": classification_doc.get("known_at") if isinstance(classification_doc, dict) else None,
            "valid_until": classification_doc.get("valid_until") if isinstance(classification_doc, dict) else None,
            "issue": classification_issue,
        },
        "universe_fingerprint": uni_fp,
        "read_only": True,
        "live_execution": False,
    }


@router.put("/config")
async def put_config(
    response: Response,
    body: SectorRsConfigUpdate,
    account_id: str = Query(..., min_length=1, max_length=128),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Validate Sector RS rules and dynamic broker-catalog sector assignments."""
    response.headers["Cache-Control"] = _NO_STORE
    _, catalog, _, _, uni_fp = await svc.acquire_account_context(user.user_id, account_id)
    saved = svc.save_account_config(user.user_id, account_id, body.model_dump(), catalog)
    return {
        "config": saved,
        "universe_fingerprint": uni_fp,
        "saved_at": datetime.now(svc.IST).isoformat(),
        "live_execution": False,
    }


@router.get("/catalog-search")
async def catalog_search(
    response: Response,
    account_id: str = Query(..., min_length=1, max_length=128),
    q: str = Query("", max_length=64),
    kind: Optional[str] = Query(None, pattern="^(index|stock)$"),
    limit: int = Query(30, ge=1, le=100),
    user: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    """Search discovered live broker catalog equities or indices for sector assignment."""
    response.headers["Cache-Control"] = _NO_STORE
    _, catalog, selected, _, uni_fp = await svc.acquire_account_context(user.user_id, account_id)
    needle = q.strip().casefold()
    matches = []
    for item in catalog.values():
        if item.get("exchange") != "NSE":
            continue
        if kind and item.get("kind") != kind:
            continue
        if not kind and item.get("kind") not in ("index", "stock"):
            continue
        hay = f"{item['key']} {item['symbol']} {item['name']}".casefold()
        if needle and needle not in hay:
            continue
        matches.append(
            {
                "key": item["key"],
                "symbol": item["symbol"],
                "name": item["name"],
                "kind": item["kind"],
                "fno": bool(item.get("fno")),
                "selected": item["key"] in selected,
            }
        )
    matches.sort(key=lambda r: (not r["fno"], not r["selected"], r["symbol"]))
    return {
        "items": matches[:limit],
        "total_matches": len(matches),
        "universe_fingerprint": uni_fp,
    }
