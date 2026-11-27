"""Apex naming migration must preserve one authenticated paper worker."""
import pytest

from app.api.v1.endpoints.apex import apex_router, router
from app.services import apex_worker as worker


@pytest.mark.parametrize("suffix", ["CONFIG", "DB"])
def test_apex_env_compatibility(monkeypatch, suffix):
    canonical = f"STERLING_APEX_{suffix}"
    legacy = f"STERLING_POINTGUARD_{suffix}"
    monkeypatch.delenv(canonical, raising=False)
    monkeypatch.delenv(legacy, raising=False)
    assert worker._apex_env(suffix) is None
    monkeypatch.setenv(legacy, "/existing/path")
    assert worker._apex_env(suffix) == "/existing/path"
    monkeypatch.setenv(canonical, "/existing/path")
    assert worker._apex_env(suffix) == "/existing/path"
    monkeypatch.setenv(canonical, "/different/path")
    with pytest.raises(ValueError, match="Conflicting Apex"):
        worker._apex_env(suffix)
    monkeypatch.delenv(legacy)
    assert worker._apex_env(suffix) == "/different/path"


def test_routes_share_handlers_and_legacy_is_hidden():
    canonical = {r.path.removeprefix("/apex"): r for r in apex_router.routes}
    legacy = {r.path.removeprefix("/pointguard"): r for r in router.routes}
    assert set(canonical) == set(legacy) == {"/status", "/report", "/start", "/stop", "/validation"}
    for path, route in canonical.items():
        alias = legacy[path]
        assert route.endpoint is alias.endpoint
        assert route.methods == alias.methods
        assert route.include_in_schema
        assert not alias.include_in_schema
        assert route.dependant.dependencies
        assert [d.call for d in route.dependant.dependencies] == [d.call for d in alias.dependant.dependencies]
