"""Release Control security and receipt tests on disposable host/database state."""
import json
import time
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
import pytest

from app.api.v1.endpoints import release_control, deploy_webhook
from app.core.auth import UserContext, get_current_user
from app.core.feature_access import enforce_feature_access, route_policy
from app.services import db
from app.services.auth import account_policy, configuration_policy, user_store

ADMIN = UserContext(user_id='default',role='admin')
VIEWER = UserContext(user_id='member')
SHA0='a'*40
SHA1='b'*40


@pytest.fixture
def release_world(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'policy.db'))
    assert db.init()
    user_store._init_table()
    monkeypatch.setattr(user_store,'_users',{})
    user_store.add('admin','Synthetic-password-123',role='admin',user_id='default')
    user_store.add('viewer','Synthetic-password-123',user_id='member')
    stack=tmp_path/'stack'
    stack.mkdir()
    monkeypatch.setattr(deploy_webhook,'STATE',stack)
    monkeypatch.setattr(deploy_webhook,'TRIGGER_FILE',stack/'trigger-fetch')
    monkeypatch.setattr(release_control,'_latest_github_main',lambda:SHA1)
    monkeypatch.setattr(release_control,'_verified_manager',lambda state:bool(state.get('manager_pid') == 42))
    (stack/'status.json').write_text(json.dumps({
      'manager_pid':42,'release_ref':'origin/main','release_target_commit':SHA0,
      'release_commit':SHA0,'backend_runtime_sha':SHA0,'cloudflare_release_commit':SHA0,
      'public_ready':{'cloudflare':True},'backend_ready':True,'gateway_running':True,
      'app_url':'https://sterlinghq.me','backend_ui_skew':'ok',
      'release_identity_checked_at_ms':int(time.time()*1000),
      'credentials':'forbidden-secret',
    }))
    (stack/'published.json').write_text(json.dumps({'sha':SHA0}))
    app=FastAPI(dependencies=[Depends(enforce_feature_access)])
    app.include_router(release_control.router,prefix='/api/v1')
    app.include_router(deploy_webhook.router,prefix='/api/v1')
    identity={'user':VIEWER}
    app.dependency_overrides[get_current_user]=lambda:identity['user']
    return TestClient(app),identity,stack


def grant(action=None):
    grants=[{'action':action,'resource_id':'own','expires_at_ms':None}] if action else []
    current=configuration_policy.read('member')
    return configuration_policy.replace_section('default','member','releases',visible=True,
         grants=grants,expected_revision=current['revision'])


def revoke():
    current=configuration_policy.read('member')
    return configuration_policy.replace_section('default','member','releases',visible=False,
         grants=[],expected_revision=current['revision'])


def test_view_access_is_independent_from_kite(release_world):
    client,identity,_=release_world
    assert route_policy('/api/v1/deployment/control/status','GET')=='configuration'
    assert route_policy('/api/v1/deployment/control/refresh','POST')=='configuration'
    assert not account_policy.read('member').features['kite']
    assert client.get('/api/v1/deployment/control/status').status_code==403
    grant()
    response=client.get('/api/v1/deployment/control/status')
    assert response.status_code==200,response.text
    payload=response.json()
    assert payload['release_state']=='behind'
    assert payload['github_main_sha']==SHA1 and payload['fetched_main_sha']==SHA0
    assert not payload['refresh_allowed']
    assert payload['public_frontend_sha']==SHA0
    assert 'forbidden-secret' not in response.text
    assert response.headers['cache-control']=='no-store, private'
    assert client.post('/api/v1/deployment/control/refresh').status_code==403
    revoke()
    assert client.get('/api/v1/deployment/control/status').status_code==403


def test_refresh_requires_explicit_grant_and_does_not_claim_deploy(release_world):
    client,identity,stack=release_world
    grant('refresh')
    allowed=client.get('/api/v1/deployment/control/status').json()
    assert allowed['refresh_allowed']
    result=client.post('/api/v1/deployment/control/refresh')
    assert result.status_code==200,result.text
    assert result.json()['outcome']=='queued_not_deployed'
    assert (stack/'trigger-fetch').exists()
    assert (stack/'control-request.json').exists()
    assert client.post('/api/v1/deployment/control/refresh').status_code==429
    assert client.post('/api/v1/deployment/trigger').status_code==429
    assert client.get('/api/v1/deployment/control/status').json()['published_frontend_sha']==SHA0
    assert client.get('/api/v1/deployment/control/status').json()['github_main_sha']==SHA1
    revoke()
    assert client.post('/api/v1/deployment/control/refresh').status_code==403
    assert client.post('/api/v1/deployment/trigger').status_code==403


def test_unverified_manager_or_unmanaged_branch_cannot_trigger(release_world):
    client,identity,stack=release_world
    identity['user']=ADMIN
    (stack/'status.json').write_text(json.dumps({'manager_pid':123,'release_ref':'origin/main'}))
    assert client.post('/api/v1/deployment/control/refresh').status_code==503
    assert not (stack/'trigger-fetch').exists()
    (stack/'status.json').write_text(json.dumps({'manager_pid':42,'release_ref':'custom-ref'}))
    assert client.post('/api/v1/deployment/control/refresh').status_code==409
    assert not (stack/'trigger-fetch').exists()


