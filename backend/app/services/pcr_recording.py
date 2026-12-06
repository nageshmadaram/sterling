"""Internal, explicitly invoked PCR recorder lifecycle.

The trusted server caller must supply a fresh authorization decision from its
own entitlement/metadata/storage policy. No browser-supplied grant, default
authorization, scheduler registration, public route or broker subscription.
A process restart never resumes an old capture or synthesizes missing frames.
"""
import asyncio
from dataclasses import asdict, dataclass
import json
import time

from app.engines.pcr import passive_stream as tap
from app.engines.pcr.scalp_research import Contract, validate_contract
from app.services import research_workspace as store
from app.services.exchanges.kite import ticker_manager as ticker
from app.services.simulation import identity

MAX_SESSIONS=1024
MAX_MANIFEST_BYTES=32768


@dataclass(frozen=True)
class Grant:
    owner: str
    account: str
    evidence_id: str
    valid_until_ms: int
    extended_allowed: bool
    retention_allowed: bool
    storage_allowed: bool
    contracts: tuple
    stock_tokens: tuple


def now_ms():
    return time.time_ns()//1_000_000


def monotonic_ms():
    return time.monotonic_ns()//1_000_000


def _label(x):
    return isinstance(x,str) and 0<len(x)<=128


def validate_grant(g,owner,account,through_ms):
    if (not isinstance(g,Grant) or (g.owner,g.account)!=(owner,account)
            or not all(_label(x) for x in (owner,account,g.evidence_id))
            or identity.is_sim_uid(owner) or g.extended_allowed is not True
            or g.retention_allowed is not True or g.storage_allowed is not True
            or type(g.valid_until_ms) is not int or g.valid_until_ms<through_ms
            or not isinstance(g.contracts,tuple) or not 1<=len(g.contracts)<=32
            or not isinstance(g.stock_tokens,tuple) or not 1<=len(g.stock_tokens)<=32):
        raise store.ResearchError("Trusted Extended, retention, metadata and storage authorization required")
    cash={}
    for item in g.stock_tokens:
        if not isinstance(item,tuple) or len(item)!=2:
            raise store.ResearchError("Invalid cash token mapping")
        name,token=item
        if not _label(name) or type(token) is not int or token<=0 or name in cash or token in cash.values():
            raise store.ResearchError("Ambiguous cash token mapping")
        cash[name]=token
    options=set()
    for c in g.contracts:
        validate_contract(c)
        if c.account!=account or c.underlying not in cash or c.token in options or c.token in cash.values():
            raise store.ResearchError("Contract scope or token mapping mismatch")
        options.add(c.token)
    if set(cash)!=set(c.underlying for c in g.contracts):
        raise store.ResearchError("Unexpected cash token mapping")
    return sorted(options|set(cash.values()))


