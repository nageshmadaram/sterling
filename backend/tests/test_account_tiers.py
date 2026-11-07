"""Account-tier invariants use only disposable SQLite and synthetic credentials.

These tests cannot grant broker routing or bypass independent execution gates.
"""
import sqlite3

import pytest

from app.services import db
from app.services.auth import account_policy as policy, configuration_policy as configuration
from app.services.auth import operator_credentials, user_store, access_requests


@pytest.fixture
def accounts(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_DB_PATH", str(tmp_path / "tiers.db"))
    db.init()
    user_store._init_table()
    monkeypatch.setattr(user_store, "_users", {})
    user_store.add("primary", "Synthetic-admin-password-123", role="admin", user_id="default")
    yield
    user_store.clear()


def make_user(name, tier=None, *, features=None, configuration_grants=None):
    cfg = {} if not configuration_grants else {"brokers": {
        "visible": True, "grants": [{
            "action": "update", "resource_id": "own", "expires_at_ms": None,
        }],
    }}
    return operator_credentials.manage(
        "default", "add", name, "Synthetic-member-password-123",
        tier=tier,
        features=features or {"kite": False, "radio": True, "tv": True},
        visibility={"kite": tier != "basic", "radio": True, "tv": True},
        configuration=cfg,
    )


def test_default_basic_denies_kite_even_when_admin_attempts_grant(accounts):
    member = make_user("basic")
    observed = policy.read(member.id)
    assert observed.tier == "basic"
    assert observed.features == {"kite": False, "tv": True, "radio": True}
    assert observed.administrator is False
    with pytest.raises(ValueError, match="Basic"):
        policy.set_features("default", member.id, {"kite": True, "radio": True, "tv": True}, observed.revision)
    with pytest.raises(PermissionError, match="Basic"):
        access_requests.request_access(member.id, "kite")
    with pytest.raises(PermissionError):
        configuration.require(member.id, "brokers", "update")
    assert policy.read(member.id).revision == observed.revision


def test_sql_grants_cannot_elevate_basic(accounts):
    member = make_user("basic-sql")
    with pytest.raises(sqlite3.IntegrityError, match="Basic"):
        with db._conn() as c:
            c.execute("UPDATE user_feature_grants SET enabled=1 WHERE user_id=? AND feature='kite'", (member.id,))
    with pytest.raises(sqlite3.IntegrityError, match="Basic"):
        with db._conn() as c:
            c.execute("INSERT INTO user_feature_grants VALUES(?,?,1,?,0) ON CONFLICT(user_id,feature) DO UPDATE SET enabled=1",
                      (member.id, "kite", "default"))
    assert policy.read(member.id).features["kite"] is False


def test_pro_is_workspace_enabled_but_cannot_edit_config(accounts):
    member = make_user("pro", "pro", features={"kite": True, "radio": True, "tv": False})
    assert policy.read(member.id).features["kite"]
    assert policy.read(member.id).tier == "pro"
    with pytest.raises(ValueError, match="Pro"):
        configuration.replace_section("default", member.id, "brokers", visible=True,
            grants=[{"action": "update", "resource_id": "own", "expires_at_ms": None}],
            expected_revision=policy.read(member.id).revision)
    assert configuration.read(member.id)["sections"]["brokers"]["grants"] == []


def test_pro_plus_scoped_delegation_and_downgrade_revoke_atomically(accounts):
    member = make_user("plus", "pro_plus", features={"kite": True, "radio": True, "tv": True}, configuration_grants=True)
    configuration.require(member.id, "brokers", "update", "own")
    version = member.token_version
    changed = operator_credentials.manage("default", "update", member.username, "", target_id=member.id,
                                           role="user", active=True, tier="basic")
    assert changed.token_version == version + 1
    after = policy.read(member.id)
    assert after.tier == "basic" and not after.features["kite"] and not after.visibility["kite"]
    assert configuration.read(member.id)["sections"]["brokers"]["grants"] == []
    with pytest.raises(PermissionError):
        configuration.require(member.id, "brokers", "update")
    with db._conn() as c:
        assert c.execute("SELECT enabled FROM user_feature_grants WHERE user_id=? AND feature='kite'", (member.id,)).fetchone()[0] == 0
        event = c.execute("SELECT after_json FROM auth_audit_events WHERE target_id=? ORDER BY created_at_ms DESC LIMIT 1", (member.id,)).fetchone()
        assert event and '"tier": "basic"' in event[0]


def test_basic_to_pro_requires_explicit_grants(accounts):
    member = make_user("upgrade")
    operator_credentials.manage("default", "update", member.username, "", target_id=member.id, tier="pro")
    observed = policy.read(member.id)
    assert observed.tier == "pro" and not observed.features["kite"]
    with pytest.raises(PermissionError):
        policy.require_feature(member.id, "kite")
    saved = policy.set_features("default", member.id, {"kite": True, "radio": True, "tv": True}, observed.revision,
                                visibility={"kite": True, "radio": True, "tv": True})
    assert saved.features["kite"] is True


def test_second_admin_and_cross_tier_initial_grants_fail(accounts):
    with pytest.raises(ValueError, match="designated"):
        operator_credentials.manage("default", "add", "admin2", "Synthetic-member-password-123", role="admin")
    with pytest.raises(ValueError, match="Basic"):
        make_user("badbasic", "basic", features={"kite": True, "radio": False, "tv": False})
    with pytest.raises(ValueError, match="Pro"):
        make_user("badpro", "pro", configuration_grants=True)
    assert user_store.get_by_username("badbasic") is None
    assert user_store.get_by_username("badpro") is None


def test_revoked_policy_prevents_approval_of_legacy_basic_kite_request(accounts):
    member = make_user("requester", "pro", features={"kite": False, "radio": True, "tv": True})
    request = access_requests.request_access(member.id, "kite")
    operator_credentials.manage("default", "update", member.username, "", target_id=member.id, tier="basic")
    with pytest.raises(PermissionError, match="Change the account tier"):
        access_requests.decide("default", request["id"], "approved")
    assert policy.read(member.id).features["kite"] is False


def test_pro_cannot_start_broker_access_token_mfa_even_if_section_visible(accounts, monkeypatch):
    from fastapi import HTTPException
    from app.core.auth import UserContext
    from app.api.v1.endpoints import kite
    member = make_user("pro-mfa", "pro", features={"kite": True, "radio": True, "tv": False})
    configuration.replace_section("default", member.id, "brokers", visible=True,
        grants=[], expected_revision=policy.read(member.id).revision)
    def forbidden(*args, **kwargs):
        raise AssertionError("Read-only Pro reached broker account lookup.")
    monkeypatch.setattr(kite.kite_accounts, "get", forbidden)
    with pytest.raises(HTTPException) as denied:
        kite._owner_token_account(UserContext(user_id=member.id, role="user"), "synthetic-account")
    assert denied.value.status_code == 403


def test_admin_and_pro_plus_labels_are_not_live_execution_grants(accounts):
    admin = policy.read("default")
    assert admin.administrator and admin.tier == "admin"
    member = make_user("plus-no-entry", "pro_plus")
    assert policy.read(member.id).tier == "pro_plus"
    assert policy.read(member.id).features["kite"] is False
    # Existing execution admission depends on separate enabled Kite access and
    # an independent broker authorization path, never on the tier itself.
    assert policy.entry_refusal(member.id)


def test_pro_sql_configuration_grant_cannot_be_stashed_for_later_upgrade(accounts):
    member = make_user("pro-sql", "pro")
    with pytest.raises(sqlite3.IntegrityError, match="Pro"):
        with db._conn() as c:
            c.execute("""INSERT INTO user_configuration_grants
                 VALUES(?,?,?,?,?,?,?)""",
              (member.id, "brokers", "update", "own", None, "default", 0))
    operator_credentials.manage("default", "update", member.username, "",
        target_id=member.id, tier="pro_plus")
    assert not configuration.read(member.id)["sections"]["brokers"]["grants"]
    # A later upgrade never resurrects permissions that Pro never had.


def test_basic_never_persists_visible_kite_even_from_older_api_defaults(accounts):
    member = operator_credentials.manage("default", "add", "basic-old-api",
        "Synthetic-member-password-123", tier="basic",
        features={"kite":False,"radio":True,"tv":True},
        visibility={"kite":True,"radio":True,"tv":True})
    with db._conn() as c:
        row=c.execute("SELECT visible FROM user_workspace_visibility WHERE user_id=? AND feature='kite'", (member.id,)).fetchone()
    assert row["visible"]==0
    assert policy.read(member.id).visibility["kite"] is False
