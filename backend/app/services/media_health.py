"""Durable per-user media catalogues with a shared manual-delist registry.

An explicit Delist action is registered centrally and applies to matching
channels/stations in every Sterling user's own catalogue. The shared table
stores no user identity or source URLs beyond the station key needed to match;
responses never enumerate another user's private catalogue. Shared records
are retained when restored (inactive tombstones), rather than deleted.

Availability audits remain per-user: uncertain failures must never globally
quarantine a stream, and successful playback must not undo another user's
explicit shared delist. Workers stay off the playback path.
"""
from __future__ import annotations
import asyncio
import hashlib
import ipaddress
import json
import socket
import threading
import time
from urllib.parse import urljoin, urlsplit
import aiohttp
from app.services import db

MONTH = 30 * 86400
DEFAULT_INTERVAL_DAYS = 30
ALLOWED_INTERVAL_DAYS = frozenset((15, 30, 60, 90))
MAX_CATALOGUE_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_SHARED_DELISTS = 100000  # bounded global SQLite footprint
_worker: asyncio.Task | None = None
_wake: asyncio.Event | None = None
_idle = False
_schema_lock = threading.Lock()


def schema(c):
    with _schema_lock:
        entered_in_transaction=c.in_transaction
        _schema(c)
        # A first-run migration may write import metadata. Finish *only*
        # schema-owned work before callers acquire BEGIN IMMEDIATE, otherwise
        # schema-lock / SQLite-writer lock-order inversion could deadlock.
        # Never commit a transaction started by the caller.
        if not entered_in_transaction and c.in_transaction:
            c.commit()

def _schema(c):
    c.execute('''CREATE TABLE IF NOT EXISTS media_stream_health (
      owner TEXT NOT NULL,feature TEXT NOT NULL,station_key TEXT NOT NULL,
      name TEXT NOT NULL,sources TEXT NOT NULL,signature TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'available',reason TEXT NOT NULL DEFAULT 'Not checked',
      checked_at INTEGER NOT NULL DEFAULT 0,next_check INTEGER NOT NULL DEFAULT 0,
      updated_at INTEGER NOT NULL,PRIMARY KEY(owner,feature,station_key))''')
    c.execute('CREATE INDEX IF NOT EXISTS ix_media_health_due ON media_stream_health(next_check)')
    # SQLite is the existing persistent Sterling media store. This durable
    # registry is independent of any owner and survives process restarts.
    # Never publish rows directly: station_key may contain a private stream URL.
    c.execute('''CREATE TABLE IF NOT EXISTS media_shared_delists (
      feature TEXT NOT NULL,station_key TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1,
      first_reported_at INTEGER NOT NULL,last_reported_at INTEGER NOT NULL,
      report_count INTEGER NOT NULL DEFAULT 1,restored_at INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY(feature,station_key))''')
    c.execute('CREATE INDEX IF NOT EXISTS ix_media_shared_active ON media_shared_delists(feature,active)')
    c.execute('CREATE TABLE IF NOT EXISTS media_health_catalogues(owner TEXT,feature TEXT,digest TEXT,byte_count INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(owner,feature))')
    columns={row['name'] for row in c.execute('PRAGMA table_info(media_stream_health)')}
    for name,definition in [('listed','INTEGER NOT NULL DEFAULT 1'),('seen_digest',"TEXT NOT NULL DEFAULT ''")]:
        if name not in columns: c.execute(f'ALTER TABLE media_stream_health ADD COLUMN {name} {definition}')
    catalogue_columns={row['name'] for row in c.execute('PRAGMA table_info(media_health_catalogues)')}
    if 'interval_days' not in catalogue_columns:
        c.execute('ALTER TABLE media_health_catalogues ADD COLUMN interval_days INTEGER NOT NULL DEFAULT 30')
    if 'byte_count' not in catalogue_columns:
        c.execute('ALTER TABLE media_health_catalogues ADD COLUMN byte_count INTEGER NOT NULL DEFAULT 0')
        c.execute('UPDATE media_health_catalogues SET byte_count=COALESCE((SELECT SUM(length(sources)+length(name)+length(station_key)) FROM media_stream_health WHERE owner=media_health_catalogues.owner AND feature=media_health_catalogues.feature),0)')
    # One-time, idempotent upgrade of previously delisted account rows into the
    # shared registry. Archive records stay in their original per-user tables.
    # Do not sweep on every request: legacy imports are marked as complete.
    c.execute('''CREATE TABLE IF NOT EXISTS media_shared_delist_migrations (
      name TEXT PRIMARY KEY,completed_at INTEGER NOT NULL)''')
    if not c.execute("SELECT 1 FROM media_shared_delist_migrations WHERE name='manual-v1'").fetchone():
        c.execute('''INSERT OR IGNORE INTO media_shared_delists
          (feature,station_key,active,first_reported_at,last_reported_at,report_count,restored_at)
          SELECT feature,station_key,1,MIN(updated_at),MAX(updated_at),COUNT(*),0
          FROM media_stream_health WHERE status='review' AND reason='Moved manually'
          GROUP BY feature,station_key''')
        c.execute("INSERT INTO media_shared_delist_migrations(name,completed_at) VALUES('manual-v1',?)",
                  (int(time.time()),))


