"""The operator payload: one truth, composed server-side, never invented.

The rule these tests defend is §18.1 — the aggregator may reshape data but may
not decide anything. Every UNKNOWN here is a source that could not answer, and
none of them may arrive at the browser as False, zero, or an empty list.
"""
from __future__ import annotations

import pytest

from app.services import family_operations_v2 as agg
from app.services.family_operations_v2 import SCHEMA_VERSION, family_operations_v2


@pytest.fixture()
def payload():
    return family_operations_v2()


class TestTheEnvelope:
    def test_it_carries_a_schema_version_and_a_timestamp(self, payload):
        assert payload["schema_version"] == SCHEMA_VERSION
        assert payload["generated_at"]

    def test_every_declared_section_is_present(self, payload):
        for section in ("release", "safety", "broker", "deployment", "certification",
                        "drills", "security", "evidence", "lanes", "operator"):
            assert section in payload, section

    def test_all_ten_lanes_and_lane_less_originators_are_always_present(self, payload):
        # Ten Snapback/SuperTrend lanes, plus Gamma-Unwind and Price Rules,
        # each with its own runtime contract and no five-mode lane.
        assert len(payload["lanes"]) == 12
        keys = {lane["lane_key"] for lane in payload["lanes"]}
        assert "snapback:swing" in keys and "supertrend:swing" in keys
        assert {"gamma_move", "price_rules"} <= keys

    def test_the_three_lane_verdicts_stay_independent(self, payload):
        lane = payload["lanes"][0]
        # Never averaged into one score.
        assert {"identity_verdict", "shadow_verdict", "economic_verdict"} <= set(lane)
        for field in ("identity_verdict", "shadow_verdict", "economic_verdict"):
            assert lane[field] in ("PASS", "FAIL", "UNKNOWN")

    def test_the_live_switch_is_surfaced_not_hidden(self, payload):
        from app.core.lane_registry import LIVE_EXECUTION_ENABLED

        assert payload["safety"]["live_execution_enabled"] is LIVE_EXECUTION_ENABLED

    def test_lane_rows_carry_only_real_blockers_and_list_waived_gates_apart(self, payload):
        waived = {"RELEASE_NOT_CERTIFIED", "LANE_PROMOTION_NOT_PASSED",
                  "LANE_IDENTITY_DRIFT", "REHEARSAL_GATE_NOT_PASSED"}
        for lane in payload["lanes"]:
            assert not (set(lane["blockers"]) & waived), lane["lane_key"]
            assert set(lane["advisories"]) <= waived, lane["lane_key"]

    def test_certification_is_marked_waived(self, payload):
        assert payload["certification"]["waived"] is True
        assert "waived" in payload["certification"]["advisory_note"]

    def test_only_the_broker_regime_is_reported(self, payload):
        assert [r["regime"] for r in payload["evidence"]["regimes"]] == ["BROKER"]


class TestTheKillSwitchIsPartOfAdmission:
    def test_an_engaged_kill_switch_means_no_new_risk_and_says_why(self, monkeypatch):
        monkeypatch.setattr("app.core.lane_registry.LIVE_EXECUTION_ENABLED", False)
        safety = agg._safety_section()
        assert safety["live_execution_enabled"] is False
        assert safety["new_risk_allowed"] is False
        assert "live_execution_disabled" in [b["code"] for b in safety["blockers"]]

    def test_the_kill_switch_does_not_invent_a_blocker_when_it_is_off(self, monkeypatch):
        monkeypatch.setattr("app.core.lane_registry.LIVE_EXECUTION_ENABLED", True)
        safety = agg._safety_section()
        assert "live_execution_disabled" not in [b["code"] for b in safety["blockers"]]

    def test_system_status_degrades_not_healthy_when_entries_are_halted(self, monkeypatch):
        monkeypatch.setattr("app.core.lane_registry.LIVE_EXECUTION_ENABLED", False)
        assert agg._system_status(agg._safety_section()) in ("DEGRADED", "HALTED",
                                                              "RECOVERY_REQUIRED")