def _schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_recording_sessions (
        owner TEXT NOT NULL, account TEXT NOT NULL, capture_id TEXT NOT NULL,
        manifest TEXT NOT NULL, started_ms INTEGER NOT NULL, deadline_ms INTEGER NOT NULL,
        updated_ms INTEGER NOT NULL, state TEXT NOT NULL, reason TEXT,
        PRIMARY KEY(owner,account,capture_id))""")


def _open(g,cid,deadline,*,guard=None):
    raw=json.dumps(asdict(g),sort_keys=True,separators=(",",":"),allow_nan=False)
    if len(raw.encode())>MAX_MANIFEST_BYTES:
        raise store.ResearchError("Recorder manifest too large")
    with store.connection() as conn:
        if guard is not None:guard(conn)
        _schema(conn)
        if conn.execute("SELECT COUNT(*) FROM pcr_recording_sessions").fetchone()[0]>=MAX_SESSIONS:
            raise store.ResearchError("Recorder manifest quota reached")
        if conn.execute("""SELECT 1 FROM pcr_recording_sessions WHERE owner=? AND state='recording'""",(g.owner,)).fetchone():
            raise store.ResearchError("Previous recording requires explicit reconciliation")
        t=now_ms()
        conn.execute("INSERT INTO pcr_recording_sessions VALUES (?,?,?,?,?,?,?,'recording',NULL)",
                     (g.owner,g.account,cid,raw,t,deadline,t))


def _finish(owner,account,cid,state,reason):
    with store.connection() as conn:
        _schema(conn)
        changed=conn.execute("""UPDATE pcr_recording_sessions SET state=?,reason=?,updated_ms=?
            WHERE owner=? AND account=? AND capture_id=? AND state='recording'""",
            (state,reason,now_ms(),owner,account,cid)).rowcount
        if changed!=1:
            raise store.ResearchError("Recording state is no longer writable")


def session(owner,account,cid):
    with store.connection() as conn:
        _schema(conn)
        row=conn.execute("""SELECT manifest,started_ms,deadline_ms,updated_ms,state,reason
            FROM pcr_recording_sessions WHERE owner=? AND account=? AND capture_id=?""",
            (owner,account,cid)).fetchone()
        if not row:
            raise store.ResearchError("Recording unavailable to this account")
        return dict(capture_id=cid,manifest=json.loads(row[0]),started_ms=row[1],
                    deadline_ms=row[2],updated_ms=row[3],state=row[4],reason=row[5],
                    exchange_sequence_verified=False,qualified=False)


def recover_expired(owner,account,*,exclusive_writer_verified=False):
    """Explicit recovery only after deadline plus grace; never claims completeness."""
    if exclusive_writer_verified is not True:
        raise store.ResearchError("Exclusive writer recovery evidence required")
    if owner in tap._taps:
        raise store.ResearchError("In-process capture must be reconciled first")
    with store.connection() as conn:
        _schema(conn)
        return conn.execute("""UPDATE pcr_recording_sessions
            SET state='interrupted',reason='unreconciled process interruption; unflushed data unknown',updated_ms=?
            WHERE owner=? AND account=? AND state='recording' AND deadline_ms<?""",
            (now_ms(),owner,account,now_ms()-60000)).rowcount


async def record(owner,account,*,authorize,duration_ms,flush_interval_ms=1000,capacity=2048,storage_guard=None,on_started=None):
    """Await one bounded recording. No autonomous retries or new subscriptions.

    authorize is a trusted async server callback, not an HTTP request field.
    It must recheck all policy evidence, including the actual provider grant.
    No production implementation of this authority is asserted here.
    """
    if (not callable(authorize) or type(duration_ms) is not int or not 1<=duration_ms<=300000
            or type(flush_interval_ms) is not int or not 100<=flush_interval_ms<=5000):
        raise store.ResearchError("Explicit bounded recording policy required")
    grant=await asyncio.wait_for(authorize(owner,account),timeout=5)
    started_wall=now_ms()
    started_mono=monotonic_ms()
    deadline=started_wall+duration_ms
    tokens=validate_grant(grant,owner,account,deadline)
    started=await ticker.start_pcr_capture(owner,account,tokens,capacity=capacity,duration_ms=duration_ms)
    cid=started["capture_id"]
    opened=False
    def guard(conn):
        if storage_guard is not None:storage_guard(conn)
        row=conn.execute("SELECT state FROM pcr_recording_sessions WHERE owner=? AND account=? AND capture_id=?",(owner,account,cid)).fetchone()
        if row is None or row[0]!="recording" or now_ms()>deadline+5000:
            raise store.ResearchError("Durable capture write fence expired")
    write_kwargs={"guard":guard} if storage_guard is not None else {}
    try:
        await asyncio.to_thread(_open,grant,cid,deadline,**({"guard":storage_guard} if storage_guard is not None else {}))
        opened=True
        if on_started is not None:
            on_started(cid)
        while True:
            await asyncio.sleep(flush_interval_ms/1000)
            current=await asyncio.wait_for(authorize(owner,account),timeout=5)
            validate_grant(current,owner,account,now_ms())
            if abs((now_ms()-started_wall)-(monotonic_ms()-started_mono))>2000:
                raise store.ResearchError("Recorder wall clock discontinuity")
            if current!=grant:
                raise store.ResearchError("Recording authorization or metadata changed")
            state=ticker.pcr_capture_status(owner,account)
            if (state["dropped"] or state["invalid"] or
                    (state["invalidated"] and state["invalidation_reason"]!="deadline") or
                    state["epoch"]!=started["epoch"]+(1 if state["invalidated"] else 0) or
                    (not state["invalidated"] and not state["connected"])):
                raise store.ResearchError("Stream continuity or full-mode evidence failed")
            await ticker.flush_pcr_capture(owner,account,**write_kwargs)
            if state["invalidated"] or monotonic_ms()-started_mono>=duration_ms:
                break
        # Recheck before final flush, including account and retention permission.
        current=await asyncio.wait_for(authorize(owner,account),timeout=5)
        validate_grant(current,owner,account,now_ms())
        if current!=grant:
            raise store.ResearchError("Recording authorization changed")
        final=ticker.pcr_capture_status(owner,account)
        if (final["dropped"] or final["invalid"] or
                (final["invalidated"] and final["invalidation_reason"]!="deadline") or
                final["epoch"]!=started["epoch"]+(1 if final["invalidated"] else 0) or
                (not final["invalidated"] and not final["connected"])):
            raise store.ResearchError("Stream discontinuity during persistence")
        # Freeze ingress before final drain. A deadline or invalidation is
        # never evidence that all expected exchange packets arrived.
        tap.invalidate(owner)
        await ticker.stop_pcr_capture(owner,account,**write_kwargs)
        interrupted=monotonic_ms()-started_mono<duration_ms or final["epoch"]>started["epoch"]+1
        await asyncio.to_thread(_finish,owner,account,cid,"interrupted" if interrupted else "stopped",
                                "bounded ingress ended; completeness unverified")
        return await asyncio.to_thread(session,owner,account,cid)
    except BaseException:
        tap.invalidate(owner)
        # On an authorization or storage fault, do not persist additional
        # unapproved data or retry blindly. Retain bounded RAM for reconciliation.
        if opened:
            try:
                await asyncio.to_thread(_finish,owner,account,cid,"interrupted",
                                        "authorization, stream, storage or cancellation fault")
            except Exception:
                pass  # durable recording state remains unresolved, not successful
        raise