def sync(owner, feature, stations, digest=None, complete=False):
    now = int(time.time())
    with db._conn() as c:
        schema(c)
        c.execute('BEGIN IMMEDIATE')
        c.execute('INSERT OR IGNORE INTO media_health_catalogues(owner,feature,digest) VALUES(?,?,NULL)',(owner,feature))
        used=c.execute('SELECT byte_count FROM media_health_catalogues WHERE owner=? AND feature=?',(owner,feature)).fetchone()[0]
        total=c.execute('SELECT COALESCE(SUM(byte_count),0) FROM media_health_catalogues').fetchone()[0]
        count = c.execute('SELECT COUNT(*) FROM media_stream_health WHERE owner=? AND feature=?', (owner, feature)).fetchone()[0]
        for station in stations:
            urls = list(dict.fromkeys(station['sources']))
            if not urls: continue
            signature = hashlib.sha256(json.dumps(sorted(urls)).encode()).hexdigest()
            prior = c.execute('SELECT signature,name,sources FROM media_stream_health WHERE owner=? AND feature=? AND station_key=?', (owner,feature,station['key'])).fetchone()
            if prior is None and count >= 100000: raise ValueError('Catalogue limit reached.')
            source_json=json.dumps(urls)
            size=lambda name,sources:len(name.encode())+len(sources.encode())+len(station['key'].encode())
            delta=size(station['name'],source_json)-(size(prior['name'],prior['sources']) if prior else 0)
            if used+delta>MAX_CATALOGUE_BYTES or total+delta>MAX_TOTAL_BYTES: raise ValueError('Catalogue storage limit reached.')
            used+=delta;total+=delta
            c.execute('''INSERT INTO media_stream_health(owner,feature,station_key,name,sources,signature,updated_at,listed,seen_digest)
                VALUES(?,?,?,?,?,?,?,1,?) ON CONFLICT(owner,feature,station_key) DO UPDATE SET
                name=excluded.name,sources=excluded.sources,signature=excluded.signature,listed=1,
                seen_digest=CASE WHEN excluded.seen_digest!='' THEN excluded.seen_digest ELSE media_stream_health.seen_digest END,
                next_check=CASE WHEN media_stream_health.signature!=excluded.signature THEN 0 ELSE media_stream_health.next_check END,
                updated_at=excluded.updated_at''', (owner,feature,station['key'],station['name'],source_json,signature,now,digest or ''))
            if prior is None: count += 1
        c.execute('UPDATE media_health_catalogues SET byte_count=? WHERE owner=? AND feature=?',(used,owner,feature))
        if complete and digest:
            c.execute('UPDATE media_health_catalogues SET digest=? WHERE owner=? AND feature=?',(digest,owner,feature))
            c.execute('UPDATE media_stream_health SET listed=0 WHERE owner=? AND feature=? AND seen_digest!=?',(owner,feature,digest))
    return {'saved':len(stations)}