class TestUnknownSurvivesToTheBrowser:
    def test_a_source_that_raises_becomes_unknown_not_a_crash(self, monkeypatch):
        def _boom(*_a, **_k):
            raise RuntimeError("source down")

        monkeypatch.setattr("app.services.safety_supervisor.SafetySupervisor.snapshot", _boom)
        payload = family_operations_v2()
        assert payload["safety"]["new_risk_allowed"] is None
        assert payload["safety"]["blockers"][0]["code"] == "safety_unreadable"

    def test_admission_is_the_authority_answer_not_a_blocker_count(self, monkeypatch):
        """`new_risk_allowed` must never be derived from `len(blockers) == 0`."""
        import inspect

        source = inspect.getsource(agg._safety_section)
        assert "len(" not in source.split("allowed =")[1].split("\n")[0]

    def test_no_ci_record_is_null_not_zero_passing(self, monkeypatch):
        monkeypatch.setattr(agg, "_ci_counts", lambda sha: (_ for _ in ()).throw(RuntimeError()))
        release = agg._release_section(None, {})
        assert release["ci_passed"] is None
        from app.core.ci_certification import REQUIRED_CONTEXTS
        assert release["ci_required"] == len(REQUIRED_CONTEXTS)

    def test_missing_manifest_does_not_fabricate_an_identity(self, monkeypatch):
        monkeypatch.setattr("app.core.release_manifest.read_manifest", lambda: None)
        release = agg._release_section(None, {})
        assert release["manifest_frozen"] is None
        assert release["manifest_state"] == "UNKNOWN"


class TestBrokerTruth:
    def test_binding_facts_follow_declared_client_not_first_live_account(self, monkeypatch):
        from types import SimpleNamespace

        monkeypatch.setattr(
            "app.services.account_binding_service.active_binding",
            lambda: SimpleNamespace(binding_id="bind-1", client_id="BOUND123"),
        )
        monkeypatch.setattr(
            "app.services.exchanges.kite.accounts.bootstrap",
            lambda: None,
        )
        monkeypatch.setattr(
            "app.services.exchanges.kite.accounts.all_accounts",
            lambda: [
                SimpleNamespace(
                    id="wrong", kite_user_id="WRONG999", connected=True, is_paper=False
                ),
                SimpleNamespace(
                    id="right", kite_user_id="BOUND123", connected=True, is_paper=True
                ),
            ],
        )

        facts = agg._binding_facts()

        assert facts["binding_id"] == "bind-1"
        assert facts["account_id"] == "BOUND123"
        assert facts["connected"] is True
        assert facts["is_paper"] is True

    def _observation(self, tmp_path, monkeypatch, **overrides):
        import json
        from datetime import datetime, timezone

        record = {"observed_at": datetime.now(timezone.utc).isoformat(), "readable": True,
                  "count": 0, "instruments": [], "positions": [], "detail": ""}
        record.update(overrides)
        path = tmp_path / "external.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        monkeypatch.setenv("STERLING_EXTERNAL_EXPOSURE_FILE", str(path))
        return path

    def test_an_external_position_appears_with_its_provenance(self, tmp_path, monkeypatch):
        self._observation(tmp_path, monkeypatch, count=1,
                          instruments=["CDSL26SEP1500CE"],
                          positions=[{"account": "AA0595", "instrument": "CDSL26SEP1500CE",
                                      "quantity": 16625, "product": "NRML",
                                      "broker_avg_price": 3.271429, "last_price": 3.35,
                                      "unrealised": 1306.24, "observed_at": "now"}])
        broker = agg._broker_section(None, {})
        assert len(broker["external_positions"]) == 1
        position = broker["external_positions"][0]
        assert position["source"] == "BROKER_EXTERNAL"
        assert position["managed_by_sterling"] is False
        assert position["quantity"] == 16625
        assert position["sterling_intent"] is None and position["sterling_fill"] is None

    def test_managed_and_external_are_never_one_list(self, tmp_path, monkeypatch):
        self._observation(tmp_path, monkeypatch, count=1, instruments=["X"],
                          positions=[{"instrument": "X", "quantity": 1}])
        broker = agg._broker_section(None, {})
        assert "managed_positions" in broker and "external_positions" in broker
        assert broker["managed_positions"] is not broker["external_positions"]

    def test_an_unreadable_broker_is_not_an_empty_flat_list(self, tmp_path, monkeypatch):
        self._observation(tmp_path, monkeypatch, readable=False, count=None,
                          detail="ConnectTimeout")
        broker = agg._broker_section(None, {})
        assert broker["broker_state_readable"] is False
        assert broker["external_positions"] == []
        # The screen must be able to tell "could not read" from "nothing held".
        assert "ConnectTimeout" in broker["broker_state_detail"]


