import asyncio
import json
import socket
import pytest
from app.services import db, media_health as health

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'health.db'))
    assert db.init()
    return health

def item(key='station',sources=None):
    return {'key':key,'name':'Test broadcaster','sources':sources or ['https://example.com/main','https://example.com/backup']}

def row():
    with db._conn() as c:return dict(c.execute('SELECT * FROM media_stream_health LIMIT 1').fetchone())

@pytest.mark.asyncio
async def test_all_sources_fail_then_recovery_persists(store,monkeypatch):
    store.sync('a','radio',[item()]);visited=[]
    async def failed(session,url,depth=0):visited.append(url);return False
    monkeypatch.setattr(store,'probe_source',failed)
    await store.audit(row(),None)
    assert visited==item()['sources']
    assert store.listing('a','radio')['review'][0]['key']=='station'
    assert store.listing('b','radio')['review']==[]
    store.update('a','radio','station','refresh')
    async def recovered(session,url,depth=0):return url.endswith('/backup')
    monkeypatch.setattr(store,'probe_source',recovered)
    await store.audit(row(),None)
    assert store.listing('a','radio')['review']==[]
    assert row()['checked_at']>0 and row()['next_check']-row()['checked_at']==store.MONTH

@pytest.mark.asyncio
async def test_timeout_is_inconclusive_and_does_not_quarantine(store,monkeypatch):
    store.sync('a','tv',[item()])
    async def uncertain(*args):return None
    monkeypatch.setattr(store,'probe_source',uncertain)
    await store.audit(row(),None)
    assert store.listing('a','tv')['review']==[]
    assert row()['reason']=='Check inconclusive; retry scheduled'

def test_manual_delists_are_shared_by_feature_and_playback_cannot_undo_them(store):
    for owner,feature in [('a','tv'),('b','tv'),('a','radio')]:store.sync(owner,feature,[item()])
    store.update('a','tv','station','review')
    first=store.listing('a','tv')['review']
    second=store.listing('b','tv')['review']
    assert len(first)==len(second)==1
    assert first[0]['shared']==second[0]['shared']==1
    assert second[0]['reason']=='Shared delist reported by a Sterling user'
    assert store.listing('a','radio')['review']==[]
    # A different device successfully playing the stream must not override
    # the global choice another Sterling user explicitly reported.
    store.update('b','tv','station','playing')
    assert len(store.listing('a','tv')['review'])==1
    assert len(store.listing('b','tv')['review'])==1


def test_restore_is_shared_and_retains_durable_history(store):
    for owner in ('a','b'):store.sync(owner,'radio',[item()])
    store.update('a','radio','station','review')
    store.update('b','radio','station','review')
    assert len(store.listing('a','radio')['review'])==1
    store.update('a','radio','station','restore')
    assert store.listing('a','radio')['review']==[]
    assert store.listing('b','radio')['review']==[]
    with db._conn() as c:
        row=c.execute('SELECT active,report_count,restored_at FROM media_shared_delists WHERE feature=? AND station_key=?',
                      ('radio','station')).fetchone()
    assert row['active']==0 and row['report_count']==2 and row['restored_at']>0
    # A new manual report reactivates the existing record, not a new row.
    store.update('b','radio','station','review')
    with db._conn() as c:
        row=c.execute('SELECT active,report_count,restored_at FROM media_shared_delists WHERE feature=? AND station_key=?',
                      ('radio','station')).fetchone()
    assert row['active']==1 and row['report_count']==3 and row['restored_at']>0


def test_shared_delists_only_expose_stations_in_requesters_own_catalogue(store):
    store.sync('a','tv',[item('shared'),item('private_a')])
    store.sync('b','tv',[item('shared'),item('private_b')])
    store.update('a','tv','private_a','review')
    store.update('a','tv','shared','review')
    reported=store.listing('b','tv')['review']
    assert [row['key'] for row in reported]==['shared']
    assert all(row['name']=='Test broadcaster' for row in reported)
    assert store.listing('b','tv')['total']==2


