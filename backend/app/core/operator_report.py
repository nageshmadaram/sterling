"""What the operator sees: lane states, health, and the doctor verdict.

This is a reporting layer over machinery that already exists — the preflight
checks, the safe-mode file, the backup manifests and the lane registry — rather
than a second copy of any of it. A second backup checker or a second holiday
list would eventually disagree with the first, and the disagreement would
surface as a mystery rather than an error.

The one rule it adds is the doctor exit code: a check that could not be run is
a failure, not a skip. ``sterlingctl doctor`` exiting zero has to mean "I looked
and it is fine", never "I could not look".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from app.core.health import (
    ComponentHealth,
    HealthReport,
    SystemHealth,
    compose_health,
)
from app.core.lane_registry import dashboard_rows

#: Repository root (beside backend/), for defaults the service process lacks.
_REPO_ROOT = Path(__file__).resolve().parents[3]

#: Exit codes for the operator CLI. Distinct so a wrapper script can react.
EXIT_OK = 0
EXIT_UNSAFE = 1
EXIT_COULD_NOT_CHECK = 2


@dataclass(frozen=True)
class DoctorCheck:
    """One thing the doctor looked at."""

    name: str
    #: ``None`` means the check could not be run. That is NOT a pass.
    passed: bool | None
    detail: str = ""

    @property
    def blocking(self) -> bool:
        return self.passed is not True


@dataclass(frozen=True)
class DoctorReport:
    checks: tuple[DoctorCheck, ...] = field(default_factory=tuple)
    health: HealthReport | None = None

    @property
    def failures(self) -> tuple[DoctorCheck, ...]:
        return tuple(c for c in self.checks if c.passed is False)

    @property
    def unknowns(self) -> tuple[DoctorCheck, ...]:
        return tuple(c for c in self.checks if c.passed is None)

    @property
    def safe(self) -> bool:
        """Safe only when every check ran and every check passed."""
        return bool(self.checks) and not self.failures and not self.unknowns

    @property
    def exit_code(self) -> int:
        if not self.checks:
            # Nothing ran at all. Reporting success here is the single worst
            # thing this file could do.
            return EXIT_COULD_NOT_CHECK
        if self.failures:
            return EXIT_UNSAFE
        if self.unknowns:
            return EXIT_COULD_NOT_CHECK
        return EXIT_OK

    def as_dict(self) -> dict[str, Any]:
        return {
            "safe": self.safe,
            "exit_code": self.exit_code,
            "checks": [
                {
                    "name": c.name,
                    "result": "pass"
                    if c.passed is True
                    else ("fail" if c.passed is False else "could_not_check"),
                    "detail": c.detail,
                }
                for c in self.checks
            ],
            "health": self.health.as_dict() if self.health else None,
        }


def run_checks(
    checks: Mapping[str, Callable[[], tuple[bool, str]]],
) -> tuple[DoctorCheck, ...]:
    """Run every check, converting an exception into could-not-check.

    Every check runs even after one fails: a doctor that stops at the first
    problem invites a fix-one-rerun loop and hides how much is wrong.
    """
    results: list[DoctorCheck] = []
    for name in sorted(checks):
        try:
            passed, detail = checks[name]()
        except Exception as exc:  # noqa: BLE001 - the whole point is to catch all
            results.append(
                DoctorCheck(name, None, f"{type(exc).__name__}: {exc}")
            )
        else:
            results.append(DoctorCheck(name, bool(passed), detail))
    return tuple(results)


def doctor_from_preflight(
    preflight_checks: Sequence[Any],
    *,
    components: Mapping[str, ComponentHealth] | None = None,
    extra: Sequence[DoctorCheck] = (),
) -> DoctorReport:
    """Build a doctor report from existing ``PreflightCheck`` objects.

    Accepts anything with ``code`` and ``passed``, so the preflight module does
    not have to import this one.
    """
    checks_list = []
    for c in preflight_checks:
        name = getattr(c, 'code', 'unknown')
        details = getattr(c, 'details', '')
        passed = bool(getattr(c, 'passed', False))
        # The prospective runner still requires its exact frozen hypothesis.
        # Live controls intentionally support other universes/timeframes and
        # auto on/off. A historical hash mismatch is evidence drift, not an
        # unreadable or invalid live configuration. Keep all other config
        # failures blocking, including when they accompany the drift.
        if (name == 'config_identity' and not passed and isinstance(details, list)
                and 'config_hash_mismatch' in details):
            checks_list.append(DoctorCheck(
                'experiment_config_identity', False,
                'Live settings differ from the frozen Snapback experiment; '
                'the prospective runner remains blocked for this configuration.',
            ))
            details = [reason for reason in details if reason != 'config_hash_mismatch']
            passed = not details
        checks_list.append(DoctorCheck(name=name, passed=passed, detail=str(details or '')))
    checks = tuple(checks_list)
    health = compose_health(dict(components)) if components is not None else None
    return DoctorReport(checks=checks + tuple(extra), health=health)


def lane_doctor_checks() -> tuple[DoctorCheck, ...]:
    """Sterling-specific gaps the generic preflight does not cover.

    Each is something an operator can act on and would otherwise only discover
    by reading code: a focus setting that will not parse, a release that cannot
    be named, a risk hierarchy nobody configured, and whether any lane is
    actually allowed to trade.
    """
    import os
    from pathlib import Path

    checks: list[DoctorCheck] = []

    def add(name: str, fn):
        try:
            passed, detail = fn()
        except Exception as exc:  # noqa: BLE001 - a check that cannot run is not a pass
            checks.append(DoctorCheck(name, None, f"{type(exc).__name__}: {exc}"))
        else:
            checks.append(DoctorCheck(name, passed, detail))

    def _focus():
        from app.core.focus import focus_policy

        from app.core.release_scope import RELEASE_ORIGINATORS

        policy = focus_policy()
        # Focus governs the Snapback/SuperTrend lanes only. Gamma-Unwind is gated
        # by the release scope, so list that too or the operator reads Gamma as off.
        return True, (
            f"lane originators: {', '.join(sorted(policy.originators)) or 'none'}; "
            f"release scope: {', '.join(sorted(RELEASE_ORIGINATORS.values()))}"
        )

    def _release_tag():
        tag = (os.environ.get("STERLING_RELEASE_TAG") or "").strip()
        if not tag:
            # Not a failure of the runtime, but evidence written now cannot name
            # the release that produced it, so it will be unattributed.
            return False, (
                "STERLING_RELEASE_TAG unset: new evidence will be recorded "
                "unattributed and excluded from every lane gate"
            )
        return True, tag

    def _risk_limits():
        from app.core.risk_hierarchy import ENV_VAR, configured_hierarchy, missing_live_lane_caps

        hierarchy = configured_hierarchy()
        if hierarchy is None:
            return False, (
                f"{ENV_VAR} unset: the four-level risk hierarchy is not enforced; "
                "only the capital arithmetic in capacity applies"
            )
        missing = missing_live_lane_caps(hierarchy)
        if missing:
            return False, (
                "risk hierarchy missing live-lane caps: " + ", ".join(missing)
            )
        return True, f"config_hash {hierarchy.config_hash}"

    def _lanes():
        rows = dashboard_rows()
        open_lanes = [r["lane_key"] for r in rows if r["may_originate"]]
        return True, (
            f"{len(open_lanes)} of {len(rows)} lanes may originate"
            + (f": {', '.join(open_lanes)}" if open_lanes else "")
        )

    def _supertrend_frozen():
        from app.engines.sterling_kite_engine.lanes import audit_core_parity

        findings = audit_core_parity()
        if findings:
            return False, "; ".join(str(f) for f in findings)
        return True, "supertrend_core_v1 matches the frozen record"

    def _static_egress():
        from app.services.continuity_doctor import egress_status

        status = egress_status()
        # A hard blocker for order placement: Zerodha refuses API orders from an
        # address that is not registered, so this must hold before the first
        # live entry, not after.
        return status.verified, status.reason

    def _binding_only_aged() -> bool:
        """True when the ACTIVE binding passes every check except evidence age."""
        from app.services.account_binding_service import (
            AccountBindingStore, _parsed_utc, verification_is_current,
        )

        try:
            binding = AccountBindingStore().active()
        except Exception:  # noqa: BLE001 - unreadable is handled by the caller
            return False
        if binding is None or not binding.usable:
            return False
        stamp = _parsed_utc(binding.verified_at)
        return stamp is not None and verification_is_current(binding, now=stamp)

    def _account_binding():
        from app.services.account_binding_service import binding_health

        health = binding_health()
        if not health.get("account_binding_readable"):
            return None, str(health.get("error") or "binding store unreadable")
        if not health.get("account_binding_ready") and _binding_only_aged():
            # Owner-approved 2026-10-21. Evidence expires after 15 minutes by
            # design, and every live order re-verifies it against the broker
            # first (execution_service). An intact binding that is merely old
            # is not a blocker. Any other defect still fails.
            return True, (
                f"{health.get('account_binding_id')} "
                f"({health.get('legal_account_holder')}, scope={health.get('account_scope')}); "
                f"last verified {health.get('account_binding_verified_at')}, re-verified before every order"
            )
        if not health.get("account_binding_ready"):
            return False, str(health.get("detail") or "no usable broker account binding")
        return True, (
            f"{health.get('account_binding_id')} "
            f"({health.get('legal_account_holder')}, scope={health.get('account_scope')})"
        )

    def _release_certification():
        from app.services.release_certification import certification_report

        report = certification_report()
        if report.release_ready:
            return True, f"{report.tag} @ {report.sha[:12]}"
        outstanding = [r.key for r in report.failures] + [r.key for r in report.unknowns]
        return False, "gates not passed: " + ", ".join(outstanding)

    add("focus_policy", _focus)
    add("release_tag", _release_tag)
    add("risk_limits", _risk_limits)
    add("lane_origination", _lanes)
    add("supertrend_core_frozen", _supertrend_frozen)
    def _lake_mount():
        """The market-data lake. Data not recorded today cannot be bought back.

        The vendor does not sell the past for expired option contracts, so a
        day the lake was unplugged is a day that is gone. That makes this an
        operational check, not a nicety — and an unmounted drive that is
        physically attached needs a different fix from one that is missing, so
        the reason says which.
        """
        import sys

        # kitelake lives at the repo root, which the service does not put on sys.path.
        if str(_REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(_REPO_ROOT))
        from kitelake.volume import lake_status

        status = lake_status()
        if status.available:
            return True, f"mounted at {status.root}"
        if status.volume_present_unmounted:
            return False, f"the lake volume is attached but not mounted: {status.reason}"
        return False, status.reason or "the lake is not reachable"

    def _network_path():
        """Whether the deployment last observed the broker as reachable.

        Read, never probed. An application that calls out to decide whether it
        is healthy has made its own safety check depend on a third party being
        up, and a doctor run on a deliberately offline host would then report a
        failure that is not one. The deployment records what it saw; an
        observation older than the egress window is not a current fact.
        """
        from datetime import datetime, timedelta, timezone

        observed = (os.environ.get("STERLING_BROKER_REACHABLE_AT") or "").strip()
        if not observed:
            # Successful binding verification already proves authenticated
            # broker reachability. Read its intact, fresh evidence rather than
            # requiring an unrelated manually maintained environment timestamp.
            from app.services.account_binding_service import (
                AccountBindingStore, verification_is_current,
            )
            deployment = (os.environ.get("STERLING_DEPLOYMENT_ID") or "").strip()
            binding = AccountBindingStore().active()
            if (binding is not None and deployment
                    and binding.deployment_id == deployment
                    and verification_is_current(binding)):
                return True, f"broker profile and inventory read at {binding.verified_at}"
            return None, ("No fresh broker reachability evidence: verify the account "
                          "binding or set STERLING_BROKER_REACHABLE_AT")
        try:
            stamp = datetime.fromisoformat(observed)
        except ValueError:
            return None, f"STERLING_BROKER_REACHABLE_AT is not a timestamp: {observed!r}"
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - stamp
        if age.total_seconds() < 0:
            return None, (
                "STERLING_BROKER_REACHABLE_AT is in the future; "
                "clock state is not trustworthy"
            )
        if age > timedelta(days=7):
            return False, f"the broker path was last reachable {age.days} days ago"
        return True, f"broker reachable, observed {observed}"

    def _deployment_identity():
        """What this host observed about itself, not what it was configured to be."""
        from app.core.deployment_identity import verify_deployment_identity

        verdict = verify_deployment_identity()
        return verdict.verified, verdict.reason

    def _broker_session():
        """Is there an authenticated broker session, and whose account is it?

        The account registry is an in-process cache that the web app fills at
        startup, so a doctor run from a command line sees nothing until it is
        loaded from the database. An empty cache is not an empty deployment.
        """
        from app.services.exchanges.kite import accounts as kite_accounts

        kite_accounts.bootstrap()
        rows = kite_accounts.live_accounts()          # never the virtual Simulation account
        if not rows:
            return None, "no broker account is configured on this host"
        live = [a for a in rows if not getattr(a, "is_paper", True)]
        if not live:
            return False, f"{len(rows)} account(s) configured, none of them live"
        from datetime import datetime, timedelta, timezone

        # An account row is not a session: Kite invalidates every token at its
        # daily reset, and only a token still inside that window can trade.
        names = ", ".join(str(getattr(a, "kite_user_id", "") or a.id) for a in live)
        stale = [a for a in live if not a.token_is_live]
        if stale:
            ist = timezone(timedelta(hours=5, minutes=30))
            last = max(int(getattr(a, "last_login_at_ms", 0) or 0) for a in stale)
            seen = datetime.fromtimestamp(last / 1000, ist).strftime("%Y-%m-%d %H:%M IST") if last else "never"
            who = ", ".join(str(getattr(a, "kite_user_id", "") or a.id) for a in stale)
            return False, f"Kite session expired for {who} (last login {seen}); log in before 09:15"
        return True, f"live account(s): {names}, token inside its validity window"

    def _market_freshness():
        """Ticks arriving, not merely a socket that is open.

        Read from the running process over the loopback ops view; a doctor run
        with the service down cannot answer this, and says so.
        """
        import json
        import time
        import urllib.request

        base = os.environ.get("STERLING_OPS_URL", "http://127.0.0.1:8000")
        try:
            with urllib.request.urlopen(  # noqa: S310 - loopback, operator's own host
                f"{base.rstrip('/')}/api/v1/ops/runtime", timeout=3.0
            ) as response:
                body = json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            return None, f"the running service could not be asked: {exc}"

        feed = body.get("feed") or {}
        if feed.get("connected") is not True:
            return False, "the tick socket is not connected"
        last = int(feed.get("last_tick_ms") or 0)
        if last <= 0:
            return None, "no tick has arrived on this socket"
        age = int(time.time() * 1000) - last
        if age < 0:
            return None, (
                "the last tick timestamp is in the future; "
                "clock state is not trustworthy"
            )
        try:
            from app.services.kite_engine.market_hours import is_management_session, session_phase

            trading = is_management_session()
            phase = session_phase()
        except Exception:  # noqa: BLE001
            trading, phase = True, "unknown"
        if not trading:
            # Kite sends a snapshot tick on every subscription, even on a Sunday.
            # A recent tick on a closed market proves nothing about a live feed.
            return None, (
                f"market closed (session {phase}); the last tick ({age // 1000}s ago) "
                "is a closed-session snapshot, not a live feed"
            )
        if age > 60_000:
            return False, f"the last tick arrived {age // 1000}s ago"
        return True, f"last tick {age // 1000}s ago"

    def _broker_funds():
        """Broker cash, not configured allocation: Kite refuses entries the account cannot pay for."""
        import json
        import urllib.request

        from app.services.kite_engine.service import MIN_LIVE_CAPITAL_INR

        base = os.environ.get("STERLING_OPS_URL", "http://127.0.0.1:8000")
        try:
            with urllib.request.urlopen(  # noqa: S310 - loopback, operator's own host
                f"{base.rstrip('/')}/api/v1/ops/runtime", timeout=10.0
            ) as response:
                body = json.loads(response.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            return None, f"the running service could not be asked: {exc}"
        funds = body.get("funds") or {}
        avail = funds.get("available_inr")
        if avail is None:
            return None, funds.get("detail") or "the running service did not report broker funds"
        net = funds.get("net_inr")
        figures = f"available ₹{float(avail):,.2f}" + (f", net ₹{float(net):,.2f}" if net is not None else "")
        if float(avail) < MIN_LIVE_CAPITAL_INR:
            return False, (f"broker funds {figures} are below the ₹{MIN_LIVE_CAPITAL_INR:,.0f} "
                           "minimum; every live entry will be refused. Add funds in Kite.")
        return True, figures

    def _backup_age():
        """How old the newest backup is, and whether its restore was proved."""
        from app.core.recovery_store import recovery_age
        recovery = recovery_age()
        if recovery is not None:
            return recovery
        from datetime import datetime, timezone

        from app.core.backup_manifest import MAX_BACKUP_AGE, latest_backup_dir, read_backup_manifest

        backup_root = Path(
            os.environ.get("STERLING_BACKUP_ROOT")
            or os.environ.get("STERLING_SNAPBACK_BACKUP_ROOT")
            or Path(os.environ.get("STERLING_ROOT") or _REPO_ROOT) / "backups" / "snapback"
        )
        directory = latest_backup_dir(backup_root)
        if directory is None:
            return False, f"no backup exists under {backup_root}"
        manifest_file = directory / "manifest.json"
        if not manifest_file.exists():
            return None, f"the backup at {directory.name} has no manifest"
        manifest = read_backup_manifest(manifest_file)
        try:
            created = datetime.fromisoformat(str(manifest.created_at))
        except Exception:  # noqa: BLE001
            return None, f"the backup at {directory.name} has no readable date"
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - created
        if age.total_seconds() < 0:
            return None, "the newest backup timestamp is in the future; clock state is not trustworthy"
        if age > MAX_BACKUP_AGE:
            hours = int(age.total_seconds() // 3600)
            limit_hours = int(MAX_BACKUP_AGE.total_seconds() // 3600)
            return False, f"the newest backup is {hours}h old (limit {limit_hours}h)"
        return True, f"newest backup {directory.name}, {int(age.total_seconds() // 3600)}h old"

    def _restore_check():
        from app.core.recovery_store import recovery_age
        recovery = recovery_age()
        if recovery is not None:
            status, detail = recovery
            # Do not run large restore jobs on every doctor/dashboard poll.
            return (False if status is False else None), detail + "; use recovery-restore for fresh proof"
        from app.core.backup_manifest import latest_backup_dir, read_backup_manifest

        backup_root = Path(
            os.environ.get("STERLING_BACKUP_ROOT")
            or os.environ.get("STERLING_SNAPBACK_BACKUP_ROOT")
            or Path(os.environ.get("STERLING_ROOT") or _REPO_ROOT) / "backups" / "snapback"
        )
        directory = latest_backup_dir(backup_root)
        if directory is None:
            return False, "there is no backup to restore-check"
        manifest_file = directory / "manifest.json"
        if not manifest_file.exists():
            return None, f"the backup at {directory.name} has no manifest"
        status = str(getattr(read_backup_manifest(manifest_file),
                             "restore_test_status", "") or "UNTESTED")
        if status.upper() == "PASSED":
            return True, f"{directory.name}: PASSED"
        if status.upper() == "UNTESTED":
            return None, f"{directory.name}: never restore-checked"
        return False, f"{directory.name}: {status}"

    def _safe_mode_state():
        """Operator safe mode. An unreadable state already fails closed elsewhere."""
        from app.services.safe_mode import SafeModeService

        # The running service may not carry sterlingctl's exports; read the same
        # file live admission enforces rather than reporting "no home".
        from app.services.safety_supervisor import safe_mode_path

        path = os.environ.get("STERLING_SAFE_MODE_FILE") or str(safe_mode_path() or "")
        if not path:
            return None, "STERLING_SAFE_MODE_FILE is unset; the safety state has no home"
        state = SafeModeService(path).read()
        engaged = state.active
        detail = getattr(state, "note", "") or getattr(state, "reason", "")
        if engaged:
            return False, f"SAFE_MODE is engaged{': ' + detail if detail else ''}"
        return True, "NORMAL"

    def _execution_control_state():
        from app.services import db

        db.init()
        halts = db.halted_execution_controls()
        if halts:
            return False, "KILL SWITCH ENGAGED, new entries blocked: " + "; ".join(db.describe_halt(h) for h in halts)
        control = db.get_execution_control()
        recovery = str(control.get("recovery_state") or "").upper()
        if not recovery:
            return None, "execution control has no recovery state recorded"
        if recovery != "CLEAN":
            return False, f"recovery state is {recovery}"
        return True, "CLEAN"

    def _broker_flatness():
        """Use the same recorded broker-truth gate that admission uses.

        A second implementation here previously missed pending automation,
        live-account identity mismatches and future timestamps. The doctor is a
        reporting surface; it must not weaken or reinterpret the execution
        boundary's answer.
        """
        from app.services.external_positions import admission_blocker

        code, reason = admission_blocker()
        if not code:
            return True, "no unmanaged broker exposure or exposure-capable automation"

        unknown_codes = {
            "external_exposure_unreadable",
            "external_exposure_never_observed",
            "external_exposure_stale",
            "external_exposure_account_identity",
        }
        if code in unknown_codes:
            return None, reason
        return False, reason

    def _notification_channels():
        """At least one channel must be able to reach a human with a CRITICAL alert."""
        import time

        from app.services import db
        from app.services.notifications import notification_router as nr

        db.init()
        now_ms = int(time.time() * 1000)

        def _ago(ms: int) -> str:
            if not ms:
                return "never delivered"
            minutes = max(0, (now_ms - ms) // 60000)
            if minutes < 120:
                return f"last delivered {minutes}m ago"
            return f"last delivered {minutes // 60}h ago"

        rows = []
        for uid in nr.known_uids():
            for channel in nr.notification_router.channel_status(uid):
                if channel["kind"] == "in_app":
                    continue  # needs an open tab: never counts as reaching a human
                rows.append((uid, channel))
        listing = "; ".join(
            f"{c['id']}[{uid}] {'ready' if c['available'] else c['status']}, {_ago(c['last_success_ms'])}"
            for uid, c in rows if c["enabled"] and (c["available"] or c["kind"] == "apprise")
        ) or "none configured"
        capable = [c for _uid, c in rows if c["critical_capable"]]
        verified = [c for c in capable if c["last_success_ms"]]
        if not capable:
            return False, (
                "no channel can deliver a CRITICAL alert: configure Telegram, web push or "
                "STERLING_NOTIFY_URLS (docs/operator/ALERTS.md); channels: " + listing
            )
        if not verified:
            return False, (
                f"{len(capable)} CRITICAL-capable channel(s) configured but none has delivered "
                "yet; press 'Send test' in Settings → Alert channels; channels: " + listing
            )
        # A working system channel is not the trader's channel: trade alerts are
        # routed per user, and a live-account owner with no channel of their own
        # had 31 alerts queued for days while this check passed.
        from app.services.exchanges.kite import accounts as kite_accounts

        kite_accounts.bootstrap()
        owners = sorted({str(a.user_id) for a in kite_accounts.live_accounts()
                         if not getattr(a, "is_paper", True) and getattr(a, "user_id", "")})
        unreached = [u for u in owners if not any(
            c["critical_capable"] and c["last_success_ms"] for uid, c in rows if uid == u)]
        if unreached:
            return False, (
                f"live-account owner(s) {', '.join(unreached)} have no verified CRITICAL channel "
                "of their own, so their trade alerts are not delivered; sign in as that user, "
                "add a channel in Settings → Alert channels and press 'Send test'; channels: " + listing
            )
        from app.services.notifications import telegram_lifecycle
        from app.services.notifications.channels import _telegram_destinations

        stuck = []
        for uid in owners:
            targets, legacy = _telegram_destinations(uid)
            if not targets and not legacy:
                continue  # no Telegram here; the queue waits for one and other channels carry the alerts
            q = telegram_lifecycle.pending_summary(uid)
            if q.get("readable") is False:
                return None, f"the trade-alert queue for {uid} could not be read"
            if q.get("pending") and int(q.get("oldest_age_s") or 0) > 900:
                stuck.append(f"{uid}: {q['pending']} queued, oldest {int(q['oldest_age_s']) // 60} min")
        if stuck:
            return False, "Telegram trade alerts are not being delivered (" + "; ".join(stuck) + "); channels: " + listing
        return True, f"{len(verified)} verified CRITICAL channel(s); channels: {listing}"

    add("broker_flatness", _broker_flatness)
    add("deployment_identity", _deployment_identity)
    add("broker_session", _broker_session)
    add("market_freshness", _market_freshness)
    add("broker_funds", _broker_funds)
    add("backup_age", _backup_age)
    add("restore_check", _restore_check)
    add("safe_mode_state", _safe_mode_state)
    add("execution_control_state", _execution_control_state)
    add("lake_mount", _lake_mount)
    add("network_path", _network_path)
    add("static_egress", _static_egress)
    add("account_binding", _account_binding)
    add("release_certification", _release_certification)
    add("notification_channels", _notification_channels)
    return tuple(checks)


def operator_dashboard(health: HealthReport | None = None) -> dict[str, Any]:
    """The main screen: system status first, then every lane, then exposure."""
    rows = dashboard_rows()
    return {
        "system": (health or compose_health({})).as_dict(),
        "lanes": rows,
        "lanes_originating": [r["lane_key"] for r in rows if r["may_originate"]],
        "lanes_blocked": {
            r["lane_key"]: r["reason"] for r in rows if not r["may_originate"]
        },
    }


def render_dashboard(payload: Mapping[str, Any]) -> str:
    """Plain text for someone who does not read JSON."""
    system = payload["system"]
    lines = [
        "STERLING STATUS",
        "",
        f"{'System':<18}{str(system['overall']).upper()}",
    ]
    advisory = [c for c in system.get("components", []) if c.get("advisory")]
    for component in system.get("components", []):
        if component.get("advisory"):
            continue
        lines.append(
            f"{'  ' + component['name']:<18}{str(component['status']).upper()}"
            + (f"   {component['detail']}" if component["detail"] else "")
        )
    if system.get("missing_components"):
        lines.append(
            f"{'  not reported':<18}{', '.join(system['missing_components'])}"
        )
    if advisory:
        # Shown, never composed into System: research bookkeeping cannot make
        # trading read as RECOVERY_REQUIRED, and cannot hide behind "waived".
        lines.extend(["", "RESEARCH (advisory; does not gate trading)"])
        for component in advisory:
            lines.append(
                f"{'  ' + component['name']:<18}{str(component['status']).upper()}"
                + (f"   {component['detail']}" if component["detail"] else "")
            )

    current = None
    for row in payload["lanes"]:
        if row["strategy"] != current:
            current = row["strategy"]
            lines.extend(["", str(current).upper()])
        mark = "open" if row["may_originate"] else f"blocked ({row['reason']})"
        lines.append(f"  {row['mode']:<16}{str(row['state']).upper():<14}{mark}")

    lines.extend(
        [
            "",
            "New exposure is allowed only when System is NORMAL, live entries are enabled and the lane is open.",
        ]
    )
    return "\n".join(lines)