def listing(owner, feature):
    with db._conn() as c:
        schema(c)
        # Only expose stations in this user's own active catalogue. An entry
        # reported by another user matches on (feature, station_key), but
        # no remote user's names, sources, keys or ownership are enumerated.
        totals = c.execute('''SELECT COUNT(*) total,
            SUM(h.status='review' OR COALESCE(s.active,0)=1) review,
            SUM(h.next_check<=?) due
          FROM media_stream_health h LEFT JOIN media_shared_delists s
          ON s.feature=h.feature AND s.station_key=h.station_key
          WHERE h.owner=? AND h.feature=? AND h.listed=1''',
          (int(time.time()),owner,feature)).fetchone()
        rows = c.execute('''SELECT h.station_key AS key,h.name,
            CASE WHEN COALESCE(s.active,0)=1 THEN 'review' ELSE h.status END AS status,
            CASE WHEN COALESCE(s.active,0)=1 THEN 'Shared delist reported by a Sterling user'
                 ELSE h.reason END AS reason,h.checked_at,
            CASE WHEN COALESCE(s.active,0)=1 THEN 1 ELSE 0 END AS shared
          FROM media_stream_health h LEFT JOIN media_shared_delists s
          ON s.feature=h.feature AND s.station_key=h.station_key
          WHERE h.owner=? AND h.feature=? AND h.listed=1
            AND (h.status='review' OR COALESCE(s.active,0)=1)
          ORDER BY h.name''',(owner,feature)).fetchall()
        stamp=c.execute('SELECT digest,interval_days FROM media_health_catalogues WHERE owner=? AND feature=?',(owner,feature)).fetchone()
        return {'digest':stamp['digest'] if stamp else None,'total':totals['total'],'due':totals['due'] or 0,'review': [dict(row) for row in rows], 'interval_days':stamp['interval_days'] if stamp else DEFAULT_INTERVAL_DAYS, 'shared_pool_version':1}


def update(owner, feature, key, action, interval_days=None, station=None, compact=False):
    # Interactive delist can precede bulk catalogue sync. Register the selected
    # stream in this single authenticated API call; shared updates below remain
    # atomic with this user's state.
    if station is not None:
        if action not in ('review', 'restore', 'playing', 'failed') or key != station.get('key'):
            raise ValueError('Stream identity does not match the requested action.')
        if not station.get('sources'):
            raise ValueError('Select a stream with at least one source.')
        for source in station['sources']:
            public_url(source)
        sync(owner, feature, [station])
    now = int(time.time())
    compact_row = None
    with db._conn() as c:
        schema(c)
        # Shared delist status and owner-scoped updates commit atomically.
        c.execute('BEGIN IMMEDIATE')
        if action == 'interval':
            if key is not None or interval_days not in ALLOWED_INTERVAL_DAYS:
                raise ValueError('Choose a valid refresh interval.')
            c.execute('INSERT OR IGNORE INTO media_health_catalogues(owner,feature,digest) VALUES(?,?,NULL)', (owner,feature))
            c.execute('UPDATE media_health_catalogues SET interval_days=? WHERE owner=? AND feature=?',
                      (interval_days,owner,feature))
            # Keep urgent queues and initial scans; reschedule completed audits only.
            c.execute('''UPDATE media_stream_health SET next_check=checked_at+?
              WHERE owner=? AND feature=? AND checked_at>0 AND next_check>0''',
              (interval_days*86400,owner,feature))
        else:
            where='owner=? AND feature=?'
            args=[owner,feature]
            if key is not None:
                where+=' AND station_key=?'
                args.append(key)
                if action in ('review','restore'):
                    where+=' AND listed=1'
            settings=c.execute('SELECT interval_days FROM media_health_catalogues WHERE owner=? AND feature=?',
                               (owner,feature)).fetchone()
            days=settings['interval_days'] if settings and settings['interval_days'] in ALLOWED_INTERVAL_DAYS else DEFAULT_INTERVAL_DAYS
            if action in ('review','restore','playing'):
                if key is None: raise ValueError('Select a station.')
                status='review' if action=='review' else 'available'
                reason='Moved manually' if action!='playing' else 'Playback confirmed on this device'
                cursor=c.execute(f'UPDATE media_stream_health SET status=?,reason=?,next_check=? WHERE {where}',
                                 [status,reason,now+days*86400,*args])
                if cursor.rowcount:
                    if action=='review':
                        # A user may only report a station from their own
                        # currently listed catalogue, and the shared register
                        # must never grow without a bound on a trading host.
                        exists=c.execute('SELECT 1 FROM media_shared_delists WHERE feature=? AND station_key=?',
                                         (feature,key)).fetchone()
                        if not exists and c.execute('SELECT COUNT(*) FROM media_shared_delists').fetchone()[0]>=MAX_SHARED_DELISTS:
                            raise ValueError('Shared delist storage limit reached.')
                        # Never overwrite the first report or store a reporter
                        # identifier in the shared registry.
                        c.execute('''INSERT INTO media_shared_delists
                          (feature,station_key,active,first_reported_at,last_reported_at,report_count,restored_at)
                          VALUES(?,?,1,?,?,1,0) ON CONFLICT(feature,station_key) DO UPDATE SET
                          active=1,last_reported_at=excluded.last_reported_at,
                          report_count=media_shared_delists.report_count+1''',
                          (feature,key,now,now))
                    elif action=='restore':
                        # A restore is likewise shared. Retain the historical
                        # registry row with active=0 for durable traceability,
                        # and clear earlier *manual* local overrides only.
                        c.execute('''UPDATE media_shared_delists SET active=0,restored_at=?
                            WHERE feature=? AND station_key=? AND active=1''',(now,feature,key))
                        c.execute('''UPDATE media_stream_health
                            SET status='available',reason='Restored by Sterling user'
                            WHERE feature=? AND station_key=? AND
                              status='review' AND reason='Moved manually' ''',(feature,key))
                    # 'playing' never clears another user's manual delist.
            elif action in ('refresh','failed'):
                # Playback failure queues an audit; it cannot quarantine untried backups.
                cursor=c.execute(f'UPDATE media_stream_health SET next_check=? WHERE {where}',
                                 [-now,*args])
            else:
                raise ValueError('Unsupported stream-health action.')
            if key is not None and cursor.rowcount==0:
                raise ValueError('Station is no longer in the catalogue.')
            if compact and key is not None:
                compact_row=c.execute(
                    'SELECT station_key AS key,name,status,reason FROM media_stream_health '
                    'WHERE owner=? AND feature=? AND station_key=?',
                    (owner,feature,key),
                ).fetchone()
    # The shared-registry transaction has committed; avoid a second full
    # catalogue scan on the latency-sensitive manual path.
    return {**dict(compact_row),'shared_pool_version':1} if compact_row is not None else listing(owner,feature)


