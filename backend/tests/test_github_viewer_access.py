"""Full HTTP admission for GitHub-only viewers. Disposable DB and mocked providers."""
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from app.core.auth import UserContext, get_current_user
from app.core.feature_access import enforce_feature_access, route_policy
from app.api.v1.endpoints import pull_request_report as report
from app.services import db
from app.services.auth import user_store, configuration_policy, account_policy

@pytest.fixture
def world(tmp_path,monkeypatch):
    monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'access.db'));assert db.init()
    user_store._init_table();monkeypatch.setattr(user_store,'_users',{})
    user_store.add('primary','Synthetic-password-123',role='admin',user_id='default')
    user_store.add('viewer','Synthetic-password-123',user_id='viewer')
    configuration_policy.replace_section('default','viewer','integrations',visible=True,grants=[],expected_revision=0)
    monkeypatch.setattr(report.app_connection,'status',lambda:{'connected':False,'configured':False,'error':None})
    monkeypatch.setattr(report.delivery,'runtime_snapshot',lambda:{'scope':'synthetic runtime'})
    monkeypatch.setattr(report,'_CACHE',{'at':0.,'report':None,'failed_until':0.})
    monkeypatch.setattr(report,'_collect',lambda:{'repository':'nageshmadaram/sterling','open_count':0,'stale':False})
    app=FastAPI(dependencies=[Depends(enforce_feature_access)]);app.include_router(report.router,prefix='/api/v1')
    app.dependency_overrides[get_current_user]=lambda:UserContext(user_id='viewer')
    async def identity(_request):return UserContext(user_id='viewer')
    monkeypatch.setattr('app.core.feature_access.get_current_user',identity)
    return TestClient(app)

@pytest.mark.parametrize('path',['pull-request-report','delivery-view','github-connection'])
def test_viewer_can_read_github_with_kite_disabled(world,path):
    assert account_policy.read('viewer').features['kite'] is False
    response=world.get('/api/v1/ops/'+path)
    assert response.status_code==200,response.text
    if path=='github-connection':assert response.json()['can_configure'] is False

@pytest.mark.parametrize('path',['pull-request-report','delivery-view'])
def test_revocation_is_enforced_on_the_next_read(world,path):
    revision=configuration_policy.read('viewer')['revision']
    configuration_policy.replace_section('default','viewer','integrations',visible=False,grants=[],expected_revision=revision)
    assert world.get('/api/v1/ops/'+path).status_code==403

@pytest.mark.parametrize(('method','path','body'),[
    ('put','github-connection/config',{'client_id':'Iv1.synthetic','private_key':'not a real key'}),
    ('delete','github-connection',None),('get','github-merge/1',None),
    ('post','github-merge/1',{'expected_head_sha':'a'*40}),
])
def test_viewing_does_not_grant_setup_disconnect_or_merge(world,method,path,body):
    kwargs={'json':body} if body is not None else {}
    assert getattr(world,method)('/api/v1/ops/'+path,**kwargs).status_code==403

def test_only_exact_get_report_routes_leave_kite_admission():
    for path in ('/api/v1/ops/pull-request-report','/api/v1/ops/delivery-view'):
        assert route_policy(path,'GET')=='configuration'
        assert route_policy(path,'POST')=='kite'
    assert route_policy('/api/v1/ops/live-status','GET')=='kite'
    assert route_policy('/api/v1/kite/orders','POST')=='kite'

@pytest.mark.parametrize('path',['pull-request-report','delivery-view'])
def test_kite_grant_cannot_bypass_github_revocation(world,path):
    revision=account_policy.read('viewer').revision
    account_policy.set_features('default','viewer',{'kite':True,'radio':False,'tv':False},revision)
    revision=configuration_policy.read('viewer')['revision']
    configuration_policy.replace_section('default','viewer','integrations',visible=False,grants=[],expected_revision=revision)
    assert account_policy.read('viewer').features['kite'] is True
    assert world.get('/api/v1/ops/'+path).status_code==403