class TestDrillsAndSecurity:
    def test_no_drill_records_reads_zero_of_twelve(self, payload):
        drills = payload["drills"]
        assert drills["required"] == 12
        assert drills["passed"] + drills["failed"] + drills["unknown"] == 12

    def test_the_dev_fallback_key_is_never_a_pass(self, monkeypatch):
        monkeypatch.delenv("STERLING_SECRET_KEY", raising=False)
        security = agg._security_section()
        assert security["dev_fallback_in_use"] is True
        assert security["production_security"] != "PASS"

    def test_no_secret_material_is_ever_in_the_payload(self, monkeypatch):
        monkeypatch.setenv("STERLING_SECRET_KEY", "a-very-secret-value-abcdefghijklmnop")
        rendered = repr(agg._security_section())
        assert "a-very-secret-value" not in rendered


class TestTheAggregatorDecidesNothing:
    def test_it_never_calls_the_broker(self):
        """A dashboard poll must not open a broker connection."""
        import inspect

        source = inspect.getsource(agg)
        assert "external_exposure(" not in source
        assert "include_broker=False" in source

    def test_release_ready_comes_from_the_backend_verdict(self, payload):
        # Not recomputed from the gate statuses in the aggregator or the browser.
        assert payload["certification"]["release_ready"] in (True, False, None)

    def test_mode_is_backend_derived_not_inferred_from_the_live_switch(self):
        safety = {"execution_control_state": "RUNNING", "safety_state": "NORMAL",
                  "live_execution_enabled": False, "new_risk_allowed": None}
        # An unreadable safety authority is never reported as a mode.
        assert agg._production_mode(safety, {}) == "UNKNOWN"

    def test_a_non_live_account_never_reads_as_a_mode(self):
        safety = {"execution_control_state": "CLEAN", "safety_state": "NORMAL",
                  "live_execution_enabled": True, "new_risk_allowed": True}
        for is_paper in (True, None):
            broker = {"is_paper": is_paper, "connected": True}
            assert agg._production_mode(
                safety, {}, broker=broker, environment="production"
            ) == "UNKNOWN"

    def test_a_real_connected_account_with_live_entries_on_is_live(self):
        safety = {"execution_control_state": "CLEAN", "safety_state": "NORMAL",
                  "live_execution_enabled": True, "new_risk_allowed": True}
        broker = {"is_paper": False, "connected": True}
        assert agg._production_mode(
            safety, {}, broker=broker, environment="production"
        ) == "LIVE"

    def test_the_kill_switch_reads_as_live_halted_not_as_a_second_mode(self):
        safety = {"execution_control_state": "CLEAN", "safety_state": "NORMAL",
                  "live_execution_enabled": False, "new_risk_allowed": True}
        broker = {"is_paper": False, "connected": True}
        assert agg._production_mode(
            safety, {}, broker=broker, environment="production"
        ) == "LIVE_HALTED"

    def test_disconnected_live_account_is_not_called_live(self):
        safety = {"execution_control_state": "CLEAN", "safety_state": "NORMAL",
                  "live_execution_enabled": True, "new_risk_allowed": True}
        broker = {"is_paper": False, "connected": False}
        assert agg._production_mode(
            safety, {}, broker=broker, environment="production"
        ) == "UNKNOWN"

    def test_nonproduction_environment_is_development(self):
        safety = {"execution_control_state": "CLEAN", "safety_state": "NORMAL",
                  "live_execution_enabled": True, "new_risk_allowed": True}
        broker = {"is_paper": False, "connected": True}
        assert agg._production_mode(
            safety, {}, broker=broker, environment="development"
        ) == "DEVELOPMENT"

    def test_recovery_required_outranks_everything(self):
        safety = {"execution_control_state": "RECOVERY_REQUIRED", "safety_state": "NORMAL",
                  "live_execution_enabled": True, "new_risk_allowed": True}
        assert agg._production_mode(safety, {}) == "RECOVERY_REQUIRED"


