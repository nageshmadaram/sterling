"""Durable paper-only research jobs over immutable historical input.

A lease fences publication, not CPU execution: an expired worker may still
finish pure computation, but it cannot overwrite a newer attempt or reset.
"""
from __future__ import annotations
import asyncio
import logging
from uuid import uuid4

from app.core.async_work import run_blocking
from app.engines.ema_trend.config import EmaTrendConfig, canonical_mode, stable_id
from app.engines.ema_trend.contracts import Bar
from app.engines.ema_trend.dataset import pair_manifest
from app.engines.ema_trend.config import PROFILES
from . import repository as repo, config_store
from .provenance import replay_execution_identity as source_identity

log = logging.getLogger(__name__)
_tasks: dict[str, asyncio.Task] = {}
LEASE_MS = 120_000
HEARTBEAT_SECONDS = 15
MAX_ATTEMPTS = 3
MAX_LOCAL_JOBS = 2


def _claim(uid: str, ident: str, token: str) -> dict | None:
    """Claim pending or expired work under one durable write transaction."""
    source = source_identity()["runtime_source_sha256"]
    with repo.transaction() as conn:
        row = repo._load(conn, uid, "run", ident)
        if row is None or row["status"] not in {"QUEUED", "RUNNING"}:
            return None
        now = repo.now_ms()
        if row["status"] == "RUNNING" and row.get("lease_until_ms", 0) > now:
            return None
        if row.get("execution_source_sha256") != source:
            repo._put(conn, uid, "run", ident, {
                **row, "status": "FAILED", "error": "REPLAY_SOURCE_CHANGED_OR_UNVERIFIED",
                "finished_ms": now, "lease_token": None, "lease_until_ms": 0,
            }, row["revision"])
            return None
        attempts = row.get("attempts", 0)
        if attempts >= MAX_ATTEMPTS:
            repo._put(conn, uid, "run", ident, {
                **row, "status": "FAILED", "error": "REPLAY_RETRY_LIMIT_EXCEEDED",
                "finished_ms": now, "lease_token": None, "lease_until_ms": 0,
            }, row["revision"])
            return None
        return repo._put(conn, uid, "run", ident, {
            **row, "status": "RUNNING", "attempts": attempts + 1,
            "lease_token": token, "heartbeat_ms": now,
            "lease_until_ms": now + LEASE_MS,
        }, row["revision"])


def _owned_update(uid: str, ident: str, token: str, changes: dict) -> bool:
    """Check ownership and expiry within the same transaction as publication."""
    with repo.transaction() as conn:
        row = repo._load(conn, uid, "run", ident)
        now = repo.now_ms()
        if (row is None or row["status"] != "RUNNING"
                or row.get("lease_token") != token
                or row.get("lease_until_ms", 0) <= now):
            return False
        repo._put(conn, uid, "run", ident, {**row, **changes}, row["revision"])
        return True


def _heartbeat(uid: str, ident: str, token: str) -> bool:
    now = repo.now_ms()
    return _owned_update(uid, ident, token, {
        "heartbeat_ms": now, "lease_until_ms": now + LEASE_MS,
    })


def _finish(uid: str, ident: str, token: str, changes: dict) -> bool:
    return _owned_update(uid, ident, token, {
        **changes, "finished_ms": repo.now_ms(),
        "lease_token": None, "lease_until_ms": 0,
    })


def cancel(uid: str, ident: str) -> dict:
    """Cancel publication durably; already-terminal history stays immutable."""
    repo.owner(uid)
    with repo.transaction() as conn:
        row = repo._load(conn, uid, "run", ident)
        if row is None:
            raise repo.NotFound("run not found")
        if row["status"] not in {"QUEUED", "RUNNING"}:
            return row
        return repo._put(conn, uid, "run", ident, {
            **row, "status": "CANCELLED", "error": "CANCELLED_BY_OWNER",
            "finished_ms": repo.now_ms(), "lease_token": None, "lease_until_ms": 0,
        }, row["revision"])


