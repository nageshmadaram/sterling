"""Compose Sterling's one top-level health status from the live subsystems.

Each component is asked separately and every failure to ask is itself a
component failure, so "the broker check threw" and "the broker is fine" can
never produce the same status. app.core.health does the combining; this module
only supplies the readings.
"""
from __future__ import annotations

import os
from typing import Any, Dict

from app.core.health import ComponentHealth, HealthReport, SystemHealth, compose_health
from app.core.logging import get_logger

log = get_logger(__name__)


def _safe_mode_component() -> ComponentHealth:
    from app.services.snapback_capacity import _configured_safe_mode_state

    state = _configured_safe_mode_state()
    if state.active:
        return ComponentHealth(
            "safe_mode",
            SystemHealth.SAFE_MODE,
            f"triggers: {', '.join(state.triggers) or 'unspecified'}",
        )
    return ComponentHealth("safe_mode", SystemHealth.NORMAL, "not engaged")


def _evidence_component() -> ComponentHealth:
    from app.services.snapback_preflight import check_database

    ok, detail = check_database()
    return ComponentHealth(
        "evidence",
        SystemHealth.NORMAL if ok else SystemHealth.EVIDENCE_ERROR,
        str(detail),
    )


#: Preflight codes that describe the prospective EVIDENCE runner (experiment
#: identity, dataset boundary, build/worktree provenance), not whether trading
#: exposure is reconciled. They are the doctor's advisory set
#: (``app.core.waivers.ADVISORY_DOCTOR_CHECKS``; ``config_identity`` is reported
#: there as ``experiment_config_identity``).
EVIDENCE_RUNNER_CODES = frozenset({
    "build_identity", "worktree_clean", "config_identity",
    "evidence_meta", "dataset_start", "evidence_authority",
})

# One preflight per system_health() call: three components read it.
_preflight_memo: Dict[str, Any] = {}


def _preflight():
    if "result" not in _preflight_memo:
        from app.services.snapback_preflight import run_preflight

        _preflight_memo["result"] = run_preflight()
    return _preflight_memo["result"]


def _reconciliation_component() -> ComponentHealth:
    result = _preflight()
    recovery = [c.code for c in result.required_failures
                if c.code not in EVIDENCE_RUNNER_CODES]
    if recovery:
        return ComponentHealth(
            "reconciliation",
            SystemHealth.RECOVERY_REQUIRED,
            "preflight failures: " + ", ".join(sorted(recovery)),
        )
    return ComponentHealth("reconciliation", SystemHealth.NORMAL, "preflight clean")


def runner_state_from_service() -> Dict[str, Any] | None:
    """Ask the running service (loopback) about its evidence runner. None if unreachable."""
    import json
    import urllib.request

    base = os.environ.get("STERLING_OPS_URL", "http://127.0.0.1:8000")
    try:
        with urllib.request.urlopen(  # noqa: S310 - loopback, operator's own host
            f"{base.rstrip('/')}/api/v1/ops/runtime", timeout=3.0
        ) as response:
            body = json.loads(response.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None
    state = body.get("evidence_runner")
    return state if isinstance(state, dict) else None


def describe_runner(state: Dict[str, Any] | None) -> tuple[bool, str]:
    """(healthy, text) for the evidence runner's liveness."""
    if not state or not state.get("state"):
        return False, "runner state UNKNOWN (the running service could not be asked)"
    kind = state["state"]
    if kind == "alive":
        return True, f"runner alive (last heartbeat {state.get('age_s')}s ago)"
    if kind == "dead":
        return False, (f"runner DEAD: last heartbeat {state.get('age_s')}s ago "
                       f"({state.get('last_tick')})")
    if kind == "not_started":
        return False, f"runner NOT STARTED: {state.get('detail') or 'preflight refused it'}"
    return False, "runner has never reported a heartbeat"


def _evidence_runner_component() -> ComponentHealth:
    """Advisory: the research runner's preflight and liveness, said explicitly."""
    from app.services.snapback_health import evidence_runner_state

    result = _preflight()
    failing = sorted(c.code for c in result.required_failures
                     if c.code in EVIDENCE_RUNNER_CODES)
    state = evidence_runner_state()
    if state.get("state") == "no_heartbeat" and _preflight_memo.get("ask_service"):
        # This process holds no runner (a CLI): ask the service that does.
        state = runner_state_from_service() or {}
    alive, runner_text = describe_runner(state)
    parts = [runner_text]
    if failing:
        parts.append("preflight failures: " + ", ".join(failing))
    return ComponentHealth(
        "evidence_runner",
        SystemHealth.NORMAL if alive and not failing else SystemHealth.EVIDENCE_ERROR,
        "; ".join(parts),
        advisory=True,
    )


def _market_data_component() -> ComponentHealth:
    from app.services.kite_engine.market_hours import session_phase

    phase = session_phase()
    if phase == "calendar_unknown":
        return ComponentHealth(
            "market_data", SystemHealth.DATA_ERROR, "session calendar cannot answer"
        )
    # A closed market is not a data error; it is a closed market.
    return ComponentHealth("market_data", SystemHealth.NORMAL, f"session {phase}")


def _broker_component() -> ComponentHealth:
    result = _preflight()
    codes = {c.code for c in result.required_failures}
    broker_codes = codes & {"kite_session", "broker", "family_account"}
    if broker_codes:
        return ComponentHealth(
            "broker", SystemHealth.BROKER_ERROR, ", ".join(sorted(broker_codes))
        )
    return ComponentHealth("broker", SystemHealth.NORMAL, "session usable")


_COMPONENTS = {
    "safe_mode": _safe_mode_component,
    "evidence": _evidence_component,
    "reconciliation": _reconciliation_component,
    "market_data": _market_data_component,
    "broker": _broker_component,
    "evidence_runner": _evidence_runner_component,
}


def system_health(*, ask_service: bool = False) -> HealthReport:
    """Read every component and compose the top-level status.

    A component that raises is recorded as failed rather than omitted: an
    exception means we do not know, and not knowing must not read as healthy.
    ``ask_service`` (CLI callers such as ``sterlingctl status``) asks the running
    service over loopback for state only it holds, like the evidence runner's
    heartbeat; the service itself never calls itself.
    """
    readings: Dict[str, ComponentHealth] = {}
    _preflight_memo.clear()
    _preflight_memo["ask_service"] = ask_service
    try:
        for name, probe in _COMPONENTS.items():
            try:
                readings[name] = probe()
            except Exception as exc:  # noqa: BLE001 - the point is to catch all
                log.warning("health probe %s failed: %s", name, exc)
                readings[name] = ComponentHealth(
                    name,
                    _failure_status(name),
                    f"probe raised {type(exc).__name__}: {exc}",
                    advisory=name == "evidence_runner",
                )
    finally:
        _preflight_memo.clear()
    return compose_health(readings)


def _failure_status(name: str) -> SystemHealth:
    return {
        "broker": SystemHealth.BROKER_ERROR,
        "market_data": SystemHealth.DATA_ERROR,
        "evidence": SystemHealth.EVIDENCE_ERROR,
        "reconciliation": SystemHealth.RECOVERY_REQUIRED,
        "safe_mode": SystemHealth.SAFE_MODE,
        "evidence_runner": SystemHealth.EVIDENCE_ERROR,
    }[name]


def system_health_dict() -> Dict[str, Any]:
    return system_health().as_dict()
