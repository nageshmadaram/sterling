"""The read-only lane API. Reporting only: no endpoint here changes anything."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.auth import get_current_user
from tests.route_surface import routes_under

pytestmark = pytest.mark.usefixtures("allow_live_execution")


@pytest.fixture()
def client():
    # The app authenticates in middleware and gates features per user, so a
    # dependency override alone no longer reaches the handler (401/403).
    from main import create_app
    from tests.feature_grants import grant_kite

    grant_kite("default")
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_focus_status_reports_the_originators(client):
    body = client.get("/api/v1/focus/status").json()
    assert body["focusable"] == ["snapback", "supertrend"]
    assert body["originators"] == ["snapback", "supertrend"]
    assert "STERLING_FOCUSED_STRATEGIES" in body["source"]


def test_focus_status_follows_a_narrowed_setting(client, monkeypatch):
    monkeypatch.setenv("STERLING_FOCUSED_STRATEGIES", "snapback")
    assert client.get("/api/v1/focus/status").json()["originators"] == ["snapback"]


def test_a_misconfigured_focus_setting_is_an_error_not_the_default(client, monkeypatch):
    """The operator meant to restrict something; silence would widen risk."""
    monkeypatch.setenv("STERLING_FOCUSED_STRATEGIES", "snapbak")
    assert client.get("/api/v1/focus/status").status_code == 500


def test_strategies_lists_both_with_their_five_modes(client):
    body = client.get("/api/v1/strategies").json()
    assert [s["strategy"] for s in body["strategies"]] == ["snapback", "supertrend"]
    for entry in body["strategies"]:
        assert len(entry["modes"]) == 5


def test_modes_report_state_and_rule_definedness(client):
    body = client.get("/api/v1/strategies/snapback/modes").json()
    by_mode = {m["mode"]: m for m in body["modes"]}
    assert by_mode["swing"]["state"] == "live_minimum"
    assert by_mode["scalping"]["state"] == "live_minimum"
    assert all(mode["state"] == "live_minimum" for mode in by_mode.values())
    assert all(mode["rules_defined"] for mode in by_mode.values())
    assert by_mode["overnight"]["note"]


def test_unknown_strategy_is_404(client):
    assert client.get("/api/v1/strategies/gamma_move/modes").status_code == 404


def test_an_ambiguous_legacy_mode_is_a_400_not_a_guess(client):
    """positional predates the overnight/swing split."""
    assert client.get("/api/v1/strategies/snapback/positional/status").status_code == 400


def test_a_legacy_alias_resolves_to_its_canonical_lane(client):
    body = client.get("/api/v1/strategies/snapback/scalp/status").json()
    assert body["mode"] == "scalping"
    assert body["lane_key"] == "snapback:scalping"


def test_lane_status_carries_identity_and_timeline(client):
    body = client.get("/api/v1/strategies/snapback/swing/status").json()
    assert body["may_originate"] is True
    assert body["refusal"] is None
    assert body["identity"]["rule_hash"]
    assert body["timeline"]["hard_max_sessions"] == 15
    assert body["timeline"]["allow_overnight"] is True


def test_a_blocked_lane_states_its_refusal(client, monkeypatch):
    from dataclasses import replace
    from app.core import lane_registry
    lane = lane_registry.get_lane("snapback", "overnight")
    monkeypatch.setitem(lane_registry.LANES, lane.lane_key, replace(lane, rules_defined=False))
    body = client.get("/api/v1/strategies/snapback/overnight/status").json()
    assert body["may_originate"] is False
    assert body["refusal"]["reason"] == "LANE_RULES_UNDEFINED"


def test_a_session_bound_lane_reports_its_square_off(client):
    body = client.get("/api/v1/strategies/supertrend/intraday/status").json()
    assert body["timeline"]["allow_overnight"] is False
    assert body["timeline"]["force_close_time"] == "15:15"


def test_the_supertrend_core_reports_as_frozen(client):
    body = client.get("/api/v1/strategies/supertrend/swing/status").json()
    assert body["identity"]["strategy_version"] == "supertrend_core_v1"
    assert body["identity"]["core_frozen"] is True


def test_promotion_says_plainly_that_evidence_is_not_wired(client):
    """Zeros presented as a measurement would be worse than saying so."""
    body = client.get("/api/v1/strategies/snapback/swing/promotion").json()
    assert body["evidence_wired"] is False
    assert body["required"] == {"sessions": 60, "completed_trades": 300}
    assert body["verdict"] == "INCONCLUSIVE"


def test_the_dashboard_serves_all_ten_lanes(client):
    body = client.get("/api/v1/lanes/dashboard").json()
    assert len(body["lanes"]) == 10
    assert body["system"]["may_open_new_exposure"] is False


def test_the_api_exposes_no_way_to_promote_a_lane(client):
    """Promotion is an evidence decision, never an HTTP call.

    Reads the surface through `tests.route_surface`. Reading `.path` off
    `app.routes` directly is what broke here: from Starlette 1.6 an included
    router is one opaque object with no `.path`, so the list came back empty
    and a read-only assertion over nothing passed vacuously.
    """
    lane_routes = routes_under(
        client.app, "/api/v1/strategies", "/api/v1/lanes", "/api/v1/focus"
    )

    assert lane_routes, "no lane routes were readable; the assertion below proves nothing"
    for path, methods in lane_routes:
        assert methods <= {"GET", "HEAD", "OPTIONS"}, path


def test_strategies_list_the_release_originators_including_gamma(client):
    body = client.get("/api/v1/strategies").json()
    originators = {row["originator_id"]: row for row in body["release_originators"]}
    assert set(originators) == {"gamma_move", "price_rules", "snapback", "sterling-kite"}
    assert originators["gamma_move"]["lane_backed"] is False
    assert body["live_execution"]["env"] == "STERLING_LIVE_EXECUTION"


def test_lane_status_reports_the_kill_switch_state(client):
    body = client.get("/api/v1/strategies/snapback/swing/status").json()
    assert body["live_execution"]["enabled"] in (True, False)


def test_promotion_verdict_is_advisory(client):
    body = client.get("/api/v1/strategies/snapback/swing/promotion").json()
    assert body["gate_status"] == "waived"
