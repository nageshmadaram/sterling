"""Bounded read-only owned evidence export; never prunes or acquires data.

Each page has one SQLite read snapshot. Pages are independent, not an atomic
backup/restore proof. Existing archive-read admission applies; exporting cannot
establish provider rights or authorize future acquisition/retention.
"""
import base64
from contextlib import closing
import hashlib
import json
import sqlite3
import time
from app.services import db, research_workspace as store

VERSION='pcr-archive-export-v1'
MAX_ROWS=16
MAX_BYTES=4*1024*1024
# Fixed identifiers only: no browser table/column names ever enter SQL.
TABLES={
 'snapshots':('research_snapshots',('id',),('payload',)),
 'receipts':('pcr_capture_receipts',('id',),()),
 'streams':('pcr_stream_batches',('capture_id','first_seq'),('payload',)),
 'recordings':('pcr_recording_sessions',('capture_id',),('manifest',)),
 'studies':('pcr_frozen_studies',('id',),('manifest','result')),
 'opportunities':('pcr_opportunity_results',('id',),('payload',)),
}


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)


def digest(raw):
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def _scope(owner,account):
    if not all(isinstance(x,str) and 1<=len(x)<=128 for x in (owner,account)):
        raise store.ResearchError('Owned archive scope required')
    return digest(canonical([owner,account]))


def _cursor(scope,kind,key):
    return base64.urlsafe_b64encode(canonical([VERSION,scope,kind,key]).encode()).decode().rstrip('=')


def _after(cursor,scope,kind,keys):
    if not cursor:return None
    try:
        if not isinstance(cursor,str) or len(cursor)>1024:raise ValueError()
        value=json.loads(base64.b64decode(cursor+'='*(-len(cursor)%4),altchars=b'-_',validate=True))
        if not isinstance(value,list) or len(value)!=4 or value[:3]!=[VERSION,scope,kind]:raise ValueError()
        key=value[3]
        if not isinstance(key,list) or len(key)!=len(keys):raise ValueError()
        for name,x in zip(keys,key):
            if name=='first_seq':
                if type(x) is not int or not 0<x<2**53:raise ValueError()
            elif not isinstance(x,str) or len(x)!=(32 if name=='capture_id' else 64) or any(c not in '0123456789abcdef' for c in x):raise ValueError()
        return key
    except (ValueError,TypeError,UnicodeError):
        raise store.ResearchError('Export cursor does not match this account and evidence type') from None


def _open():
    if not db.is_available():raise store.ResearchUnavailable('Research storage unavailable')
    db._refuse_live_db_under_test()
    return db.open_existing_readonly(db._DB_PATH)


def inventory(owner,account):
    _scope(owner,account)
    try:
        with closing(_open()) as conn:
            conn.execute('BEGIN')
            tables={r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            counts={kind:conn.execute(f'SELECT COUNT(*) FROM {table} WHERE owner=? AND account=?',(owner,account)).fetchone()[0]
                    if table in tables else 0 for kind,(table,_,_) in TABLES.items()}
        return {'version':VERSION,'account_id':account,'observed_ms':int(time.time()*1000),'counts':counts,
                'retention':'preserve_all_refuse_at_quota','deletion_supported':False,
                'backup_verified':False,'acquisition_authorized':False,'max_page_rows':MAX_ROWS,'max_page_bytes':MAX_BYTES}
    except (OSError,sqlite3.Error):
        raise store.ResearchUnavailable('Archive inventory unavailable; existing evidence unchanged') from None


def _decode(kind,row,fields):
    # Source checksums are validated BEFORE decoding. Export hashes attest the
    # transferred bytes only; neither kind of hash certifies empirical truth.
    if kind in ('snapshots','opportunities') and digest(row['payload'])!=row['id']:
        raise store.ResearchError('Archive source checksum mismatch; existing evidence retained')
    if kind=='streams' and digest(row['payload'])!=row['digest']:
        raise store.ResearchError('Stream source checksum mismatch; existing evidence retained')
    if kind=='studies' and (digest(row['manifest'])!=row['id'] or
            (row['result'] is None)!=(row['result_digest'] is None) or
            (row['result'] is not None and digest(row['result'])!=row['result_digest'])):
        raise store.ResearchError('Study source checksum mismatch; existing evidence retained')
    record={k:v for k,v in dict(row).items() if k not in ('owner','account')}
    try:
        for name in fields:
            record[name]=json.loads(record[name]) if record[name] is not None else None
        raw=canonical(record)
    except (ValueError,TypeError,KeyError):
        raise store.ResearchError('Archive payload cannot be exported faithfully') from None
    return {'record':record,'sha256':digest(raw)},len(raw.encode())


def page(owner,account,kind,*,cursor='',limit=8):
    scope=_scope(owner,account)
    if kind not in TABLES or type(limit) is not int or not 1<=limit<=MAX_ROWS:
        raise store.ResearchError('Bounded supported archive export required')
    table,keys,fields=TABLES[kind]
    after=_after(cursor,scope,kind,keys)
    params=[owner,account]
    where='owner=? AND account=?'
    if after is not None:
        where+=' AND ('+','.join(keys)+')>('+','.join('?' for _ in keys)+')';params+=after
    records=[];last=None;more=False;used=0
    try:
        with closing(_open()) as conn:
            conn.execute('BEGIN')
            exists=conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone()
            if exists:
                rows=conn.execute(f'SELECT * FROM {table} WHERE '+where+' ORDER BY '+','.join(keys)+' LIMIT ?',params+[limit+1])
                for row in rows:
                    if len(records)>=limit:more=True;break
                    item,size=_decode(kind,row,fields)
                    # Leave headroom for metadata and per-record hash envelopes.
                    if size>MAX_BYTES-65536:
                        raise store.ResearchError('One record exceeds bounded export size; existing evidence retained')
                    if used+size>MAX_BYTES-65536:more=True;break
                    records.append(item);used+=size;last=[row[k] for k in keys]
        result={'version':VERSION,'account_id':account,'kind':kind,'records':records,
                'next_cursor':_cursor(scope,kind,last) if more and last else None,
                'observed_ms':int(time.time()*1000),'page_snapshot_only':True,'backup_verified':False,
                'checksum_format':'sha256 of UTF-8 sorted-key compact ASCII JSON; page hash excludes page_sha256',
                'retention':'preserve_all_refuse_at_quota'}
        result['page_sha256']=digest(canonical(result))
        if len(canonical(result).encode())>MAX_BYTES:raise store.ResearchError('Export byte budget exceeded')
        return result
    except (OSError,sqlite3.Error):
        raise store.ResearchUnavailable('Archive export unavailable; existing evidence unchanged') from None