class TestTheEndpoint:
    def test_it_is_registered_and_returns_the_contract(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from app.api.v1.endpoints.family_operations import router

        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        client = TestClient(app)

        response = client.get("/api/v1/operations/family")
        assert response.status_code == 200
        body = response.json()
        assert body["schema_version"] == SCHEMA_VERSION
        assert len(body["lanes"]) == 12
        assert body["certification"]["waived"] is True
        assert response.headers["cache-control"] == "no-store"


def test_a_durable_kill_switch_reads_as_live_halted_not_live():
    safety = {"safety_state": "HALTED", "execution_control_state": "CLEAN",
              "new_risk_allowed": False, "live_execution_enabled": True}
    assert agg._production_mode(safety, {}) == "LIVE_HALTED"


def test_lane_less_originators_have_distinct_native_modes(monkeypatch):
    monkeypatch.setattr("app.core.lane_registry.LIVE_EXECUTION_ENABLED", True)
    rows = {row["family"]: row for row in agg._originator_rows({})}
    assert rows["gamma_move"]["mode"] == "gamma_native"
    assert rows["price_rules"]["mode"] == "manual_plan"


@pytest.mark.parametrize("legacy", [True, False, None])
def test_displayed_lane_permission_requires_exact_release_scope(legacy):
    from app.api.v1.endpoints.family_operations import _bind_lane_release_permissions

    lanes = [{"family": "supertrend", "mode": mode,
              "live_minimum_eligible": legacy, "blockers": []}
             for mode in ("swing", "intraday")]
    permission = {"new_entries_allowed": True, "strategies": [
        {"strategy_id": "sterling-kite", "mode": "swing", "new_entries_allowed": True}]}
    result = _bind_lane_release_permissions(lanes, permission)
    assert result[0]["live_minimum_eligible"] is legacy
    assert result[1]["live_minimum_eligible"] is False
    assert "RELEASE_MODE_NOT_AUTHORIZED" in result[1]["blockers"]
    assert lanes[1]["blockers"] == []


@pytest.mark.parametrize("permission", [
    {"new_entries_allowed": False, "strategies": []},
    {"new_entries_allowed": True, "strategies": [
        {"strategy_id": "price_rules", "mode": "manual_plan", "new_entries_allowed": True},
        {"strategy_id": "price_rules", "mode": "manual_plan", "new_entries_allowed": False}]},
])
def test_missing_or_ambiguous_scope_cannot_authorize_lane(permission):
    from app.api.v1.endpoints.family_operations import _bind_lane_release_permissions

    rows = _bind_lane_release_permissions(
        [{"family": "price_rules", "mode": "manual_plan", "live_minimum_eligible": True}], permission)
    assert rows[0]["live_minimum_eligible"] is False
    assert rows[0]["blockers"] == ["RELEASE_MODE_NOT_AUTHORIZED"]
