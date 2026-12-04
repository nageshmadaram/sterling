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


def test_routes_share_handlers_and_legacy_is_hidden(monkeypatch):
    # FastAPI may represent nested routers lazily. Verify the public routing
    # and authorization contract rather than depending on app.routes internals.
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.auth import UserContext, get_current_user

    app = FastAPI()
    app.include_router(apex_router)
    app.include_router(router)
    methods = {"status":"get","report":"get","start":"post","stop":"post","validation":"post"}
    schema = app.openapi()["paths"]
    assert set(schema) == {"/apex/"+name for name in methods} | {"/apex/signals/status","/apex/signals/start","/apex/signals/stop","/apex/signals/history","/apex/signals/history/sessions","/apex/signals/history/recent","/apex/signals/settings","/apex/signals/adaptive-history"}
    assert set(schema["/apex/signals/settings"]) == {"get","post"}
    assert set(schema["/apex/signals/adaptive-history"]) == {"get"}
    assert not any(name.startswith("/pointguard/") for name in schema)
    for name, method in methods.items():
        assert set(schema["/apex/"+name]) == {method}

    calls = []
    def handler(name):
        def call(owner):
            calls.append((name,owner))
            return {"handler":name,"owner":owner}
        if name == "status":
            return call
        async def async_call(owner):
            return call(owner)
        return async_call

    for name in methods:
        monkeypatch.setattr(worker,name,handler(name))

    identity = UserContext(user_id="test-owner",role="user")
    app.dependency_overrides[get_current_user] = lambda: identity
    monkeypatch.setattr(worker,"has_active_worker",lambda uid: False)
    def unbound(uid):
        raise ValueError("foreign or absent declaration")
    monkeypatch.setattr(worker,"_read_config",unbound)
    with TestClient(app) as client:
        for prefix in ("/apex","/pointguard"):
            response = client.get(prefix+"/status")
            assert response.status_code == 200
            assert response.json()["start_blockers"] == ["OWNER_PROVISIONING_REQUIRED"]
            assert response.json()["account_scope"] is None
            assert response.headers["cache-control"] == "no-store, private"
            response = client.get(prefix+"/report")
            assert response.status_code == 200
            assert response.json()["recent_events"] == []
            for name in ("start","stop","validation"):
                response = client.post(prefix+"/"+name)
                assert response.status_code == 403
        assert calls == []

        def bound(uid):
            if uid != "test-owner":
                raise ValueError("foreign owner")
            return {"owner":uid}
        monkeypatch.setattr(worker,"_read_config",bound)
        for prefix in ("/apex","/pointguard"):
            for name, method in methods.items():
                response = client.request(method.upper(),prefix+"/"+name)
                assert response.status_code == 200
                assert response.json() == {"handler":name,"owner":"test-owner"}
        identity = UserContext(user_id="other-owner",role="user")
        assert client.get("/apex/status").json()["account_scope"] is None
        assert client.post("/apex/start").status_code == 403
        assert client.post("/pointguard/validation").status_code == 403
        assert client.post("/apex/stop").status_code == 403
        assert calls == [(name,"test-owner") for _ in range(2) for name in methods]
        calls.clear()

        identity = UserContext(user_id="test-owner",role="admin")
        for prefix in ("/apex","/pointguard"):
            for name, method in methods.items():
                response = client.request(method.upper(),prefix+"/"+name)
                assert response.status_code == 200
                assert response.json() == {"handler":name,"owner":"test-owner"}
                assert response.headers["cache-control"] == "no-store, private"
        assert calls == [(name,"test-owner") for _ in range(2) for name in methods]

        identity = UserContext(user_id="virtual-tenant",role="admin",
                               view="simulation",owner_uid="real-owner")
        for prefix in ("/apex","/pointguard"):
            for name, method in methods.items():
                response = client.request(method.upper(),prefix+"/"+name)
                assert response.status_code == 200
                assert response.json() == {"handler":name,"owner":"real-owner"}


def test_report_read_failure_is_redacted(monkeypatch):
    import sqlite3
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.auth import UserContext, get_current_user
    app = FastAPI()
    app.include_router(apex_router)
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="u",role="admin")
    async def fail(owner):
        raise sqlite3.OperationalError("private filesystem path")
    monkeypatch.setattr(worker,"report",fail)
    with TestClient(app) as client:
        response=client.get("/apex/report")
        assert response.status_code==503
        assert response.json()=={"detail":"Apex recorded evidence is temporarily unavailable"}
        assert response.headers["cache-control"]=="no-store, private"


def test_start_rejection_exposes_only_reviewed_messages(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.auth import UserContext, get_current_user
    app=FastAPI()
    app.include_router(apex_router)
    app.dependency_overrides[get_current_user]=lambda:UserContext(user_id="u",role="admin")
    messages=["Apex allows one paper run per account per session","private filesystem path"]
    async def fail(owner):
        raise ValueError(messages.pop(0))
    monkeypatch.setattr(worker,"start",fail)
    with TestClient(app) as client:
        response=client.post("/apex/start",json={})
        assert response.status_code==409
        assert response.json()["detail"]=="A paper run already exists for this account and session."
        response=client.post("/apex/start",json={})
        assert response.status_code==409
        assert response.json()["detail"]=="Apex configuration, account or feed is not ready"


@pytest.mark.parametrize("name,method,detail", [
    ("status","GET","Apex worker status is temporarily unavailable"),
    ("start","POST","Apex journal is temporarily unavailable"),
    ("stop","POST","Apex finalization status is temporarily unavailable; refresh before retrying"),
    ("validation","POST","Apex research validation is temporarily unavailable"),
])
def test_operational_failure_is_redacted_and_noncacheable(monkeypatch,name,method,detail):
    import sqlite3
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.auth import UserContext, get_current_user
    app = FastAPI()
    app.include_router(apex_router)
    app.include_router(router)
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="u",role="admin")
    def fail(owner):
        raise sqlite3.OperationalError("private filesystem path")
    async def afail(owner):
        fail(owner)
    monkeypatch.setattr(worker,name,fail if name=="status" else afail)
    with TestClient(app) as client:
        for prefix in ("/apex","/pointguard"):
            response = client.request(method,prefix+"/"+name)
            assert response.status_code==503
            assert response.json()=={"detail":detail}
            assert response.headers["cache-control"]=="no-store, private"


def test_adaptive_history_routes_are_authenticated_read_only_and_private(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.core.auth import UserContext,get_current_user
    from app.services import apex_signals
    app=FastAPI()
    app.include_router(apex_router)
    app.include_router(router)
    calls=[]
    def read(owner,day,limit,offset):
        calls.append((owner,day.isoformat(),limit,offset))
        return {"signals":[],"total":0,"execution":"NOT_MODELED"}
    monkeypatch.setattr(apex_signals,"adaptive_history",read)
    app.dependency_overrides[get_current_user]=lambda:UserContext(user_id="u",role="user")
    with TestClient(app) as client:
        for prefix in ("/apex","/pointguard"):
            path=prefix+"/signals/adaptive-history"
            response=client.get(path,params={"session_date":"2026-12-04","limit":10,"offset":2})
            assert response.status_code==200
            assert response.headers["cache-control"]=="no-store, private"
            assert response.json()["execution"]=="NOT_MODELED"
            assert client.post(path).status_code==405
            assert client.get(path,params={"limit":101}).status_code==422
    assert calls==[("u","2026-12-04",10,2)]*2
