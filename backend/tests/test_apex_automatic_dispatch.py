from datetime import datetime
from decimal import Decimal as D
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo
import pytest

from app.core.release_scope import may_originate
from app.engines.apex.execution_admission import EntryLimits
from app.services import apex_automatic_dispatch as dispatch
from app.services import apex_dispatch_policy as config
from app.services.apex_execution_coordinator import ManagementPolicy
from tests.test_apex_live_adaptive import fixture_engine, tick_pair

IST=ZoneInfo("Asia/Kolkata")
POLICY=config.DispatchPolicy("user","account",
    EntryLimits(D("250"),D("2500"),D(".15"),D(".20")),
    ManagementPolicy(1000,1000,3,1,3),120,600)


def test_default_disabled_and_owner_isolation(monkeypatch):
    monkeypatch.delenv("STERLING_APEX_AUTOMATIC_ENTRY",raising=False)
    assert config.configured_policy() is None
    assert not may_originate("apex","user")
    monkeypatch.setattr(config,"configured_policy",lambda:POLICY)
    assert may_originate("apex","user")
    assert not may_originate("apex","foreign")


def test_missing_management_blocks_entry_configuration(monkeypatch):
    monkeypatch.setenv("STERLING_APEX_AUTOMATIC_ENTRY","1")
    monkeypatch.delenv("STERLING_APEX_MANAGEMENT",raising=False)
    with pytest.raises(ValueError,match="management"):
        config.configured_policy()
    assert not may_originate("apex","user")


@pytest.fixture
def scanner(monkeypatch,tmp_path):
    e,_,_=fixture_engine(monkeypatch,tmp_path)
    base=int(datetime(2026,12,4,10,tzinfo=IST).timestamp()*1000)
    for i in range(20):
        tick_pair(e,i,D("20"),base)
    tick_pair(e,20,D("21.40"),base)
    ms=tick_pair(e,21,D("21.50"),base)
    now=datetime.fromtimestamp(ms/1000,IST)
    sid=e.snapshot(ms,True)["adaptive_preview"]["active"][0]["signal_id"]
    return e,now,sid


def test_release_identity_bound_to_owner_account_and_preview(monkeypatch,scanner):
    monkeypatch.setattr(config,"configured_policy",lambda:POLICY)
    scope=POLICY.release_config()
    assert scope["uid"]=="user" and scope["account_id"]=="account"
    assert scope["preview"]["minimum_movement_to_risk"]=="0.50"
    assert scope["limits"]["stop_risk_rupees"]=="250"


def test_candidate_uses_actual_scanner_admission(scanner):
    e,now,sid=scanner
    c=dispatch._candidate(POLICY,e,2,now,sid)
    assert c.signal_id==sid and c.limit_price==D("21.55")
    assert c.stop==D("19.55") and c.quantity==100
    assert c.exit_deadline_ms==int(now.timestamp()*1000)+600000
    e.sync_stream(False,2)
    with pytest.raises(ValueError):
        dispatch._candidate(POLICY,e,2,now,sid)


@pytest.mark.asyncio
async def test_unauthorized_dispatch_never_creates_or_submits(monkeypatch,scanner):
    e,now,sid=scanner
    monkeypatch.setattr(dispatch,"_now",lambda:now)
    monkeypatch.setattr(dispatch,"_scanner",lambda *a:(NS(),e,2))
    monkeypatch.setattr(dispatch.store,"list_owned",lambda *a:[])
    monkeypatch.setattr(dispatch,"_authorized",lambda p:False)
    def forbidden(*a,**k):raise AssertionError("unexpected campaign or broker call")
    monkeypatch.setattr(dispatch.store,"create",forbidden)
    monkeypatch.setattr(dispatch.accounts,"acquire_client",forbidden)
    seen=set()
    assert await dispatch.dispatch_once(POLICY,seen) is None
    assert seen=={sid}


@pytest.mark.asyncio
async def test_one_current_admission_routes_to_canonical_adapter(monkeypatch,scanner):
    e,now,sid=scanner
    acct=NS()
    client=NS()
    calls=[]
    monkeypatch.setattr(dispatch,"_now",lambda:now)
    monkeypatch.setattr(dispatch,"_scanner",lambda *a:(acct,e,2))
    monkeypatch.setattr(config,"configured_policy",lambda:POLICY)
    monkeypatch.setattr(dispatch.store,"list_owned",lambda *a:[])
    monkeypatch.setattr(dispatch.store,"create",lambda c:c)
    monkeypatch.setattr(dispatch,"_authorized",lambda p:True)
    async def acquire(a):
        assert a is acct
        return client
    monkeypatch.setattr(dispatch.accounts,"acquire_client",acquire)
    async def submit(c,cl,*,revalidate):
        assert cl is client and revalidate(c)
        calls.append(c.signal_id)
        return c
    monkeypatch.setattr(dispatch.runtime,"submit_entry",submit)
    seen=set()
    c=await dispatch.dispatch_once(POLICY,seen)
    assert c.signal_id==sid and calls==[sid]
    assert await dispatch.dispatch_once(POLICY,seen) is None
    assert calls==[sid]


