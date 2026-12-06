"""Persistent, frozen-rule chronological continuation study.

This is a fixed split, not an optimizer, purged walk-forward trainer, or proof
that the operator has never seen the test period. No broker or order access.
"""
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import time

from app.engines.pcr import continuation_batch, continuation, sampled_replay, archive_evidence, recorder, receipt_ablation, matched_retention, b0_experiment, six_principles, prospective_study
from app.services import research_workspace as store
from app.services.kite_engine import market_hours

VERSION = "pcr-frozen-continuation-study-v1"
MAX_STUDIES = 128
MAX_ACCOUNT_BYTES = 8*1024*1024
MAX_TOTAL_BYTES = 32*1024*1024
MAX_RECORD_BYTES = 256*1024
FOLDS = ("train","validation","test")


def now_ms():
    return time.time_ns()//1_000_000


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)


def digest(raw):
    return sha256(raw.encode("utf-8")).hexdigest()


def implementation():
    # Freeze the implemented comparator and session policy, not just labels.
    modules=(continuation_batch,continuation,sampled_replay,archive_evidence,market_hours,recorder,store,receipt_ablation,matched_retention,b0_experiment,six_principles,prospective_study)
    hashes={m.__name__:sha256(Path(m.__file__).read_bytes()).hexdigest() for m in modules}
    hashes[__name__]=sha256(Path(__file__).read_bytes()).hexdigest()
    return {"version":VERSION,"calendar_policy":market_hours.POLICY_VERSION,
            "module_sha256":hashes}


