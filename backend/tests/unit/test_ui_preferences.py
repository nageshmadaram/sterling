from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from app.api.v1.endpoints.ui_preferences import router
from app.core.auth import get_current_user, UserContext
from app.services import db

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'preferences.db'))
    monkeypatch.setattr(db,'_available',True)
    app=FastAPI();app.include_router(router)
    app.dependency_overrides[get_current_user]=lambda:UserContext('alice')
    return TestClient(app),app

def test_isolation_restart_and_patch(client):
    c,app=client
    assert c.patch('/preferences',json={'values':{'sterling_theme':'dark','kite-settings':'{}'}}).status_code==200
    assert c.patch('/preferences',json={'values':{'sterling_theme':'light'}}).json()['values']['kite-settings']=='{}'
    assert c.get('/preferences').json()['values']['sterling_theme']=='light'
    app.dependency_overrides[get_current_user]=lambda:UserContext('bob')
    assert c.get('/preferences').json()['values']=={}
    app.dependency_overrides[get_current_user]=lambda:UserContext('alice')
    assert c.get('/preferences').json()['values']['sterling_theme']=='light'

def test_initialize_does_not_overwrite_and_tombstone(client):
    c,_=client
    first=c.patch('/preferences',json={'values':{'sterling_theme':'dark'},'initialize_only':True})
    assert first.status_code==200
    assert first.json()['initialize_applied'] is True
    second=c.patch('/preferences',json={'values':{'sterling_theme':'light'},'initialize_only':True})
    assert second.status_code==200
    assert second.json()['initialize_applied'] is False
    assert second.json()['values']['sterling_theme']=='dark'
    c.patch('/preferences',json={'values':{'sterling_theme':None}})
    assert c.get('/preferences').json()['initialized'] is True
    assert c.get('/preferences').json()['values']['sterling_theme'] is None

def test_reject_credentials_limits_and_db_failure(client,monkeypatch):
    c,_=client
    assert c.patch('/preferences',json={'values':{'sterling.auth.access':'secret'}}).status_code==422
    assert c.patch('/preferences',json={'values':{'sterling_theme':'x'*200001}}).status_code==422
    monkeypatch.setattr(db,'_available',False)
    assert c.get('/preferences').status_code==503

def test_simulation_uses_owner(client):
    c,app=client
    c.patch('/preferences',json={'values':{'sterling_theme':'dark'}})
    app.dependency_overrides[get_current_user]=lambda:UserContext('sim:alice',view='simulation',owner_uid='alice')
    assert c.get('/preferences').json()['values']['sterling_theme']=='dark'


def test_media_preferences_are_durable_and_owner_scoped(client):
    c, app = client
    values = {'sterling.tv.streamos_startup_channel_v14': '{"name":"My TV","url":"https://example.com/live.m3u8"}',
              'sterling.radio.omnicast_v11_config': '{"bootBehavior":"custom","startupStationId":"my-radio"}'}
    assert c.patch('/preferences', json={'values': values}).status_code == 200
    assert c.get('/preferences').json()['values'] == values
    app.dependency_overrides[get_current_user] = lambda: UserContext('bob')
    assert c.get('/preferences').json()['values'] == {}
    app.dependency_overrides[get_current_user] = lambda: UserContext('alice')
    assert c.get('/preferences').json()['values'] == values
    assert c.patch('/preferences', json={'values': {'sterling.radio.auth': 'secret'}}).status_code == 422


def test_tv_playlist_size_matches_bridge(client):
    c, _ = client
    assert c.patch('/preferences', json={'values': {'sterling.tv.streamos_sources_v14': 'x' * 250000}}).status_code == 200


def test_radio_source_urls_and_filters_persist_for_the_logged_in_owner(client):
    import json
    c, app = client
    key = 'sterling.radio.omnicast_v11_config'
    settings = json.dumps({'catalogSources': [{'id': 'my-radio', 'name': 'My radio list',
        'url': 'https://example.com/radio.m3u', 'kind': 'm3u', 'enabled': True}],
        'catalogFilters': {'language': 'telugu', 'tag': 'news'}})
    assert c.patch('/preferences', json={'values': {key: settings}}).status_code == 200
    assert c.get('/preferences').json()['values'][key] == settings
    app.dependency_overrides[get_current_user] = lambda: UserContext('bob')
    assert key not in c.get('/preferences').json()['values']
    app.dependency_overrides[get_current_user] = lambda: UserContext('alice')
    assert c.get('/preferences').json()['values'][key] == settings
    assert c.patch('/preferences', json={'values': {key: '{"catalogSources":[]}'}}).status_code == 200
    assert c.get('/preferences').json()['values'][key] == '{"catalogSources":[]}'


