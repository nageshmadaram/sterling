"""Operational (non-strategy) endpoints for the frozen Snapback prospective runtime."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.core.auth import UserContext, get_current_user, require_admin

from app.services.snapback_family_ops import (
    get_family_evidence_verdict,
    new_trades_halted,
    set_new_trades_halted,
)
from app.services.snapback_health import get_prospective_health

log = logging.getLogger(__name__)

router = APIRouter(tags=["snapback-ops"])


@router.get("/health/live")
async def health_live() -> dict:
    """Liveness only: this process is answering. Deliberately does no I/O.

    A liveness probe that touches the database restarts the process when the
    database is slow, which is the worst possible moment to lose in-memory state.
    """
    from app.core.runtime_identity import running_sha

    # The startup SHA is in memory: the release publisher compares it with the UI.
    return {"alive": True, "checked_at": datetime.now(timezone.utc).isoformat(),
            "backend_sha": running_sha()}


#: Preflight shells out (ntp, git), stats disks and opens SQLite: 0.1-1 s of blocking
#: work. The route is unauthenticated (a start script/supervisor has no credential),
#: so it must neither run on the event loop - it would stall order handling and the
#: tick reader - nor be re-run on every hit. A sync handler runs in the threadpool; the
#: lock makes concurrent callers share one run and a short TTL absorbs polling.
_READY_TTL_S = 5.0
_ready_lock = threading.Lock()
_ready_cache: dict = {"at": 0.0, "body": None, "passed": None}


@router.get("/health/ready")
def health_ready(response: Response) -> dict:
    """Readiness: may this process produce evidence right now.

    Not ready is a normal state, not an error, so it answers 503 rather than
    raising: the supervisor must back off, not restart.
    """
    from app.services.snapback_preflight import run_preflight

    with _ready_lock:
        now = time.monotonic()
        if _ready_cache["body"] is None or now - float(_ready_cache["at"]) > _READY_TTL_S:
            result = run_preflight()
            _ready_cache.update(
                at=time.monotonic(),
                body={"ready": result.passed, **result.as_dict()},
                passed=bool(result.passed),
            )
        body, passed = dict(_ready_cache["body"]), _ready_cache["passed"]
    if not passed:
        response.status_code = 503
    return body



def _reconciliation_view() -> dict:
    """The last reconciliation result. Never run live on a page load."""
    try:
        from app.services.snapback_reconciliation import latest_reconciliation

        snapshot = latest_reconciliation()
        if snapshot is None:
            # Unknown is not clean.
            return {"clean": None, "mismatches": []}
        payload = snapshot.as_dict()
        return {"clean": payload["clean"], "mismatches": payload["mismatches"]}
    except Exception:
        return {"clean": None, "mismatches": []}


def _allocated_capital():
    """Declared capital for the deployment-global prospective runtime.

    snapback_runner.run_forever() calls tick() with its intentional default-user
    identity, so the operations surface must report that same frozen runtime
    config rather than the administrator viewing the page.
    """
    try:
        from app.services.snapback import get_config

        capital = float(getattr(get_config("default"), "capital_inr", 0) or 0)
        return capital or None
    except Exception:
        return None


@router.get("/snapback/prospective/health")
def prospective_health() -> dict:  # sync: blocking SQLite/subprocess probes run in the threadpool
    """Return server-truth health of the prospective paper runtime.

    A failing probe is reported as HALTED with HTTP 503; it is never converted
    into a green response.
    """
    try:
        return get_prospective_health()
    except Exception as exc:
        log.exception("Snapback prospective health probe failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail={
                "status": "HALTED",
                "healthy": False,
                "unresolved_errors": ["health_probe_failed"],
                "error": str(exc),
                "generated_at": datetime.now(timezone.utc).isoformat(),
            },
        )


@router.get("/snapback/family/operations")
async def family_operations(user: UserContext = Depends(require_admin)) -> dict:
    """The Family Operations surface: health, mode, evidence, exposure and risk.

    Deliberately carries no strategy controls, and reports unknown economics as null
    rather than as zero.
    """
    try:
        health = get_prospective_health()
    except Exception as exc:
        log.exception("Family operations: health probe failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail={
                "system_status": "HALTED",
                "mode": "HALTED",
                "strategy": "Snapback 1.0.5",
                "evidence": "INCONCLUSIVE",
                "live_blocked": True,
                "error": str(exc),
                "generated_at": datetime.now(timezone.utc).isoformat(),
            },
        )

    try:
        evidence = get_family_evidence_verdict()
    except Exception as exc:
        log.warning("Family operations: evidence verdict unavailable: %s", exc)
        evidence = {"verdict": "INCONCLUSIVE", "net_pnl": None}

    verdict = str(evidence.get("verdict") or "INCONCLUSIVE")
    halted = new_trades_halted()
    status = str(health.get("status") or "HALTED")

    return {
        "system_status": "HALTED" if halted else status,
        "mode": "HALTED" if halted else str(health.get("mode") or "PAPER"),
        "strategy": "Snapback 1.0.5",
        "runtime_sha": health.get("runtime_sha"),
        "strategy_manifest": health.get("strategy_manifest"),
        "evidence": verdict,
        "evidence_missing_requirements": evidence.get("missing_requirements", []),
        "broker_connected": bool(health.get("broker_connected")),
        "market_data_fresh": bool(health.get("market_data_fresh")),
        "runner_alive": bool(health.get("runner_alive")),
        # Unknown backup state is UNKNOWN, never a reassuring true.
        "backup_ok": health.get("backup_ok"),
        "alert_transport_configured": bool(health.get("alert_transport_configured", False)),
        "last_report": health.get("last_eod_cycle"),
        # Unknown economics stay unknown; never a fabricated zero.
        "allocated_capital": _allocated_capital(),
        # Expectancy per trade and cumulative P&L are different numbers; do not
        # label one as the other. Exposure is rupees, not a position count.
        "cumulative_net_pnl": evidence.get("cumulative_net_pnl"),
        "mean_net_pnl_per_trade": evidence.get("net_pnl"),
        "current_exposure_inr": evidence.get("current_exposure_inr"),
        "open_positions_count": int(health.get("open_positions") or 0),
        "observed_sessions": evidence.get("total_sessions"),
        "completed_trades": evidence.get("completed_trades"),
        "build_sha": health.get("build_sha"),
        "exit_pending": int(health.get("exit_pending") or 0),
        "drawdown_pct": None,
        "new_trades_halted": halted,
        # LIVE stays blocked until the authoritative gate says PASSED.
        "live_blocked": verdict != "PASSED" or halted,
        "reconciliation_clean": _reconciliation_view().get("clean"),
        "reconciliation_mismatches": _reconciliation_view().get("mismatches", []),
        "unresolved_errors": health.get("unresolved_errors", []),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.post("/snapback/family/stop-new-trades")
async def family_stop_new_trades(
    reason: str = "family stop switch",
    user: UserContext = Depends(require_admin),
) -> dict:
    """STOP ALL NEW TRADES. Halts new entries; exits and reconciliation continue."""
    set_new_trades_halted(True, reason=f"{reason} (actor={user.user_id})")
    return {
        "actor": user.user_id,
        "new_trades_halted": True,
        "exits_still_processed": True,
        "reconciliation_still_processed": True,
        "state_preserved": True,
        "reason": reason,
        "changed_at": datetime.now(timezone.utc).isoformat(),
    }


@router.post("/snapback/family/resume-new-trades")
async def family_resume_new_trades(
    reason: str = "family resume",
    user: UserContext = Depends(require_admin),
) -> dict:
    """Release the stop switch. Live entries still require the authoritative gate."""
    set_new_trades_halted(False, reason=f"{reason} (actor={user.user_id})")
    return {
        "actor": user.user_id,
        "new_trades_halted": False,
        "reason": reason,
        "changed_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/ops/runtime")
async def ops_runtime(request: Request) -> dict:
    """What only the running process knows, for the start/stop sequence.

    `sterlingctl start` has to answer three questions no other process can:
    whether the broker session is live and bound to the account we are supposed
    to be trading, what the tick socket is subscribed to, and when the last tick
    actually arrived. Everything else in the sequence is durable state a command
    line can read for itself.

    Loopback only. The reply names an account and a subscription set — not a
    secret, but not something to serve to a network either — and this endpoint
    carries no authentication precisely so that a start script does not need a
    credential to ask whether the service came up. The two must go together.

    Every field is tri-state. `null` means the question could not be answered,
    and the caller is required to treat that as a blocker rather than as a no.
    """
    client_host = (request.client.host if request.client else "") or ""
    if client_host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=404, detail="Not Found")

    broker: dict = {"connected": None, "account_id": None,
                    "bound_client_id": None, "binding_matches": None, "detail": ""}
    feed: dict = {"connected": None, "subscribed": None, "last_tick_ms": None}

    binding_readable = False
    try:
        from app.services.account_binding_service import active_binding

        binding = active_binding()
        binding_readable = True
        broker["bound_client_id"] = getattr(binding, "client_id", None) if binding else None
    except Exception as exc:  # noqa: BLE001
        broker["detail"] = f"binding unreadable: {exc}"

    bound_account = None
    try:
        from app.services.exchanges.kite import accounts as kite_accounts

        accounts = list(kite_accounts.all_accounts())
        bound = str(broker["bound_client_id"] or "").strip()
        if bound:
            matches = [
                account
                for account in accounts
                if str(
                    getattr(account, "kite_user_id", "")
                    or getattr(account, "id", "")
                ).strip() == bound
            ]
            if len(matches) != 1:
                broker["connected"] = False if not matches else None
                broker["binding_matches"] = False if not matches else None
                broker["detail"] = (
                    f"active binding {bound} matched {len(matches)} configured "
                    "Kite accounts"
                )
            else:
                bound_account = matches[0]
                account_id = str(
                    getattr(bound_account, "kite_user_id", "")
                    or getattr(bound_account, "id", "")
                ).strip()
                broker["account_id"] = account_id
                broker["binding_matches"] = account_id == bound
                is_live = getattr(bound_account, "is_paper", None) is False
                broker["connected"] = bool(
                    getattr(bound_account, "connected", False) and is_live
                )
                if not is_live:
                    broker["detail"] = (
                        f"bound account {bound} is not an explicit live account"
                    )
                elif not getattr(bound_account, "connected", False):
                    broker["detail"] = f"bound account {bound} is not connected"
        elif binding_readable:
            broker["connected"] = False
            broker["detail"] = broker["detail"] or "no active broker binding"
        # else: the binding could not be read. "No binding" and "could not look"
        # are different answers; connected stays null and the detail says why.
    except Exception as exc:  # noqa: BLE001
        broker["connected"] = None
        broker["detail"] = f"broker state unreadable: {exc}"

    try:
        from app.services.exchanges.kite import ticker_manager

        bound_uid = (
            str(getattr(bound_account, "user_id", "") or "").strip()
            if bound_account is not None
            else ""
        )
        statuses = (
            [ticker_manager.status(bound_uid)]
            if bound_uid
            else []
        )
        if statuses:
            feed["connected"] = any(s.get("connected") for s in statuses)
            subscribed: set = set()
            for status in statuses:
                subscribed.update(status.get("subscribed") or [])
            feed["subscribed"] = sorted(subscribed)
            feed["last_tick_ms"] = max((int(s.get("last_tick_ms") or 0) for s in statuses),
                                       default=0)
        elif broker["connected"] is not None:
            feed["connected"] = False
            feed["subscribed"] = []
            feed["last_tick_ms"] = 0
        # else: the broker state is unknown, so nothing can be said about its feed.
    except Exception as exc:  # noqa: BLE001
        feed["detail"] = f"ticker state unreadable: {exc}"

    # Ticks outside a trading session are subscription snapshots, never "fresh".
    try:
        from app.services.kite_engine.market_hours import is_management_session, tick_is_fresh

        feed["session_open"] = bool(is_management_session())
        feed["fresh"] = (tick_is_fresh(int(feed["last_tick_ms"] or 0))
                         if feed.get("last_tick_ms") is not None else None)
    except Exception:  # noqa: BLE001
        feed["session_open"] = None
        feed["fresh"] = None

    try:
        from app.services.snapback_health import evidence_runner_state

        evidence_runner = evidence_runner_state()
    except Exception as exc:  # noqa: BLE001
        evidence_runner = {"state": None, "detail": f"unreadable: {type(exc).__name__}"}

    funds = await _bound_account_funds(bound_account, broker.get("connected"))

    return {"broker": broker, "feed": feed, "funds": funds, "evidence_runner": evidence_runner,
            "checked_at": datetime.now(timezone.utc).isoformat()}


_FUNDS_CACHE: dict = {}
_FUNDS_TTL_S = 300.0


async def _bound_account_funds(account, connected) -> dict:
    """Broker cash for the bound account, read from Kite at most every 5 minutes.

    Doctor's allocation check reads the configured capital, which said ₹50,000
    while the account was ₹6,342 in debit and every entry was refused. Only the
    running process holds a broker session, so it answers. `available_inr` null
    means it could not be read.
    """
    import time as _time

    out: dict = {"available_inr": None, "net_inr": None, "observed_ms": None, "detail": ""}
    if account is None or connected is not True:
        out["detail"] = "no connected live broker account"
        return out
    key = str(getattr(account, "id", ""))
    hit = _FUNDS_CACHE.get(key)
    if hit and _time.time() - hit[0] < _FUNDS_TTL_S:
        return dict(hit[1])
    try:
        from app.services.exchanges.kite import accounts as kite_accounts

        client = await kite_accounts.acquire_client(account)
        margins = await client.get_margins("equity") or {}
        avail = margins.get("available") or {}
        out.update({
            "available_inr": float(avail.get("live_balance") or avail.get("cash") or 0.0),
            "net_inr": float(margins.get("net") or 0.0),
            "observed_ms": int(_time.time() * 1000),
        })
        _FUNDS_CACHE[key] = (_time.time(), dict(out))
    except Exception as exc:  # noqa: BLE001
        out["detail"] = f"margins unreadable: {type(exc).__name__}: {exc}"
    return out