def _compute(uid: str, ident: str, row: dict) -> dict:
    from app.engines.ema_trend.backtest import run_replay
    config = EmaTrendConfig.model_validate(row["config"])
    if row.get("config_hash") != config.config_hash:
        raise ValueError("REPLAY_CONFIG_HASH_MISMATCH")
    bars = [Bar.model_validate(b) for b in row["bars"]]
    context = [Bar.model_validate(b) for b in row["context_bars"]]
    manifest = pair_manifest(row["symbol"], PROFILES[row["mode"]].signal_minutes,
                             PROFILES[row["mode"]].context_minutes, bars, context)
    if manifest != row["dataset_manifest"]:
        raise ValueError("REPLAY_DATASET_MANIFEST_MISMATCH")
    return run_replay(row["symbol"], row["mode"], bars, context, config,
                      uid=f"replay:{uid}", run_id=ident, instrument_meta=row.get("instrument"))


async def _run(uid: str, ident: str):
    token = uuid4().hex
    row = await run_blocking(_claim, uid, ident, token)
    if row is None:
        return
    work = asyncio.create_task(asyncio.to_thread(_compute, uid, ident, row))
    owned = True
    try:
        while not work.done():
            await asyncio.wait({work}, timeout=HEARTBEAT_SECONDS)
            if not work.done() and owned:
                try:
                    owned = await run_blocking(_heartbeat, uid, ident, token)
                except Exception:
                    owned = False
                    log.exception("EMA replay lease renewal unavailable: %s", ident)
        # Computation and durable publication are distinct failure domains.
        # In particular, a database exception after a possible commit must
        # never cause a second write changing COMPLETED to FAILED.
        try:
            result = work.result()
        except Exception as exc:
            changes = {"status":"FAILED","error":str(exc)}
        else:
            changes = {"status":"COMPLETED","result":result}
        if owned:
            try:
                await run_blocking(_finish, uid, ident, token, changes)
            except Exception:
                log.exception("EMA replay result publication uncertain: %s", ident)
                # Leave durable state untouched. A successful commit is
                # terminal; otherwise lease expiry permits fenced recovery.
    except asyncio.CancelledError:
        # to_thread cancellation cannot stop its worker. Drain the pure
        # computation before relinquishing the local CPU slot; never publish.
        try:
            await asyncio.shield(work)
        except Exception:
            log.debug("Cancelled EMA replay computation ended with error", exc_info=True)
        raise
    finally:
        if not work.done():
            work.cancel()


def _schedule(uid: str, ident: str) -> bool:
    if ident in _tasks or len(_tasks) >= MAX_LOCAL_JOBS:
        return False
    task = asyncio.create_task(_run(uid, ident), name=f"ema-trend-replay-{ident}")
    _tasks[ident] = task

    def finished(done):
        if _tasks.get(ident) is done:
            _tasks.pop(ident, None)
        if not done.cancelled() and done.exception() is not None:
            log.error("EMA replay task %s failed: %s", ident, done.exception())

    task.add_done_callback(finished)
    return True


def _recoverable() -> list[tuple[str, str]]:
    with repo.read_only() as conn:
        rows = conn.execute("""
            SELECT owner_uid,id FROM ema_trend_documents
            WHERE kind='run' AND (status='QUEUED' OR
              (status='RUNNING' AND
               COALESCE(json_extract(data_json,'$.lease_until_ms'),0)<=?))
            ORDER BY updated_ms,id LIMIT 100
        """, (repo.now_ms(),)).fetchall()
    return [(r[0], r[1]) for r in rows]


async def recover() -> None:
    if len(_tasks) >= MAX_LOCAL_JOBS:
        return
    for uid, ident in await run_blocking(_recoverable):
        if len(_tasks) >= MAX_LOCAL_JOBS:
            break
        _schedule(uid, ident)