def test_legacy_account_delists_are_imported_once_and_shared(store):
    store.sync('a','radio',[item()])
    store.update('a','radio','station','review')
    with db._conn() as c:
        c.execute('DELETE FROM media_shared_delists')
        c.execute("DELETE FROM media_shared_delist_migrations WHERE name='manual-v1'")
    store.sync('b','radio',[item()])
    rows=store.listing('b','radio')['review']
    assert len(rows)==1 and rows[0]['shared']==1
    with db._conn() as c:
        n=c.execute('SELECT COUNT(*) FROM media_shared_delists').fetchone()[0]
    assert n==1
    assert len(store.listing('b','radio')['review'])==1

def test_single_call_manual_delist_and_restore_persist_in_shared_pool(store):
    report=store.update('a','tv','new','review',station=item('new'),compact=True)
    assert report['key']=='new' and report['status']=='review'
    assert report['shared_pool_version']==1
    assert store.listing('a','tv')['review'][0]['key']=='new'
    # The same key in another user's catalogue must inherit shared delisting.
    store.sync('b','tv',[item('new')])
    assert store.listing('b','tv')['review'][0]['shared']==1
    restored=store.update('a','tv','new','restore',compact=True)
    assert restored['status']=='available'
    assert store.listing('b','tv')['review']==[]


def test_single_call_rejects_mismatched_identity_and_private_sources(store):
    with pytest.raises(ValueError,match='identity'):
        store.update('a','tv','other','review',station=item('new'),compact=True)
    with pytest.raises(ValueError,match='Private'):
        store.update('a','tv','bad','review',
                     station=item('bad',['http://127.0.0.1/admin']),compact=True)
    assert store.listing('a','tv')['total']==0


def test_failure_only_queues_all_source_check(store):
    store.sync('a','tv',[item()]);store.update('a','tv','station','failed')
    assert row()['next_check']<0 and row()['status']=='available'

@pytest.mark.asyncio
async def test_changed_sources_and_manual_moves_win_over_stale_audit(store,monkeypatch):
    store.sync('a','tv',[item()]);original=row()
    async def changed(*args):
        store.sync('a','tv',[item(sources=['https://example.com/new'])])
        return False
    monkeypatch.setattr(store,'probe_source',changed)
    await store.audit(original,None)
    assert json.loads(row()['sources'])==['https://example.com/new']
    assert row()['status']=='available' and row()['checked_at']==0

@pytest.mark.parametrize('address',['file:///etc/passwd','http://127.0.0.1/a','https://[::1]/','http://169.254.169.254/latest','https://user:secret@example.com/','http://10.0.0.1/'])
def test_rejects_non_public_or_credentialed_urls(address):
    with pytest.raises(ValueError):health.public_url(address)

@pytest.mark.asyncio
async def test_dns_resolution_rejects_mixed_public_private_addresses(monkeypatch):
    async def lookup(*args,**kwargs):return [(socket.AF_INET,socket.SOCK_STREAM,6,'',('1.1.1.1',443)),(socket.AF_INET,socket.SOCK_STREAM,6,'',('127.0.0.1',443))]
    monkeypatch.setattr(asyncio.get_running_loop(),'getaddrinfo',lookup)
    with pytest.raises(ValueError):await health.PublicResolver().resolve('example.com',443)

def test_digest_only_committed_when_upload_complete_and_old_status_is_retained(store):
    store.sync('a','radio',[item()]);assert store.listing('a','radio')['digest'] is None
    store.update('a','radio','station','review')
    store.sync('a','radio',[item()],digest='v1',complete=True)
    assert store.listing('a','radio')['digest']=='v1'
    assert len(store.listing('a','radio')['review'])==1

class Body:
    def __init__(self,data):self.data=data
    async def read(self,limit):value=self.data[:limit];self.data=self.data[limit:];return value
    def at_eof(self):return not self.data

class Response:
    def __init__(self,status,mime,data=b'',location=None):
        self.status=status;self.headers={'Content-Type':mime};self.content=Body(data);self.released=False
        if location:self.headers['Location']=location
    async def __aenter__(self):return self
    async def __aexit__(self,*args):self.release()
    def release(self):self.released=True

