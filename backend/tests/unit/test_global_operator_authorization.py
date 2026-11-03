"""Prevent non-administrators from reading or mutating deployment-global state."""
from __future__ import annotations

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute

from app.api.v1.endpoints import continuity, lanes
from app.core.auth import UserContext, require_admin


def _has_admin_guard(route: APIRoute) -> bool:
    stack = list(route.dependant.dependencies)
    while stack:
        dependency = stack.pop()
        if dependency.call is require_admin:
            return True
        stack.extend(dependency.dependencies)
    return False


@pytest.mark.parametrize(
    "route_path",
    [
        "/continuity/status",
        "/continuity/bindings",
        "/continuity/migration",
        "/continuity/checklist/{key}",
        "/continuity/certification",
        "/continuity/shadow",
        "/continuity/capital-permission",
    ],
)
def test_continuity_routes_require_admin(route_path):
    matches = [
        route for route in continuity.router.routes
        if isinstance(route, APIRoute) and route.path == route_path
    ]
    assert len(matches) == 1
    assert _has_admin_guard(matches[0])


@pytest.mark.parametrize(
    "route_path",
    [
        "/strategies/{strategy}/{mode}/evidence",
        "/positions",
        "/operator/doctor",
        "/operator/reconcile",
        "/operator/backup",
    ],
)
def test_global_lane_routes_require_admin(route_path):
    matches = [
        route for route in lanes.router.routes
        if isinstance(route, APIRoute) and route.path == route_path
    ]
    assert len(matches) == 1
    assert _has_admin_guard(matches[0])


def test_non_admin_cannot_release_safe_mode(monkeypatch):
    called = []

    def forbidden_safe_mode_path():
        called.append("safe_mode_path")
        raise AssertionError("should be denied before accessing safe mode")

    monkeypatch.setattr(lanes, "_safe_mode_path", forbidden_safe_mode_path)
    with pytest.raises(HTTPException) as blocked:
        lanes.operator_safe_mode(
            payload={"engage": False, "acknowledge": True, "reason": "attempt"},
            user=UserContext(user_id="tenant-user", role="user"),
        )
    assert blocked.value.status_code == 403
    assert called == []


def test_route_auth_coverage_still_includes_safe_mode_engagement():
    matches = [
        route for route in lanes.router.routes
        if isinstance(route, APIRoute) and route.path == "/operator/safe-mode"
    ]
    assert len(matches) == 1
    assert not _has_admin_guard(matches[0]), "Emergency engagement must remain available to authenticated users"
