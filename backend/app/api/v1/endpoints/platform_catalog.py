"""Authenticated, feature-scoped read-only platform migration inventory."""
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from typing import Literal

from app.core.auth import UserContext, get_current_user
from app.core.feature_access import require_feature
from app.services.platform_catalog import surface_snapshot

router = APIRouter(tags=["platform-discovery"])


class SurfaceInfo(BaseModel):
    key: str
    path: str
    label: str
    kind: Literal["api", "ui"]
    state: Literal["existing_partial", "planned"]
    detail: str


class PlatformCatalogResponse(BaseModel):
    contract_version: str
    catalog_authorizes_execution: Literal[False]
    catalog_mounts_planned_routes: Literal[False]
    surfaces: list[SurfaceInfo]


@router.get("/platform/surfaces", response_model=PlatformCatalogResponse)
def get_platform_surfaces(
    response: Response,
    user: UserContext = Depends(get_current_user),
) -> PlatformCatalogResponse:
    # Enforce the same Kite grant even when the router is mounted in isolation.
    # /api/v1/* is also guarded by the application's feature-access middleware.
    require_feature(user, "kite")
    response.headers["Cache-Control"] = "no-store, private"
    return PlatformCatalogResponse(
        contract_version="0.1.0",
        catalog_authorizes_execution=False,
        catalog_mounts_planned_routes=False,
        surfaces=[SurfaceInfo(**row) for row in surface_snapshot()],
    )