def test_expired_scopes_and_simulation_fail_closed(release_world):
    client,identity,_=release_world
    granted=grant('refresh')
    with db._conn() as c:
        c.execute("UPDATE user_configuration_grants SET expires_at_ms=? WHERE user_id='member' AND section='releases'",(1,))
    assert client.get('/api/v1/deployment/control/status').status_code==200
    assert client.get('/api/v1/deployment/control/status').json()['refresh_allowed'] is False
    assert client.post('/api/v1/deployment/control/refresh').status_code==403
    identity['user']=UserContext(user_id='member',view='simulation',owner_uid='member')
    assert client.get('/api/v1/deployment/control/status').status_code==403


def test_sanitizes_error_codes_and_unverified_shas(release_world):
    client,identity,stack=release_world
    grant()
    (stack/'status.json').write_text(json.dumps({
      'manager_pid':42,'release_ref':'origin/main','release_stale':True,
      'release_failure_reason':'leak secret file: /etc/shadow',
      'release_target_commit':'not-a-sha',
      'app_url':'http://evil.example/internal',
      'secret':'something sensitive'
    }))
    result=client.get('/api/v1/deployment/control/status')
    assert result.status_code==200
    payload=result.json()
    assert payload['release_state']=='blocked'
    assert payload['failure_code'] is None
    assert payload['public_url'] is None
    assert payload['fetched_main_sha'] is None
    assert '/etc/shadow' not in result.text
    assert 'something sensitive' not in result.text


def test_sql_migration_preserves_other_grants(release_world):
    client,identity,stack=release_world
    from app.services.auth import configuration_policy as config
    old=config.replace_section('default','member','integrations',visible=True,
      grants=[{'action':'test','resource_id':'own','expires_at_ms':None}],expected_revision=0)
    user_store._init_table()  # idempotent migration after adding Release Control
    saved=config.read('member')
    assert saved['sections']['integrations']['visible']
    assert saved['sections']['integrations']['grants'][0]['action']=='test'
    assert not saved['sections']['releases']['visible']


def test_upgrading_legacy_policy_tables_preserves_grants_and_visibility(release_world):
    client,identity,stack=release_world
    with db._conn() as c:
        c.execute('DROP TABLE user_configuration_grants')
        c.execute('DROP TABLE user_configuration_sections')
        c.execute("""CREATE TABLE user_configuration_sections(
          user_id TEXT NOT NULL REFERENCES users(id), section TEXT NOT NULL
          CHECK(section IN ('brokers','telegram','integrations')),
          visible INTEGER NOT NULL CHECK(visible IN (0,1)), PRIMARY KEY(user_id,section))""")
        c.execute("""CREATE TABLE user_configuration_grants(
          user_id TEXT NOT NULL REFERENCES users(id), section TEXT NOT NULL
          CHECK(section IN ('brokers','telegram','integrations')),
          action TEXT NOT NULL CHECK(action IN ('create','update','test','recipients','reveal','merge')),
          resource_id TEXT NOT NULL CHECK(length(resource_id) BETWEEN 1 AND 128),
          expires_at_ms INTEGER, actor_id TEXT NOT NULL, updated_at_ms INTEGER NOT NULL,
          PRIMARY KEY(user_id,section,action,resource_id))""")
        c.execute("INSERT INTO user_configuration_sections VALUES('member','integrations',1)")
        c.execute("INSERT INTO user_configuration_grants VALUES('member','integrations','test','own',NULL,'default',1)")
    user_store._init_table()
    policy=configuration_policy.read('member')
    assert policy['sections']['integrations']['visible'] is True
    assert policy['sections']['integrations']['grants'][0]['action'] == 'test'
    assert not policy['sections']['releases']['visible']
    updated=configuration_policy.replace_section('default','member','releases',visible=True,
        grants=[{'action':'refresh','resource_id':'own','expires_at_ms':None}],
        expected_revision=policy['revision'])
    assert updated['sections']['releases']['grants'][0]['action']=='refresh'
    user_store._init_table()
    assert configuration_policy.read('member')['sections']['releases']['visible']


def test_release_grant_cannot_select_other_user_or_shared_scope(release_world):
    client,identity,stack=release_world
    current=configuration_policy.read('member')
    for scope in ('*','shared','global','other-user'):
        with pytest.raises(ValueError):
            configuration_policy.replace_section('default','member','releases',visible=True,
                grants=[{'action':'refresh','resource_id':scope,'expires_at_ms':None}],
                expected_revision=current['revision'])
    assert not configuration_policy.read('member')['sections']['releases']['visible']


def test_refresh_phase_is_only_checked_after_manager_acknowledges(release_world):
    client,identity,stack=release_world
    grant('refresh')
    request=client.post('/api/v1/deployment/control/refresh')
    assert request.status_code==200
    at=request.json()['requested_at_ms']
    assert client.get('/api/v1/deployment/control/status').json()['refresh_phase']=='queued'
    state=json.loads((stack/'status.json').read_text())
    state.update(release_trigger_consumed_at_ms=at+1,release_check_completed_at_ms=at,
                 release_check_result='ready')
    (stack/'status.json').write_text(json.dumps(state))
    assert client.get('/api/v1/deployment/control/status').json()['refresh_phase']=='processing'
    state.update(release_check_completed_at_ms=at+2)
    (stack/'status.json').write_text(json.dumps(state))
    assert client.get('/api/v1/deployment/control/status').json()['refresh_phase']=='checked'
    assert client.get('/api/v1/deployment/control/status').json()['release_state']=='behind'