def test_tv_subtitle_appearance_is_durable_and_owner_scoped(client):
    c, app = client
    key = 'sterling.tv.streamos_sub_style_v14'
    value = '{"size":125,"color":"#ffcc00","bg":0.7}'
    assert c.patch('/preferences', json={'values': {key: value}}).status_code == 200
    assert c.get('/preferences').json()['values'][key] == value
    app.dependency_overrides[get_current_user] = lambda: UserContext('bob')
    assert key not in c.get('/preferences').json()['values']
    assert c.patch('/preferences', json={'values': {'sterling.tv.auth': 'secret'}}).status_code == 422
    app.dependency_overrides[get_current_user] = lambda: UserContext('alice')
    assert c.get('/preferences').json()['values'][key] == value



def test_board_filter_preference_from_frontend_outbox_is_accepted(client):
    c, _ = client
    key = 'sterling.board.filters.v1.nifty'
    response = c.patch('/preferences', json={'values': {key: '{"indices":["NIFTY"],"enabled":true}'}})
    assert response.status_code == 200, response.text
    assert c.get('/preferences').json()['values'][key] == '{"indices":["NIFTY"],"enabled":true}'
    # Only bounded, well-formed filter suffixes are allowed.
    assert c.patch('/preferences', json={'values': {'sterling.board.filters.v1.bad/key': '{}'}}).status_code == 422
    assert c.patch('/preferences', json={'values': {'sterling.auth.access': 'token'}}).status_code == 422



@pytest.mark.parametrize(('sqlite_message', 'status'), [
    ('database or disk is full', 507),
    ('database is locked', 503),
    ('attempt to write a readonly database', 503),
])
def test_preference_storage_failure_is_explicit_and_does_not_claim_saved(client, monkeypatch, sqlite_message, status):
    from contextlib import contextmanager
    import sqlite3

    c, _ = client
    assert c.patch('/preferences', json={'values': {'sterling_theme': 'dark'}}).status_code == 200

    @contextmanager
    def broken():
        raise sqlite3.OperationalError(sqlite_message)
        yield  # pragma: no cover

    with monkeypatch.context() as patch:
        patch.setattr(db, '_conn', broken)
        rejected = c.patch('/preferences', json={'values': {'sterling_theme': 'light'}})
        assert rejected.status_code == status
        assert 'not saved' in rejected.json()['detail']
    # Transaction never committed; the previous value is still durable.
    assert c.get('/preferences').json()['values']['sterling_theme'] == 'dark'


def test_one_invalid_entry_does_not_block_other_preferences(client):
    """A single unsupported/oversized entry used to 422 every queued batch,
    so TV/Radio delists and all other settings were never saved."""
    c, _ = client
    response = c.patch('/preferences', json={'values': {
        'sterling_theme': 'dark',
        'sterling.tv.streamos_extras_v14': '{"delisted":["a"]}',
        'sterling.auth.access': 'secret',
        'sterling.pcr.desk.v2': 'x' * 200001,
    }})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['rejected'] == {'sterling.auth.access': 'unsupported_key', 'sterling.pcr.desk.v2': 'too_large'}
    assert body['values']['sterling_theme'] == 'dark'
    assert body['values']['sterling.tv.streamos_extras_v14'] == '{"delisted":["a"]}'
    assert 'sterling.auth.access' not in body['values'] and 'sterling.pcr.desk.v2' not in body['values']


def test_truncated_emoji_is_stored_instead_of_failing(client):
    c, _ = client
    raw = b'{"values":{"sterling.tv.streamos_history_v14":"News \\ud83d"}}'
    response = c.patch('/preferences', content=raw, headers={'content-type': 'application/json'})
    assert response.status_code == 200, response.text
    assert c.get('/preferences').json()['values']['sterling.tv.streamos_history_v14'] == 'News ?'