class PublicResolver(aiohttp.abc.AbstractResolver):
    """Validate the actual IPs handed to the connector, including redirects."""
    async def resolve(self, host, port=0, family=socket.AF_INET):
        records=await asyncio.get_running_loop().getaddrinfo(host,port,type=socket.SOCK_STREAM,family=family)
        if not records or any(not ipaddress.ip_address(row[4][0]).is_global for row in records):
            raise ValueError('Only public stream addresses may be checked.')
        return [{'hostname':host,'host':row[4][0],'port':port,'family':row[0],'proto':row[2],'flags':socket.AI_NUMERICHOST} for row in records]
    async def close(self): pass


def public_url(url):
    u=urlsplit(url)
    if u.scheme not in ('http','https') or not u.hostname or u.username or u.password: raise ValueError('Invalid stream URL')
    try: address=ipaddress.ip_address(u.hostname)
    except ValueError: address=None
    if address is not None and not address.is_global: raise ValueError('Private stream address')
    return url


async def probe_source(session, url, depth=0):
    """Validate playlists and a referenced media response; never download a stream."""
    if depth>5: return None
    try:
        public_url(url)
        async with session.get(url,allow_redirects=False,headers={'Range':'bytes=0-65535'}) as response:
            if response.status in (301,302,303,307,308):
                location=response.headers.get('Location')
                response.release()
                return await probe_source(session,urljoin(url,location),depth+1) if location else False
            if response.status in (401,403,408,429,500,502,503,504): return None
            if response.status not in (200,206): return False
            body=await response.content.read(65536)
            mime=response.headers.get('Content-Type','').lower()
            if 'mpegurl' in mime or body.startswith((b'#EXTM3U',b'[playlist]')):
                while len(body)<65536 and not response.content.at_eof():
                    chunk=await response.content.read(65536-len(body))
                    if not chunk: break
                    body+=chunk
            response.release()
            if not body: return False
            text=body.decode('utf-8',errors='replace').strip()
            if text.startswith('#EXTM3U') or text.startswith('[playlist]'):
                if text.startswith('#EXTM3U'):
                    entries=[line.strip() for line in text.splitlines() if line.strip() and not line.startswith('#')]
                    # A live manifest may still list expired early segments. Prefer the latest.
                    if '#EXT-X-STREAM-INF' not in text: entries.reverse()
                else:
                    entries=[line.split('=',1)[1].strip() for line in text.splitlines() if line.lower().startswith('file') and '=' in line]
                if not entries: return False
                outcomes=[]
                for entry in entries[:16]:
                    result=await probe_source(session,urljoin(url,entry),depth+1)
                    if result is True: return True
                    outcomes.append(result)
                # Unchecked branches or an uncertain response cannot prove absence.
                return False if len(entries)<=16 and all(result is False for result in outcomes) else None
            if 'text/html' in mime or text.lower().startswith(('<!doctype html','<html')): return False
            if any(x in mime for x in ('audio/','video/','application/ogg')) or body[:3]==b'ID3' or body[:4]==b'OggS' or (len(body)>188 and body[0]==0x47): return True
            return None  # Unknown format is inconclusive, never a deletion signal.
    except (ValueError, aiohttp.ClientError, asyncio.TimeoutError, OSError): return None