def _schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS pcr_frozen_studies (
        owner TEXT NOT NULL, account TEXT NOT NULL, id TEXT NOT NULL,
        manifest TEXT NOT NULL, created_ms INTEGER NOT NULL,
        result TEXT, result_digest TEXT, completed_ms INTEGER,
        PRIMARY KEY(owner,account,id))""")


def _quota(conn,owner,account,extra,creating=False):
    n,used=conn.execute("""SELECT COUNT(*),COALESCE(SUM(LENGTH(CAST(manifest AS BLOB))
        +COALESCE(LENGTH(CAST(result AS BLOB)),0)),0) FROM pcr_frozen_studies
        WHERE owner=? AND account=?""",(owner,account)).fetchone()
    total=conn.execute("""SELECT COALESCE(SUM(LENGTH(CAST(manifest AS BLOB))
        +COALESCE(LENGTH(CAST(result AS BLOB)),0)),0) FROM pcr_frozen_studies""").fetchone()[0]
    if (creating and n>=MAX_STUDIES) or used+extra>MAX_ACCOUNT_BYTES or total+extra>MAX_TOTAL_BYTES or extra>MAX_RECORD_BYTES:
        raise store.ResearchError("Frozen study quota reached; existing evidence preserved")


def ranges(plan):
    try:
        spans={k:(date.fromisoformat(plan[k+"_from"]),date.fromisoformat(plan[k+"_to"])) for k in FOLDS}
        expiry=date.fromisoformat(plan["expiry"])
        embargo=plan["embargo_days"]
        a,b,c=(spans[k] for k in FOLDS)
        if (type(embargo) is not int or not 1<=embargo<=7 or any(x>y for x,y in spans.values())
                or (b[0]-a[1]).days<=embargo or (c[0]-b[1]).days<=embargo
                or not 0<=(c[1]-a[0]).days<=30 or c[1]>expiry):
            raise ValueError()
    except (ValueError,KeyError,TypeError):
        raise store.ResearchError("Three ordered non-overlapping date folds, explicit embargo and maximum 31-day span required") from None
    return spans


def _read(conn,owner,account,identity):
    row=conn.execute("""SELECT manifest,created_ms,result,result_digest,completed_ms
        FROM pcr_frozen_studies WHERE owner=? AND account=? AND id=?""",(owner,account,identity)).fetchone()
    if row is None:
        raise store.ResearchError("Frozen study unavailable to this account")
    if (digest(row[0])!=identity or (row[2] is None)!=(row[3] is None)
            or (row[2] is None)!=(row[4] is None)
            or (row[2] is not None and (digest(row[2])!=row[3] or row[4]<row[1]))):
        raise store.ResearchError("Frozen study integrity mismatch")
    return {"id":identity,"account_id":account,"manifest":json.loads(row[0]),"created_ms":row[1],
            "state":"completed" if row[2] is not None else "registered",
            "result":json.loads(row[2]) if row[2] is not None else None,
            "completed_ms":row[4],"qualified":False}


def get(owner,account,identity):
    with store.connection() as conn:
        _schema(conn)
        return _read(conn,owner,account,identity)


def register(owner,account,plan):
    spans=ranges(plan)
    if "cost_low_rupees" in plan or "cost_high_rupees" in plan:
        try:receipt_ablation.costs(plan)
        except sampled_replay.ReplayError as exc:raise store.ResearchError(str(exc)) from None
    if "b0_comparisons" in plan and "b0_policy" not in plan:
        raise store.ResearchError("Selection/exit comparison requires frozen B0 policy")
    if "b0_policy" in plan:
        try:
            b0_experiment.validate(plan["b0_policy"])
            receipt_ablation.costs(plan)
            if "b0_comparisons" in plan:b0_experiment.validate_comparisons(plan["b0_comparisons"])
        except sampled_replay.ReplayError as exc:raise store.ResearchError(str(exc)) from None
    if not 1<=plan["min_delay_ms"]<=plan["max_entry_delay_ms"]<=plan["max_gap_ms"]:
        raise store.ResearchError("Invalid entry delay bounds")
    store.symbol(plan["underlying"])
    if plan["exchange"] not in ("NFO","BFO"):
        raise store.ResearchError("Invalid study venue")
    manifest={"implementation":implementation(),"plan":plan,"qualified":False}
    raw=canonical(manifest)
    identity=digest(raw)
    with store.connection() as conn:
        _schema(conn)
        if not conn.execute("SELECT 1 FROM pcr_frozen_studies WHERE owner=? AND account=? AND id=?",
                            (owner,account,identity)).fetchone():
            created=now_ms()
            try:prospective_study.validate_registration(plan,created,store.IST)
            except ValueError as exc:raise store.ResearchError(str(exc)) from None
            _quota(conn,owner,account,len(raw.encode("utf-8")),creating=True)
            conn.execute("INSERT INTO pcr_frozen_studies VALUES (?,?,?,?,?,NULL,NULL,NULL)",
                         (owner,account,identity,raw,created))
        return _read(conn,owner,account,identity)


def _dataset(owner,account,plan,spans):
    first,last=spans["train"][0],spans["test"][1]
    lo=int(datetime.combine(first,datetime.min.time(),tzinfo=store.IST).timestamp()*1000)
    hi=int(datetime.combine(last+timedelta(days=1),datetime.min.time(),tzinfo=store.IST).timestamp()*1000)
    with store.connection() as conn:
        rows=conn.execute("""SELECT id,asof,payload FROM research_snapshots WHERE owner=? AND account=?
            AND symbol=? AND exchange=? AND kind='chain' AND asof>=? AND asof<? ORDER BY asof,id LIMIT 121""",
            (owner,account,plan["underlying"],plan["exchange"],lo,hi)).fetchall()
        if len(rows)>120:
            raise store.ResearchError("Study exceeds 120 saved captures; no observations silently omitted")
        data=[]
        for row in rows:
            if digest(row["payload"])!=row["id"]:
                raise store.ResearchError("Archive content identity mismatch")
            frame=json.loads(row["payload"])
            if (frame.get("asof_ms")!=row["asof"] or frame.get("kind")!="chain"
                    or frame.get("underlying")!=plan["underlying"] or frame.get("exchange")!=plan["exchange"]):
                raise store.ResearchError("Archive payload scope mismatch")
            data.append((row["id"],frame,recorder.get_receipt(conn,owner,account,row["id"])))
        return data


def run(owner,account,identity):
    record=get(owner,account,identity)
    if record["state"]=="completed":
        return record
    manifest=record["manifest"]
    if manifest["implementation"]!=implementation():
        raise store.ResearchError("Frozen implementation changed; register a new study")
    plan=manifest["plan"]
    spans=ranges(plan)
    # Do not evaluate an unfinished test day.
    if datetime.now(store.IST).date()<=spans["test"][1]:
        raise store.ResearchError("The full test date range must have elapsed")
    data=_dataset(owner,account,plan,spans)
    test_data=[row for row in data if spans['test'][0]<=datetime.fromtimestamp(row[1]['asof_ms']/1000,store.IST).date()<=spans['test'][1]]
    try:
        prospective=prospective_study.evidence(plan,record['created_ms'],test_data,now_ms=now_ms(),timezone=store.IST)
    except ValueError as exc:
        raise store.ResearchError(str(exc)) from None
    rules={k:plan[k] for k in ("expiry","window_size","min_spot_bps","min_imbalance","lots","cost_rupees",
          "target_rupees","stop_rupees","max_gap_ms","min_delay_ms","max_entry_delay_ms")}
    def allowed(stamp,exchange):
        moment=datetime.fromtimestamp(stamp/1000,store.IST)
        return moment.hour*60+moment.minute<930 and market_hours.is_market_open(moment,exchange=exchange,include_special=False)
    folds={}
    assigned=set()
    for name,(start,end) in spans.items():
        selected=[(i,f,r) for i,f,r in data if start<=datetime.fromtimestamp(f["asof_ms"]/1000,store.IST).date()<=end]
        result=continuation_batch.evaluate([f for _,f,_ in selected],session_allowed=allowed,**rules)
        assigned.update(i for i,_,_ in selected)
        folds[name]={"from_date":start.isoformat(),"to_date":end.isoformat(),
                     "snapshot_ids":[i for i,_,_ in selected],"result":result}
        if "cost_low_rupees" in plan:
            folds[name]["ablation"]=receipt_ablation.evaluate(selected,plan,allowed)
        if "b0_policy" in plan:
            folds[name]["b0"]=b0_experiment.evaluate(selected,plan,allowed)
    excluded=[i for i,_,_ in data if i not in assigned]
    result={"version":VERSION,"qualified":False,"folds":folds,"capture_count":len(data),
            "embargo_snapshot_ids":excluded,
            "observations":[{"id":i,"source_ms":f["asof_ms"],"receipt":r} for i,f,r in data],
            "prospective_registration":prospective,
            "receipt_causality_verified":False,"walk_forward_verified":False,
            "unseen_test_verified":False,"performance_verified":False,
            "limitations":["Fixed chronological folds with calendar-day embargo; no tuning or walk-forward fitting",
                           "Original continuation comparison is partial; optional frozen B0 results are reported separately",
                           "Prospective registration checks local plan and receipt chronology, not independent unseen-test access or adequate sample size",
                           "Source-time sampled outcomes; receipt metadata preserved but not used to establish causal fills",
                           "Saved captures only; empty, rejected, censored and unused windows remain explicit"]}
    raw=canonical(result)
    with store.connection() as conn:
        _schema(conn)
        existing=_read(conn,owner,account,identity)
        if existing["state"]=="completed":
            # First committed outcome remains immutable even if captures changed.
            return existing
        _quota(conn,owner,account,len(raw.encode("utf-8")))
        conn.execute("""UPDATE pcr_frozen_studies SET result=?,result_digest=?,completed_ms=?
            WHERE owner=? AND account=? AND id=? AND result IS NULL""",
            (raw,digest(raw),now_ms(),owner,account,identity))
        return _read(conn,owner,account,identity)
