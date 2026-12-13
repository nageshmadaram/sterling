"""Account-scoped durable archive of actual emitted manual signal events.
Historical evidence only; never restores positions or authorizes orders.
"""
from datetime import date,datetime,timedelta
from hashlib import sha256
import fcntl,json,os,re,shutil,stat,tempfile
from app.services import stepup_next_observed_history as history

SCHEMA="stepup-unified-signal-history-v1"
KINDS={"ENTRY_INTENT","PAPER_OPEN","EXIT_INTENT","PAPER_CLOSED","ENTRY_CANCELLED","TARGET_EXTENDED","PAPER_UNRESOLVED"}
MAX_BYTES=2*1024*1024
MAX_EVENTS=4096

def directory(scope,create=False):
    if not re.fullmatch(r"[a-f0-9]{24}",scope):
        raise ValueError("invalid scope")
    root=history.state_path("data")
    history._verify_card_path(root)
    if create:
        root.mkdir(parents=True,exist_ok=True)
    for part in ("stepup-unified-signal-history",scope):
        root=root/part
        if create:
            root.mkdir(mode=0o700,exist_ok=True)
        history._verify_card_path(root)
        st=root.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
            raise ValueError("unsafe signal history directory")
    return root

def empty(day,scope):
    return dict(schema=SCHEMA,session_date=day,scope=scope,events=[],reason="NO_RECORDED_ADOPTED_SIGNALS",
                capacity_reached=False,live_execution=False,active_state_restorable=False)

def normalize(event,day):
    if not isinstance(event,dict) or event.get("policy")!="unified" or event.get("kind") not in KINDS or event.get("live_execution") is not False:
        raise ValueError("invalid lifecycle event")
    stamp=event["receipt_ms"]
    ident=event["signal_id"]
    if (type(stamp) is not int or datetime.fromtimestamp(stamp/1000,history.IST).date().isoformat()!=day
            or not isinstance(ident,list) or len(ident)!=2 or not isinstance(ident[0],str)
            or not 0<len(ident[0])<=256 or type(ident[1]) is not int or ident[1]<=0):
        raise ValueError("invalid event clock or identity")
    result={k:event[k] for k in ("kind","receipt_ms","signal_id")}
    if isinstance(event.get("reason"),str):
        result["reason"]=event["reason"][:256]
    contract=event.get("contract")
    if isinstance(contract,dict):
        result["contract"]={k:contract[k] for k in ("key","side","lot_size") if k in contract}
    if "premium_proxy" in event:
        result["premium_proxy"]=event["premium_proxy"]
    trade=event.get("trade")
    if isinstance(trade,dict):
        result["trade"]={k:trade[k] for k in ("contract","side","quantity","entry_at","exit_at","buy_price_proxy","sell_price_proxy","net","exit_reason") if k in trade}
    raw=json.dumps(result,separators=(",",":"),sort_keys=True,allow_nan=False).encode()
    if len(raw)>8192:
        raise ValueError("oversized lifecycle event")
    result["id"]=sha256(raw).hexdigest()
    return result

def read(path,day,scope):
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:
        return empty(day,scope)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_size>MAX_BYTES:
            raise ValueError("unsafe signal history file")
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("oversized signal history")
    doc=json.loads(raw)
    if (doc.get("schema")!=SCHEMA or doc.get("scope")!=scope or doc.get("session_date")!=day
            or doc.get("live_execution") is not False or doc.get("active_state_restorable") is not False
            or type(doc.get("capacity_reached")) is not bool or not isinstance(doc.get("events"),list)
            or len(doc["events"])>MAX_EVENTS):
        raise ValueError("invalid signal history identity")
    ids=set()
    for e in doc["events"]:
        event=normalize({**e,"policy":"unified","live_execution":False},day)
        if event!=e or e["id"] in ids:
            raise ValueError("invalid stored lifecycle event")
        ids.add(e["id"])
    return doc

def load(scope,day):
    history._day(day)
    try:
        root=directory(scope)
    except FileNotFoundError:
        doc=empty(day,scope)
    else:
        doc=read(root/(day+".json"),day,scope)
    doc.pop("scope",None)
    return doc

def save(scope,day,events):
    history._day(day)
    normalized=[normalize(e,day) for e in events if e.get("kind") in KINDS]
    if not normalized:
        return "NO_ADOPTED_EVENTS"
    root=directory(scope,create=True)
    lock=os.open(root/".history.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        st=os.fstat(lock)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
            raise ValueError("unsafe signal history lock")
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        target=root/(day+".json")
        doc=read(target,day,scope)
        seen={e["id"] for e in doc["events"]}
        changed=False
        used=len(json.dumps(doc,separators=(",",":"),allow_nan=False).encode())
        for e in normalized:
            if e["id"] in seen:
                continue
            increment=len(json.dumps(e,separators=(",",":"),allow_nan=False).encode())+1
            if len(doc["events"])>=MAX_EVENTS or used+increment>MAX_BYTES-1024:
                changed=changed or not doc["capacity_reached"]
                doc["capacity_reached"]=True
                break
            doc["events"].append(e)
            seen.add(e["id"])
            used+=increment
            changed=True
        if not changed:
            return "CAPACITY_REACHED" if doc["capacity_reached"] else "UNCHANGED"
        doc["reason"]=None
        payload=json.dumps(doc,separators=(",",":"),allow_nan=False).encode()
        history._verify_card_path(root)
        if len(payload)>MAX_BYTES or shutil.disk_usage(root).free<history.MIN_FREE+MAX_BYTES:
            return "HISTORY_STORAGE_RESERVE"
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=root,prefix=".history-",delete=False) as out:
                temp=out.name
                out.write(payload)
                out.flush()
                os.fsync(out.fileno())
            history._verify_card_path(root)
            os.replace(temp,target)
            dfd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        finally:
            if temp is not None and os.path.exists(temp):
                os.unlink(temp)
        cutoff=date.fromisoformat(day)-timedelta(days=history.RETENTION_DAYS-1)
        for item in root.iterdir():
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}\.json",item.name) and item.is_file() and not item.is_symlink():
                try:
                    old=date.fromisoformat(item.stem)
                except ValueError:
                    continue
                if old<cutoff:
                    item.unlink()
        return "CAPACITY_REACHED" if doc["capacity_reached"] else "SAVED"
    finally:
        os.close(lock)