def start(uid: str, symbol: str, mode: str, bars: list[Bar], context_bars: list[Bar],
          expected_config_revision: int):
    current=config_store.get(uid)
    if current["revision"]!=expected_config_revision:
        raise repo.Conflict("STALE_CONFIG_REVISION")
    mode=canonical_mode(mode)
    cfg=EmaTrendConfig.model_validate(current["config"])
    if mode not in cfg.modes or symbol not in cfg.symbols:
        raise ValueError("REPLAY_OUTSIDE_CONFIG_SCOPE")
    try:
        instrument_meta=repo.get(uid,"tape",f"{symbol}:{mode}:signal").get("instrument")
    except repo.NotFound:
        instrument_meta=None
    if symbol.split(":")[0] not in {"NSE","BSE"} and not instrument_meta:
        raise ValueError("DERIVATIVE_REPLAY_REQUIRES_RECORDED_INSTRUMENT_METADATA")
    source = source_identity()["runtime_source_sha256"]
    ident=stable_id(uid,"replay",mode,symbol,cfg.config_hash,instrument_meta,source,
                    [b.model_dump(mode="json") for b in bars], [b.model_dump(mode="json") for b in context_bars])
    try:
        existing = repo.get(uid,"run",ident)
    except repo.NotFound:
        existing = None
    if existing is not None:
        if existing["status"] == "QUEUED":
            _schedule(uid, ident)
        return existing
    document = {"status":"QUEUED","mode":mode,"symbol":symbol,
        "instrument":instrument_meta,
        "config":cfg.model_dump(mode="json"),"config_revision":expected_config_revision,
        "config_hash":cfg.config_hash,
        "bars":[b.model_dump(mode="json") for b in bars],
        "context_bars":[b.model_dump(mode="json") for b in context_bars],
        "dataset_manifest":pair_manifest(symbol,PROFILES[mode].signal_minutes,PROFILES[mode].context_minutes,bars,context_bars),
        "tenant_kind":"REPLAY","live_capable":False,
        "execution_source_sha256":source,"attempts":0}
    try:
        row = repo.put(uid,"run",ident,document,0)
    except repo.Conflict:
        row = repo.get(uid,"run",ident)
    if row["status"] == "QUEUED":
        _schedule(uid, ident)
    return row



def retry(uid: str, ident: str) -> dict:
    """Create one idempotent child of a failed/cancelled immutable run.

    Do not reset a terminal row or replay old inputs under changed code.
    Explicit resubmission is required if the execution fingerprint changed.
    """
    from .original_policy import require_original
    repo.owner(uid)
    source = source_identity()["runtime_source_sha256"]
    with repo.transaction() as conn:
        parent = repo._load(conn, uid, "run", ident)
        if parent is None:
            raise repo.NotFound("run not found")
        require_original(parent["mode"])
        if parent["status"] not in {"FAILED", "CANCELLED"}:
            raise repo.Conflict("REPLAY_RETRY_REQUIRES_TERMINAL_FAILURE")
        if parent.get("execution_source_sha256") != source:
            raise repo.Conflict("REPLAY_SOURCE_CHANGED_RESUBMIT_REQUIRED")
        required = ("config", "config_hash", "config_revision", "bars", "context_bars",
                    "dataset_manifest", "symbol", "mode")
        if any(key not in parent for key in required):
            raise repo.Conflict("REPLAY_FROZEN_INPUTS_UNAVAILABLE")
        child_id = stable_id(uid, "replay_retry", ident, parent["revision"], source)
        child = repo._load(conn, uid, "run", child_id)
        if child is not None:
            return child
        document = {key: parent[key] for key in required}
        document.update(instrument=parent.get("instrument"), status="QUEUED",
                        tenant_kind="REPLAY", live_capable=False, attempts=0,
                        execution_source_sha256=source, retry_of=ident,
                        retry_of_revision=parent["revision"])
        return repo._put(conn, uid, "run", child_id, document, 0)


async def recovery_loop() -> None:
    """Recovery must not wait for unrelated broker/tenant management I/O."""
    while True:
        try:
            await recover()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("EMA replay recovery failed")
        await asyncio.sleep(10)