async def audit(row, session):
    results=[]
    try:
        async with asyncio.timeout(120):
            for url in json.loads(row['sources']):
                result=await probe_source(session,url);results.append(result)
                if result is True: break
    except asyncio.TimeoutError: results.append(None)
    now=int(time.time())
    healthy=any(x is True for x in results)
    failed=bool(results) and all(x is False for x in results)
    status='available' if healthy else 'review' if failed else row['status']
    reason='A source responded with media' if healthy else 'Every known source failed verification' if failed else 'Check inconclusive; retry scheduled'
    # Interval belongs to the tenant/feature, never to a process-local setting.
    with db._conn() as c:
        schema(c)
        settings=c.execute('SELECT interval_days FROM media_health_catalogues WHERE owner=? AND feature=?',
                           (row['owner'],row['feature'])).fetchone()
    days=settings['interval_days'] if settings and settings['interval_days'] in ALLOWED_INTERVAL_DAYS else DEFAULT_INTERVAL_DAYS
    due=now+(days*86400 if healthy or failed else 86400)
    with db._conn() as c:
        schema(c)
        # A changed source set or a manual action during I/O invalidates this result.
        c.execute('''UPDATE media_stream_health SET status=?,reason=?,checked_at=?,next_check=?
            WHERE owner=? AND feature=? AND station_key=? AND signature=? AND next_check=?''',
            (status,reason,now,due,row['owner'],row['feature'],row['station_key'],row['signature'],row['next_check']))


async def run_worker():
    global _idle
    connector=aiohttp.TCPConnector(resolver=PublicResolver(),limit=1,ttl_dns_cache=0)
    async with aiohttp.ClientSession(connector=connector,timeout=aiohttp.ClientTimeout(total=8),trust_env=False,headers={'User-Agent':'Sterling-Stream-Health/1.0'}) as session:
        while True:
            try:
                with db._conn() as c:
                    schema(c)
                    c.execute('BEGIN IMMEDIATE')
                    row=c.execute('SELECT h.* FROM media_stream_health h JOIN users u ON u.id=h.owner AND u.is_active=1 JOIN user_feature_grants g ON g.user_id=h.owner AND g.feature=h.feature AND g.enabled=1 WHERE h.listed=1 AND h.next_check<=? ORDER BY h.next_check,h.checked_at LIMIT 1',(int(time.time()),)).fetchone()
                    if row:
                        row=dict(row);lease=int(time.time())+180
                        c.execute('UPDATE media_stream_health SET next_check=? WHERE owner=? AND feature=? AND station_key=?',(lease,row['owner'],row['feature'],row['station_key']))
                        row['next_check']=lease
                if row: await audit(dict(row),session)
                if row: await asyncio.sleep(5)
                else:
                    _wake.clear();_idle=True
                    try: await asyncio.wait_for(_wake.wait(),timeout=60)
                    except asyncio.TimeoutError: pass
                    finally: _idle=False
            except asyncio.CancelledError: raise
            except Exception:
                await asyncio.sleep(60)  # DB/network outage must not spin or affect playback.


def ensure_worker():
    global _worker,_wake
    if _worker is None or _worker.done():
        _wake=asyncio.Event();_worker=asyncio.create_task(run_worker(),name='media-stream-health')
    elif _idle: _wake.set()


async def stop_worker():
    global _worker
    if _worker:
        _worker.cancel()
        try: await _worker
        except asyncio.CancelledError: pass
        _worker=None