@pytest.mark.asyncio
async def test_policy_change_during_authority_check_blocks_campaign(monkeypatch,scanner):
    e,now,sid=scanner
    monkeypatch.setattr(dispatch,"_now",lambda:now)
    monkeypatch.setattr(dispatch,"_scanner",lambda *a:(NS(),e,2))
    monkeypatch.setattr(dispatch.store,"list_owned",lambda *a:[])
    monkeypatch.setattr(dispatch,"_authorized",lambda p:True)
    monkeypatch.setattr(config,"configured_policy",lambda:None)
    async def acquire(a):return NS()
    monkeypatch.setattr(dispatch.accounts,"acquire_client",acquire)
    monkeypatch.setattr(dispatch.store,"create",lambda c:pytest.fail("policy changed"))
    assert await dispatch.dispatch_once(POLICY,set()) is None


def test_full_economic_authorization_required(monkeypatch):
    monkeypatch.setattr(dispatch.release,"entry_scope",lambda request:{})
    monkeypatch.setattr(dispatch.release,"release_permission",lambda scope:{
        "new_entries_allowed":True,"r3_verified":False})
    monkeypatch.setattr(dispatch.release,"entry_refusal",lambda *a:pytest.fail("missing R3"))
    assert not dispatch._authorized(POLICY)


def test_authority_snapshot_does_not_infer_permission_from_scanner(monkeypatch):
    monkeypatch.setattr(config, "configured_policy", lambda: None)
    monkeypatch.setattr(dispatch, "_authorized", lambda p: pytest.fail("unexpected authority check"))
    assert dispatch.automation_authority("user", "account") == "DISABLED"
    assert dispatch.automation_authority("user", None) == "UNKNOWN"
    monkeypatch.setattr(config, "configured_policy", lambda: POLICY)
    assert dispatch.automation_authority("foreign", "account") == "DISABLED"
    assert dispatch.automation_authority("user", "foreign") == "DISABLED"


@pytest.mark.parametrize("allowed,expected", [
    (True, "LIVE_AUTOMATION_ENABLED"),
    (False, "BLOCKED_OR_UNKNOWN"),
])
def test_authority_snapshot_reuses_dispatch_authority(monkeypatch, allowed, expected):
    monkeypatch.setattr(config, "configured_policy", lambda: POLICY)
    monkeypatch.setattr(dispatch, "_authorized", lambda p: allowed)
    assert dispatch.automation_authority("user", "account") == expected


def test_authority_snapshot_unknown_on_policy_change_or_failure(monkeypatch):
    policies = iter([POLICY, None])
    monkeypatch.setattr(config, "configured_policy", lambda: next(policies))
    monkeypatch.setattr(dispatch, "_authorized", lambda p: True)
    assert dispatch.automation_authority("user", "account") == "UNKNOWN"

    def unavailable():
        raise ValueError("unavailable")
    monkeypatch.setattr(config, "configured_policy", unavailable)
    assert dispatch.automation_authority("user", "account") == "UNKNOWN"


@pytest.mark.asyncio
async def test_authority_snapshot_does_not_cross_account_switch(monkeypatch):
    from app.services import apex_signals as scanner_service

    first = NS(id="account", last_login_at_ms=1)
    second = NS(id="other", last_login_at_ms=2)
    active = [first]
    monkeypatch.setattr(scanner_service, "_account", lambda uid: active[0])
    monkeypatch.setattr(scanner_service, "status", lambda uid: {
        "account_scope": scanner_service.scope_key(uid, active[0].id),
    })

    def switch(uid, account):
        assert (uid, account) == ("user", "account")
        active[0] = second
        return "LIVE_AUTOMATION_ENABLED"

    monkeypatch.setattr(dispatch, "automation_authority", switch)
    result = await scanner_service.status_with_automation_authority("user")
    assert result["automation_authority"] == "UNKNOWN"
    assert result["account_scope"] == scanner_service.scope_key("user", "other")
