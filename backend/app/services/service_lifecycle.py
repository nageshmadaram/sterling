"""Start and stop Sterling as one command, for an operator who does not read code.

The family operator should not have to know that a start is eleven things in a
fixed order, or that a stop is refused while a position is open. This module is
that order, written once, so `sterlingctl start` and `sterlingctl stop` are the
whole interface.

Two rules shape every step:

  * A step that could not be checked is UNKNOWN, and UNKNOWN is not a pass. The
    run stops there, the system stays in RECOVERY_REQUIRED, and the reason is
    printed. Nothing downgrades an unreadable answer into a reassuring one.
  * Only the last step clears RECOVERY_REQUIRED. A start that fails halfway
    leaves the system in the state it was put into at step one, which is the
    state that refuses new exposure.

Release certification is waived for this release: the identity and certification
step still runs and is still reported, as an advisory line, but it never stops a
start. Every real safety step -- the doctor's blocking checks, production
secrets, the broker account binding, the broker connection, reconciliation, the
feed, and the final exposure check -- keeps blocking.

Some steps can only be answered by the running process — whether the market
feed is delivering ticks, which instruments it is subscribed to. Those are read
over the loopback ops interface the service exposes for exactly this purpose.
When the service is not answering yet, the answer is UNKNOWN rather than
assumed, which is why `wait for health` comes before them.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

log = logging.getLogger(__name__)

__all__ = [
    "StepResult", "LifecycleReport", "start_sequence", "stop_sequence",
    "START_STEPS", "STOP_STEPS", "render_report",
]

#: Seconds a freshly started service is given to answer its liveness probe.
HEALTH_TIMEOUT_S = float(os.environ.get("STERLING_HEALTH_TIMEOUT_S", "90"))

#: A tick older than this is not a live feed. Kite delivers several ticks a
#: second per subscribed instrument during market hours, so a minute of silence
#: on a connected socket is a dead stream, not a quiet one.
MAX_TICK_AGE_MS = int(os.environ.get("STERLING_MAX_TICK_AGE_MS", "60000"))

_BASE_URL = os.environ.get("STERLING_OPS_URL", "http://127.0.0.1:8000")
_UNIT = os.environ.get("STERLING_SERVICE_UNIT", "sterling-backend")


@dataclass(frozen=True)
class StepResult:
    """One numbered step. ``ok`` is tri-state: True, False, or None for UNKNOWN."""

    step: int
    name: str
    ok: Optional[bool]
    detail: str = ""
    #: Waived (advisory) findings for this step. Reported next to an ``ok`` step,
    #: never able to turn it into a failure.
    advisory: str = ""

    @property
    def verdict(self) -> str:
        return {True: "ok", False: "FAILED", None: "UNKNOWN"}[self.ok]

    def as_dict(self) -> Dict[str, Any]:
        return {"step": self.step, "name": self.name, "ok": self.ok,
                "verdict": self.verdict, "detail": self.detail,
                "advisory": self.advisory}


@dataclass
class LifecycleReport:
    action: str
    steps: List[StepResult] = field(default_factory=list)

    @property
    def completed(self) -> bool:
        """Every step ran and passed. One UNKNOWN is enough to make this False."""
        return bool(self.steps) and all(s.ok is True for s in self.steps)

    @property
    def stopped_at(self) -> Optional[StepResult]:
        for step in self.steps:
            if step.ok is not True:
                return step
        return None

    @property
    def exit_code(self) -> int:
        blocker = self.stopped_at
        if blocker is None:
            return 0
        return 1 if blocker.ok is False else 2

    def as_dict(self) -> Dict[str, Any]:
        return {"action": self.action, "completed": self.completed,
                "exit_code": self.exit_code,
                "steps": [s.as_dict() for s in self.steps]}


def render_report(report: LifecycleReport) -> str:
    lines = [f"{report.action}:"]
    for step in report.steps:
        lines.append(f"  {step.step:>2}. {step.name:<34}{step.verdict}"
                     + (f"   {step.detail}" if step.detail else ""))
        if step.advisory:
            lines.append(f"      waived (advisory, never blocking): {step.advisory}")
    blocker = report.stopped_at
    if blocker is None:
        lines.append("")
        lines.append(f"{report.action} completed; every step ran and passed.")
    else:
        lines.append("")
        if blocker.ok is None:
            lines.append(f"{report.action} STOPPED at step {blocker.step} "
                         f"({blocker.name}): could not be checked. That is not a pass.")
        else:
            lines.append(f"{report.action} STOPPED at step {blocker.step} "
                         f"({blocker.name}).")
        if report.action == "start":
            lines.append("The system remains in RECOVERY_REQUIRED and will not open new exposure.")
    return "\n".join(lines)


# ── the pieces each step is built from ────────────────────────────────────────

def _ops_get(path: str, timeout: float = 5.0) -> Any:
    """Read one loopback ops endpoint. Raises on anything that is not a body."""
    url = f"{_BASE_URL.rstrip('/')}{path}"
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


def _set_recovery(state: str, reason_code: str, reason: str) -> None:
    from app.services import db

    db.init()
    db.set_recovery_state(recovery_state=state, reason_code=reason_code,
                          reason=reason, actor="sterlingctl")


def _systemctl(*args: str) -> subprocess.CompletedProcess:
    binary = shutil.which("systemctl")
    if binary is None:
        raise FileNotFoundError("systemctl not found")
    return subprocess.run([binary, "--user", *args], capture_output=True, text=True, timeout=120)


# ── start: the eleven steps, in order ─────────────────────────────────────────

def _step_engage_recovery() -> StepResult:
    """A start always begins from RECOVERY_REQUIRED.

    Not because something is known to be wrong, but because nothing is yet known
    to be right. The last step is what clears it.
    """
    try:
        _set_recovery("RECOVERY_REQUIRED", "STARTUP",
                      "Service start in progress; nothing reconciled yet")
    except Exception as exc:  # noqa: BLE001
        return StepResult(1, "engage RECOVERY_REQUIRED", None, f"state store unreadable: {exc}")
    return StepResult(1, "engage RECOVERY_REQUIRED", True)


def _step_preflight() -> StepResult:
    try:
        from app.core.operator_report import doctor_from_preflight, lane_doctor_checks
        from app.core.waivers import split_doctor_checks
        from app.services.snapback_preflight import run_preflight

        report = doctor_from_preflight(run_preflight().checks, extra=lane_doctor_checks())
        split = split_doctor_checks(report.checks)
    except Exception as exc:  # noqa: BLE001
        return StepResult(2, "pre-start doctor", None, f"doctor could not run: {exc}")
    advisory = ", ".join(c.name for c in split.advisories)
    # A failed blocking check is reported before one that merely could not be
    # checked: the operator can act on a failure now.
    if split.failures:
        return StepResult(2, "pre-start doctor", False,
                          "failed: " + ", ".join(c.name for c in split.failures),
                          advisory=advisory)
    if split.unknowns:
        return StepResult(2, "pre-start doctor", None,
                          "could not check: " + ", ".join(c.name for c in split.unknowns),
                          advisory=advisory)
    return StepResult(2, "pre-start doctor", True,
                      f"{split.checks - len(split.advisories)} blocking checks passed",
                      advisory=advisory)


def _step_production_security() -> StepResult:
    """Are the secrets this deployment runs on fit for an unattended machine?

    In production this refuses a development fallback key, a short key, or one
    reused as the JWT signer. Outside production it reports what mode it is in
    rather than passing silently, because "we were not in production" is the
    explanation nobody remembers a month later.
    """
    environment = os.environ.get("ENVIRONMENT", "development").lower()
    try:
        from app.core.security import validate_production_security

        validate_production_security()
    except RuntimeError as exc:
        return StepResult(4, "production security", False, str(exc)[:200])
    except Exception as exc:  # noqa: BLE001
        return StepResult(4, "production security", None, f"could not be checked: {exc}")

    if environment != "production":
        return StepResult(4, "production security", None,
                          f"ENVIRONMENT={environment}: production secret rules were not applied")
    return StepResult(4, "production security", True, "production secrets validated")


def _step_account_binding() -> StepResult:
    """Is there exactly one ACTIVE, freshly verified, live-ready binding?

    The binding is the answer to "whose money is this?". It has to be ACTIVE,
    carry a live scope and a named static-egress profile (Zerodha refuses API
    orders from an unregistered address), have been verified against the broker
    recently, and belong to this deployment. Anything less and an order could go
    out under an identity nobody checked.
    """
    try:
        from app.services.account_binding_service import binding_health

        health = binding_health()
    except Exception as exc:  # noqa: BLE001
        return StepResult(5, "account binding", None, f"binding store unreadable: {exc}")

    if health.get("account_binding_readable") is False:
        return StepResult(
            5,
            "account binding",
            None,
            str(health.get("error") or "binding store unreadable")[:200],
        )
    if health.get("account_binding_ready") is not True:
        reason = (
            health.get("detail")
            or health.get("error")
            or "no fresh, usable broker account binding"
        )
        return StepResult(5, "account binding", False, str(reason)[:200])

    status = str(health.get("account_binding_status") or "").upper()
    if status != "ACTIVE":
        return StepResult(
            5,
            "account binding",
            False,
            f"binding status is {status or 'UNKNOWN'}; live trading requires ACTIVE",
        )
    scope = str(health.get("account_scope") or "").strip().lower()
    if health.get("account_binding_live_ready") is not True:
        return StepResult(
            5,
            "account binding",
            False,
            f"binding scope={scope or 'UNKNOWN'} is not live-ready: it needs a 'live' "
            "scope, a named static-egress profile and a current broker verification",
        )

    configured_deployment = (os.environ.get("STERLING_DEPLOYMENT_ID") or "").strip()
    bound_deployment = str(health.get("deployment_id") or "").strip()
    if not configured_deployment:
        return StepResult(5, "account binding", False, "STERLING_DEPLOYMENT_ID is unset")
    if bound_deployment != configured_deployment:
        return StepResult(
            5,
            "account binding",
            False,
            f"binding deployment {bound_deployment!r} does not match "
            f"running deployment {configured_deployment!r}",
        )

    return StepResult(
        5,
        "account binding",
        True,
        str(health.get("account_binding_id") or ""),
    )


def _step_start_unit() -> StepResult:
    try:
        completed = _systemctl("start", _UNIT)
    except FileNotFoundError:
        return StepResult(6, "start service unit", None,
                          "systemctl not available on this host")
    except Exception as exc:  # noqa: BLE001
        return StepResult(6, "start service unit", None, f"could not run systemctl: {exc}")
    if completed.returncode != 0:
        return StepResult(6, "start service unit", False,
                          (completed.stderr or completed.stdout or "").strip()[:200])
    return StepResult(6, "start service unit", True, _UNIT)


def _step_wait_health() -> StepResult:
    deadline = time.time() + HEALTH_TIMEOUT_S
    last_error = "no response"
    while time.time() < deadline:
        try:
            body = _ops_get("/api/v1/health/live", timeout=3.0)
            if body.get("alive") is True:
                return StepResult(7, "application health", True)
            last_error = f"health said {body}"
        except urllib.error.URLError as exc:
            last_error = str(exc.reason)
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
        time.sleep(2.0)
    return StepResult(7, "application health", None,
                      f"no healthy response within {HEALTH_TIMEOUT_S:.0f}s: {last_error}")


def _step_release_identity() -> StepResult:
    """Report the release identity and certification. Advisory: never blocks.

    The frozen manifest and the certification table are evidence that a build
    was examined before it ships. That examination is waived for this release,
    so every finding here -- no manifest, drift, a gate not passing, evidence
    that cannot be read -- is reported as advisory and the step passes. The
    real checks that overlap with the table (production secrets, the account
    binding, unresolved exposure) are their own blocking steps.
    """
    notes: list[str] = []
    detail = ""
    try:
        from app.core.release_manifest import read_manifest, verify_manifest
        from app.core.waivers import advisory_gate_lines
        from app.services.release_certification import certification_report

        stored = read_manifest()
        if stored is None:
            notes.append("no frozen release manifest (`sterlingctl freeze` writes one)")
            certification = certification_report()
        else:
            verdict = verify_manifest(stored)
            if not verdict.matches:
                drift = [str(d) for d in verdict.drift] + [
                    f"lane missing: {l}" for l in verdict.missing_lanes
                ]
                notes.append("manifest drift: " + "; ".join(drift)[:120])
            build = stored.get("build") or {}
            sha = str(build.get("runtime_sha") or "")
            tag = str(build.get("release_tag") or "")
            detail = f"{tag} @ {sha[:12]}" if sha else ""
            certification = certification_report(sha=sha, tag=tag)

        if not certification.release_ready:
            outstanding = advisory_gate_lines(certification.results)
            if certification.unresolved_exposure is None:
                outstanding.append("unresolved_exposure=UNKNOWN")
            elif certification.unresolved_exposure != 0:
                outstanding.append(f"unresolved_exposure={certification.unresolved_exposure}")
            notes.append("certification gates not passing: " + ", ".join(outstanding)[:160])
    except Exception as exc:  # noqa: BLE001
        notes.append(f"release evidence unreadable: {exc}"[:160])

    return StepResult(3, "release identity", True,
                      detail or "advisory only", advisory="; ".join(notes))


def _step_broker_connected() -> StepResult:
    """The account we are bound to must be the account we are authenticated as."""
    try:
        body = _ops_get("/api/v1/ops/runtime")
    except Exception as exc:  # noqa: BLE001
        return StepResult(8, "broker connection", None, f"runtime view unavailable: {exc}")
    broker = body.get("broker") or {}
    if broker.get("connected") is not True:
        return StepResult(8, "broker connection", bool(broker.get("connected")),
                          broker.get("detail") or "not connected")
    if broker.get("binding_matches") is False:
        return StepResult(8, "broker connection", False,
                          f"authenticated account {broker.get('account_id')} is not the "
                          f"active binding {broker.get('bound_client_id')}")
    if broker.get("binding_matches") is None:
        return StepResult(8, "broker connection", None,
                          "no active account binding to verify against")
    return StepResult(8, "broker connection", True, str(broker.get("account_id") or ""))


def _step_reconcile() -> StepResult:
    try:
        import asyncio

        from app.services.snapback_reconciliation import reconcile_family_account

        # Startup is a one-shot go-live boundary. A cached reconciliation from
        # seconds ago is not proof of the broker book we are about to operate.
        # Reconcile NOW, after the service is healthy and the bound broker is
        # connected, and use that exact snapshot for this step.
        snapshot = asyncio.run(reconcile_family_account())
    except Exception as exc:  # noqa: BLE001
        return StepResult(9, "reconcile broker state", None, f"reconciliation unreadable: {exc}")
    if snapshot is None:
        return StepResult(9, "reconcile broker state", None, "fresh reconciliation returned no result")
    payload = snapshot.as_dict()
    if payload.get("clean") is None:
        return StepResult(9, "reconcile broker state", None, "reconciliation result unknown")
    if not payload.get("clean"):
        return StepResult(9, "reconcile broker state", False,
                          f"{len(payload.get('mismatches') or [])} mismatch(es)")
    return StepResult(9, "reconcile broker state", True)


def _step_subscriptions() -> StepResult:
    try:
        body = _ops_get("/api/v1/ops/runtime")
    except Exception as exc:  # noqa: BLE001
        return StepResult(10, "market subscriptions", None, f"runtime view unavailable: {exc}")
    feed = body.get("feed") or {}
    subscribed = feed.get("subscribed")
    if subscribed is None:
        return StepResult(10, "market subscriptions", None, "subscription set not reported")
    if not subscribed:
        return StepResult(10, "market subscriptions", False, "no instrument is subscribed")
    return StepResult(10, "market subscriptions", True, f"{len(subscribed)} instrument(s)")


def _step_fresh_feed() -> StepResult:
    try:
        body = _ops_get("/api/v1/ops/runtime")
    except Exception as exc:  # noqa: BLE001
        return StepResult(11, "fresh market feed", None, f"runtime view unavailable: {exc}")
    feed = body.get("feed") or {}
    if feed.get("connected") is not True:
        return StepResult(11, "fresh market feed", False, "tick socket is not connected")
    last_tick_ms = int(feed.get("last_tick_ms") or 0)
    if last_tick_ms <= 0:
        return StepResult(11, "fresh market feed", None, "no tick has arrived yet")
    age_ms = int(time.time() * 1000) - last_tick_ms
    if feed.get("session_open") is False:
        # A closed market cannot prove a live feed; a recent tick there is the
        # snapshot Kite sends on subscription. Starting the service on a weekend
        # must stay possible, so this passes, but it never claims freshness.
        return StepResult(11, "fresh market feed", True,
                          f"market closed; last tick {age_ms // 1000}s ago is a "
                          "closed-session snapshot, freshness is checked at the open")
    if age_ms > MAX_TICK_AGE_MS:
        return StepResult(11, "fresh market feed", False, f"last tick {age_ms // 1000}s ago")
    return StepResult(11, "fresh market feed", True, f"last tick {age_ms // 1000}s ago")


def _step_evidence_writer() -> StepResult:
    """Prove the evidence store accepts a write, not merely that a file exists."""
    try:
        from app.services.snapback_preflight import check_database

        passed, detail = check_database()
    except Exception as exc:  # noqa: BLE001
        return StepResult(12, "evidence writer", None, f"evidence store unreadable: {exc}")
    if not passed:
        return StepResult(12, "evidence writer", False, json.dumps(detail)[:200])
    return StepResult(12, "evidence writer", True)


def _step_clear_recovery() -> StepResult:
    # CLEAN means "the account is understood", not "Sterling's journal is
    # empty". A broker position with no Sterling intent behind it is exactly
    # the case where those two differ, and the local answer is the reassuring
    # one — so the broker is asked before the state is cleared.
    from app.services.exposure_snapshot import exposure_snapshot

    snapshot = exposure_snapshot()
    if snapshot.total is None:
        return StepResult(13, "clear RECOVERY_REQUIRED", None,
                          "exposure could not be established: "
                          + (snapshot.external_detail or snapshot.detail
                             or "unknown source"))
    if snapshot.total:
        detail = f"{snapshot.total} open exposure item(s)"
        if snapshot.external_positions:
            detail += (f", including {snapshot.external_positions} the broker holds "
                       "that Sterling did not open")
        return StepResult(13, "clear RECOVERY_REQUIRED", False, detail)

    try:
        _set_recovery("CLEAN", "STARTUP_COMPLETE",
                      "Start sequence completed; broker reconciled and feed verified")
    except Exception as exc:  # noqa: BLE001
        return StepResult(13, "clear RECOVERY_REQUIRED", None, f"state store unwritable: {exc}")
    return StepResult(13, "clear RECOVERY_REQUIRED", True)


#: The go-live order. Release identity, production secrets and the account
#: binding are verified BEFORE the service is started: starting a process that
#: is about to be refused wastes nothing, but connecting it to a broker under
#: an unverified identity is how an order reaches the wrong account.
START_STEPS: List[Callable[[], StepResult]] = [
    _step_engage_recovery,        # 1
    _step_preflight,              # 2
    _step_release_identity,       # 3
    _step_production_security,    # 4
    _step_account_binding,        # 5
    _step_start_unit,             # 6
    _step_wait_health,            # 7
    _step_broker_connected,       # 8
    _step_reconcile,              # 9
    _step_subscriptions,          # 10
    _step_fresh_feed,             # 11
    _step_evidence_writer,        # 12
    _step_clear_recovery,         # 13
]


def start_sequence(steps: Optional[List[Callable[[], StepResult]]] = None) -> LifecycleReport:
    """Run the start sequence, stopping at the first step that is not a pass."""
    report = LifecycleReport(action="start")
    for step in (steps if steps is not None else START_STEPS):
        result = step()
        report.steps.append(result)
        if result.ok is not True:
            break
    return report


# ── stop: refuse to walk away from exposure ───────────────────────────────────

def _step_halt_new_risk() -> StepResult:
    try:
        from app.services.snapback_family_ops import set_new_trades_halted

        set_new_trades_halted(True, reason="service stop requested via sterlingctl")
    except Exception as exc:  # noqa: BLE001
        return StepResult(1, "halt new risk", None, f"could not engage the halt: {exc}")
    return StepResult(1, "halt new risk", True)


def _step_stop_reconcile() -> StepResult:
    result = _step_reconcile()
    return StepResult(2, "reconcile broker exposure", result.ok, result.detail)


def _step_no_abandoned_exposure() -> StepResult:
    """Refuse an ordinary shutdown that would abandon something Sterling manages.

    Sterling-managed exposure blocks: stopping leaves a position with no monitor
    and no trail. A broker position Sterling never opened does NOT block, and
    the distinction is deliberate — Sterling is not monitoring it either way, so
    refusing forever would trap the operator without protecting anything. It is
    reported, loudly, because the operator may not know it is there.
    """
    from app.services.exposure_snapshot import exposure_snapshot

    snapshot = exposure_snapshot()

    if snapshot.open_positions is None or snapshot.unresolved_intents is None:
        return StepResult(3, "no exposure left unmanaged", None,
                          snapshot.detail or "durable exposure could not be read")

    external_note = ""
    if snapshot.external_positions:
        external_note = (f" (separately: {snapshot.external_positions} broker position(s) "
                         "Sterling never opened and does not monitor — "
                         + ", ".join(snapshot.external_instruments[:3]) + ")")
    elif snapshot.external_positions is None:
        external_note = " (the broker could not be asked about positions Sterling did not open)"

    if snapshot.open_positions:
        return StepResult(3, "no exposure left unmanaged", False,
                          f"{snapshot.open_positions} open position(s) still require "
                          "monitoring: " + ", ".join(snapshot.held[:5]) + external_note)
    if snapshot.unresolved_intents:
        return StepResult(3, "no exposure left unmanaged", False,
                          f"{snapshot.unresolved_intents} unresolved order intent(s)"
                          + external_note)
    return StepResult(3, "no exposure left unmanaged", True,
                      external_note.strip() or "")


def _note_restart_reason(reason: str) -> None:
    """Leave the supervisor a one-line reason for the stop it is about to receive.

    ``sterling_supervisor.sh`` cannot see who signalled it; without this note
    every stop reads "unrecorded" in supervisor.log. Never raises.
    """
    try:
        path = Path(__file__).resolve().parents[2] / "logs" / "restart-reason"
        path.parent.mkdir(parents=True, exist_ok=True)
        user = os.environ.get("USER") or os.environ.get("LOGNAME") or "unknown"
        path.write_text(f"{reason} (user {user}, pid {os.getpid()})\n", encoding="utf-8")
    except Exception:  # noqa: BLE001 - a missing note must never block a stop
        pass


def _step_stop_unit() -> StepResult:
    _note_restart_reason("sterlingctl stop")
    try:
        completed = _systemctl("stop", _UNIT)
    except FileNotFoundError:
        return StepResult(4, "stop service unit", None, "systemctl not available on this host")
    except Exception as exc:  # noqa: BLE001
        return StepResult(4, "stop service unit", None, f"could not run systemctl: {exc}")
    if completed.returncode != 0:
        return StepResult(4, "stop service unit", False,
                          (completed.stderr or completed.stdout or "").strip()[:200])
    return StepResult(4, "stop service unit", True, _UNIT)


def _step_stopped() -> StepResult:
    try:
        completed = _systemctl("is-active", _UNIT)
    except FileNotFoundError:
        return StepResult(5, "service is stopped", None, "systemctl not available on this host")
    except Exception as exc:  # noqa: BLE001
        return StepResult(5, "service is stopped", None, f"could not run systemctl: {exc}")
    state = (completed.stdout or "").strip()
    if state in ("inactive", "failed", "unknown", ""):
        return StepResult(5, "service is stopped", True, state or "inactive")
    return StepResult(5, "service is stopped", False, f"unit is {state}")


STOP_STEPS: List[Callable[[], StepResult]] = [
    _step_halt_new_risk,
    _step_stop_reconcile,
    _step_no_abandoned_exposure,
    _step_stop_unit,
    _step_stopped,
]


def stop_sequence(steps: Optional[List[Callable[[], StepResult]]] = None,
                  *, force: bool = False) -> LifecycleReport:
    """Run the stop sequence.

    ``force`` is for the operator who has decided, having read the refusal, that
    the service must stop anyway — a machine being shut down, say. It skips no
    check and hides no result: every step still runs and is still reported. It
    only allows the sequence to continue past a refusal.
    """
    report = LifecycleReport(action="stop")
    for step in (steps if steps is not None else STOP_STEPS):
        result = step()
        report.steps.append(result)
        if result.ok is not True and not force:
            break
    return report
