"""Optional durable operational metadata, never market observations or cards.

A renewable SQLite writer fence distinguishes active jobs from abandoned ones
without assuming a process restart means all workers died. Expired leases
are reconciled on access. No job is automatically resumed.
"""
import hashlib
import json
import time

from app.services import research_workspace as store

LEASE_MS=120000
RETENTION_MS=7*24*60*60*1000
MAX_ROWS=2048
KINDS={"universe_sweep","stream_repeat"}
TERMINAL={"completed","stopped","interrupted"}


def now_ms():
    return time.time_ns()//1000000


def digest(grant):
    return hashlib.sha256(json.dumps(grant,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def _schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_operational_jobs (
        owner TEXT NOT NULL, account TEXT NOT NULL, kind TEXT NOT NULL, id TEXT NOT NULL,
        grant_digest TEXT NOT NULL, started_ms INTEGER NOT NULL, updated_ms INTEGER NOT NULL,
        lease_until_ms INTEGER NOT NULL, planned INTEGER NOT NULL, completed INTEGER NOT NULL,
        state TEXT NOT NULL, ended_ms INTEGER,
        PRIMARY KEY(owner,account,kind,id))""")
    conn.execute("CREATE INDEX IF NOT EXISTS pcr_operational_job_scope ON pcr_operational_jobs(owner,kind,state,started_ms)")


def _reconcile(conn,now):
    conn.execute("""UPDATE pcr_operational_jobs SET state='interrupted',ended_ms=?,updated_ms=?
        WHERE state='running' AND (lease_until_ms<=? OR updated_ms>?)""",(now,now,now,now))
    conn.execute("DELETE FROM pcr_operational_jobs WHERE state!='running' AND ended_ms<?",
                 (now-RETENTION_MS,))


def _enabled(grant):
    if grant.get("retain_job_metadata") is not True:
        raise store.ResearchError("Explicit job metadata retention authorization required")


def open_job(owner,account,kind,jid,grant,planned,write_guard):
    _enabled(grant)
    if (kind not in KINDS or type(planned) is not int or not 1<=planned<=1024
            or not callable(write_guard)):
        raise store.ResearchError("Invalid job metadata scope or writer authorization")
    with store.connection() as conn:
        now=now_ms()
        if now>=grant["valid_until_ms"]:
            raise store.ResearchError("Job metadata grant expired")
        _schema(conn)
        _reconcile(conn,now)
        write_guard(conn)
        if conn.execute("SELECT 1 FROM pcr_operational_jobs WHERE owner=? AND state='running'",(owner,)).fetchone():
            raise store.ResearchError("Another metadata-tracked PCR job has an active writer lease")
        if conn.execute("SELECT COUNT(*) FROM pcr_operational_jobs").fetchone()[0]>=MAX_ROWS:
            raise store.ResearchError("PCR operational metadata quota reached")
        conn.execute("""INSERT INTO pcr_operational_jobs
            VALUES (?,?,?,?,?,?,?,?,?,0,'running',NULL)""",
            (owner,account,kind,jid,digest(grant),now,now,now+LEASE_MS,planned))


def checkpoint(owner,account,kind,jid,grant,completed,write_guard):
    _enabled(grant)
    with store.connection() as conn:
        now=now_ms()
        _schema(conn)
        if now>=grant["valid_until_ms"]:
            raise store.ResearchError("Job metadata grant expired")
        write_guard(conn)
        changed=conn.execute("""UPDATE pcr_operational_jobs
            SET completed=?,updated_ms=?,lease_until_ms=?
            WHERE owner=? AND account=? AND kind=? AND id=? AND grant_digest=?
            AND state='running' AND updated_ms<=? AND lease_until_ms>?
            AND completed<=? AND planned>=?""",
            (completed,now,now+LEASE_MS,owner,account,kind,jid,digest(grant),now,now,completed,completed)).rowcount
        if changed!=1:
            raise store.ResearchError("Job metadata writer fence expired or changed")


def finish(owner,account,kind,jid,grant,state):
    """Close an existing lease; never increase the checkpointed count."""
    if state not in TERMINAL:
        raise store.ResearchError("Invalid terminal job metadata state")
    with store.connection() as conn:
        now=now_ms()
        _schema(conn)
        changed=conn.execute("""UPDATE pcr_operational_jobs SET state=?,ended_ms=?,updated_ms=?
            WHERE owner=? AND account=? AND kind=? AND id=? AND grant_digest=?
            AND state='running' AND updated_ms<=? AND lease_until_ms>?
            AND (?!='completed' OR completed=planned)""",
            (state,now,now,owner,account,kind,jid,digest(grant),now,now,state)).rowcount
        if changed!=1:
            raise store.ResearchError("Job metadata terminal fence expired or coverage incomplete")


def latest(owner,account,kind,grant):
    _enabled(grant)
    with store.connection() as conn:
        now=now_ms()
        _schema(conn)
        _reconcile(conn,now)
        row=conn.execute("""SELECT id,started_ms,updated_ms,planned,completed,state,ended_ms
            FROM pcr_operational_jobs WHERE owner=? AND account=? AND kind=? AND grant_digest=?
            ORDER BY started_ms DESC,id DESC LIMIT 1""",(owner,account,kind,digest(grant))).fetchone()
        if row is None:return None
        return {"version":"pcr-job-metadata-v1","account_id":account,"kind":kind,
                "job_id":row[0],"started_ms":row[1],"updated_ms":row[2],"planned":row[3],
                "checkpointed":row[4],"state":row[5],"ended_ms":row[6],
                "automatic_restart":False,"contains_market_data":False}