class Session:
    def __init__(self,responses):self.responses=responses;self.calls=[]
    def get(self,url,**kwargs):self.calls.append(url);return self.responses[url]

@pytest.mark.asyncio
async def test_playlist_checks_media_segment_and_releases_before_following():
    manifest=Response(200,'application/vnd.apple.mpegurl',b'#EXTM3U\n#EXTINF:4\npart.ts\n')
    segment=Response(206,'video/mp2t',b'G'+b'X'*200)
    session=Session({'https://example.com/a.m3u8':manifest,'https://example.com/part.ts':segment})
    assert await health.probe_source(session,'https://example.com/a.m3u8') is True
    assert session.calls==['https://example.com/a.m3u8','https://example.com/part.ts'] and manifest.released

@pytest.mark.asyncio
async def test_redirect_cannot_reach_private_service():
    session=Session({'https://example.com/start':Response(302,'',location='http://169.254.169.254/latest')})
    assert await health.probe_source(session,'https://example.com/start') is None
    assert session.calls==['https://example.com/start']

@pytest.mark.asyncio
@pytest.mark.parametrize('status,mime,body,expected',[(404,'text/html',b'gone',False),(200,'text/html',b'<html>Not a stream</html>',False),(403,'text/html',b'blocked',None),(429,'text/plain',b'rate limit',None),(200,'audio/mpeg',b'ID3test',True)])
async def test_probe_distinguishes_media_absence_and_inconclusive_errors(status,mime,body,expected):
    session=Session({'https://example.com/stream':Response(status,mime,body)})
    assert await health.probe_source(session,'https://example.com/stream') is expected

def test_completed_catalogue_removes_absent_sources_from_active_checks(store):
    store.sync('a','radio',[item('a'),item('b')],digest='one',complete=True)
    store.update('a','radio','b','review')
    store.sync('a','radio',[item('a')],digest='two',complete=True)
    assert store.listing('a','radio')['total']==1
    assert store.listing('a','radio')['review']==[]
    store.sync('a','radio',[item('a'),item('b')],digest='three',complete=True)
    assert store.listing('a','radio')['review'][0]['key']=='b'

def test_quota_failure_rolls_back_whole_batch(store,monkeypatch):
    monkeypatch.setattr(store,'MAX_CATALOGUE_BYTES',100)
    with pytest.raises(ValueError,match='storage limit'):
        store.sync('a','radio',[item('one'),item('two')])
    assert store.listing('a','radio')['total']==0

@pytest.mark.asyncio
async def test_master_playlist_tries_healthy_alternative_after_broken_variant():
    manifest=Response(200,'application/vnd.apple.mpegurl',b'#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=100\nold.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=200\nworking.m3u8\n')
    session=Session({'https://example.com/master.m3u8':manifest,'https://example.com/old.m3u8':Response(404,'text/html'), 'https://example.com/working.m3u8':Response(200,'video/mp2t',b'G'+b'X'*200)})
    assert await health.probe_source(session,'https://example.com/master.m3u8') is True
    assert len(session.calls)==3

@pytest.mark.asyncio
async def test_live_playlist_prefers_current_segment_to_expired_history():
    session=Session({'https://example.com/live.m3u8':Response(200,'application/vnd.apple.mpegurl',b'#EXTM3U\n#EXTINF:4\nexpired.ts\n#EXTINF:4\ncurrent.ts\n'), 'https://example.com/current.ts':Response(200,'video/mp2t',b'G'+b'X'*200)})
    assert await health.probe_source(session,'https://example.com/live.m3u8') is True
    assert session.calls[-1].endswith('/current.ts')


def test_interval_persists_per_user_and_feature_and_reschedules_checked_rows(store):
    now=2000000000
    store.sync('a','radio',[item('one'),item('two')])
    store.sync('a','tv',[item('one')])
    store.sync('b','radio',[item('one')])
    with db._conn() as c:
        c.execute("UPDATE media_stream_health SET checked_at=?,next_check=? WHERE owner='a' AND feature='radio' AND station_key='one'",
                  (now,now+store.MONTH))
        c.execute("UPDATE media_stream_health SET next_check=-123 WHERE owner='a' AND feature='radio' AND station_key='two'")
    result=store.update('a','radio',None,'interval',15)
    assert result['interval_days']==15
    assert store.listing('a','tv')['interval_days']==30
    assert store.listing('b','radio')['interval_days']==30
    with db._conn() as c:
        one=c.execute("SELECT next_check FROM media_stream_health WHERE owner='a' AND feature='radio' AND station_key='one'").fetchone()
        two=c.execute("SELECT next_check FROM media_stream_health WHERE owner='a' AND feature='radio' AND station_key='two'").fetchone()
    assert one['next_check']==now+15*86400
    assert two['next_check']==-123
    store.sync('a','radio',[item('one'),item('two')],digest='updated',complete=True)
    assert store.listing('a','radio')['interval_days']==15


@pytest.mark.asyncio
async def test_future_audit_uses_account_interval_without_undoing_shared_delist(store,monkeypatch):
    store.sync('a','tv',[item()])
    store.update('a','tv',None,'interval',60)
    store.update('a','tv','station','review')
    async def recovered(session,url,depth=0):
        return url.endswith('/backup')
    monkeypatch.setattr(store,'probe_source',recovered)
    await store.audit(row(),None)
    # Healthy playback is not authority to reverse an explicit shared delist.
    assert len(store.listing('a','tv')['review'])==1
    assert store.listing('a','tv')['review'][0]['shared']==1
    assert row()['next_check']-row()['checked_at']==60*86400


def test_interval_rejects_invalid_setting_and_key(store):
    store.sync('a','radio',[item()])
    with pytest.raises(ValueError,match='valid refresh interval'):
        store.update('a','radio',None,'interval',1)
    with pytest.raises(ValueError,match='valid refresh interval'):
        store.update('a','radio','station','interval',30)
    with pytest.raises(ValueError,match='no longer'):
        store.update('a','radio','missing','review')
    assert store.listing('a','radio')['interval_days']==30

def test_shared_delist_quota_failure_is_atomic(store,monkeypatch):
    store.sync('a','tv',[item('one'),item('two')])
    monkeypatch.setattr(store,'MAX_SHARED_DELISTS',1)
    store.update('a','tv','one','review')
    with pytest.raises(ValueError,match='storage limit'):
        store.update('a','tv','two','review')
    assert store.listing('a','tv')['review'][0]['key']=='one'
    with db._conn() as c:
        assert c.execute("SELECT status FROM media_stream_health WHERE owner='a' AND station_key='two'").fetchone()['status']=='available'


def test_removed_catalogue_item_cannot_globally_delist(store):
    store.sync('a','tv',[item('one'),item('two')],digest='one',complete=True)
    store.sync('a','tv',[item('one')],digest='two',complete=True)
    with pytest.raises(ValueError,match='no longer'):
        store.update('a','tv','two','review')
    assert store.listing('a','tv')['review']==[]



@pytest.mark.asyncio
@pytest.mark.parametrize(('sqlite_message', 'status'), [
    ('database or disk is full', 507),
    ('database is locked', 503),
])
async def test_delist_api_reports_storage_failure_without_confirming_change(store, monkeypatch, sqlite_message, status):
    import sqlite3
    from fastapi import HTTPException
    from app.api.v1.endpoints import media as media_endpoints
    from app.core.auth import UserContext

    store.sync('a', 'tv', [item('one')])
    monkeypatch.setattr(media_endpoints, 'require_feature', lambda user, feature: None)

    def fail_save(*args, **kwargs):
        raise sqlite3.OperationalError(sqlite_message)

    with monkeypatch.context() as patch:
        patch.setattr(media_endpoints.media_health, 'update', fail_save)
        with pytest.raises(HTTPException) as captured:
            await media_endpoints.health_action(
                'tv', media_endpoints.HealthAction(action='review', key='one'), UserContext('a'))
        assert captured.value.status_code == status
        assert 'media changes were not saved' in str(captured.value.detail)
    assert store.listing('a', 'tv')['review'] == []
