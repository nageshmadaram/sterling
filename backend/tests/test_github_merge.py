"""No network or real credentials: merge state, policy and audit boundary tests."""
import copy
from types import SimpleNamespace
import pytest
from app.services import github_merge as merge
from app.services import github_delivery as github

HEAD='a'*40
MERGED='b'*40
BODY='''Todo ID: 01458a3c125f
User summary: Show connection progress.
User detail: Display exact delivery evidence.
Why it matters: Explain where the change reached.
Verification: 1. Open Pull Requests and inspect the selected PR.
Validation: Synthetic tests passed; live integration pending.
Delivery status: Review branch; not deployed.
'''

@pytest.fixture
def world(monkeypatch):
    events=[];writes=[]
    value=SimpleNamespace(pull={'number':542,'title':'Delivery controls','head':{'sha':HEAD},
        'base':{'ref':'main','repo':{'full_name':github.REPOSITORY}},'state':'open','draft':False,
        'mergeable':True,'mergeable_state':'unstable','body':BODY},
        checks=[{'name':'Travis CI - Pull Request','provider':'travis-ci','provider_id':42,
                 'status':'queued','conclusion':None,'url':None,'execution':'unknown'}],
        protection={'enforce_admins':{'enabled':True},'required_status_checks':{'checks':[],'contexts':[]}},
        rules=[], confirmed=True, fail_write=False, fail_audit=False)
    def get(path,token):
        assert token=='synthetic-private-token'
        if path=='/pulls/542':return copy.deepcopy(value.pull)
        if path=='/branches/main/protection':return value.protection
        if path=='/rules/branches/main':return value.rules
        raise AssertionError('Unmocked GitHub path')
    def audit(uid,action,details):
        if value.fail_audit:raise github.Unavailable('audit unavailable')
        events.append((uid,action,details));return 'synthetic-audit-id'
    def write(number,token,payload):
        assert events[-1][1]=='github.merge_requested'
        writes.append((number,token,payload))
        if value.confirmed:value.pull.update(merged=True,merge_commit_sha=MERGED)
        if value.fail_write:raise github.Unavailable('uncertain transport')
        return {'merged':value.confirmed,'sha':MERGED}
    monkeypatch.setattr(merge.app_connection,'token',lambda **kw:'synthetic-private-token')
    monkeypatch.setattr(merge.app_connection,'generation',lambda:'original-config')
    monkeypatch.setattr(github,'repo_get',get)
    monkeypatch.setattr(github,'repo_merge',write)
    monkeypatch.setattr(github,'_checks',lambda *a:value.checks)
    monkeypatch.setattr(merge,'_audit',audit)
    monkeypatch.setattr(merge,'last_decision',lambda *a:None)
    monkeypatch.setattr(merge.configuration_policy,'require',lambda *a, **kw: {})
    value.events=events;value.writes=writes
    return value


def test_manual_ci_merge_pins_head_preserves_record_and_verifies_outcome(world):
    result=merge.merge('member',542,HEAD,True,'CI account billing is unavailable')
    assert result['status']=='merged' and result['merge_sha']==MERGED
    assert result['manual_ci'] is True
    number,token,payload=world.writes[0]
    assert number==542 and payload['sha']==HEAD and payload['merge_method']=='squash'
    assert 'Todo ID: 01458a3c125f' in payload['commit_message']
    assert 'CI account billing is unavailable' in payload['commit_message']
    assert 'not deployed' not in payload['commit_message']
    assert 'deployment is separate' in payload['commit_message']
    assert 'synthetic-private-token' not in str(result)
    assert world.events[-1][1]=='github.merge_confirmed'


@pytest.mark.parametrize('manual,reason',[(False,''),(False,'reason is long enough'),(True,'short')])
def test_unexecuted_advisory_ci_requires_explicit_reason_and_confirmation(world,manual,reason):
    with pytest.raises(github.Unavailable,match='give a reason'):
        merge.merge('member',542,HEAD,manual,reason)
    assert not world.writes and not world.events


@pytest.mark.parametrize('mode',['required','provider','missing','ruleset','policy','admin_bypass','head','draft','record','queue'])
def test_no_manual_override_of_required_or_unknown_merge_conditions(world,mode):
    expected=HEAD
    if mode in {'required','provider','missing'}:
        world.protection['required_status_checks']['checks']=[{'context':'Travis CI - Pull Request','app_id':99 if mode=='provider' else 42}]
        if mode=='provider':world.checks[0].update(status='completed',conclusion='success')
        if mode=='missing':world.checks=[]
    if mode=='ruleset':world.rules=[{'type':'required_status_checks','parameters':{'required_status_checks':[{'context':'Security','integration_id':None}]}}]
    if mode=='policy':world.protection=None
    if mode=='admin_bypass':world.protection['enforce_admins']['enabled']=False
    if mode=='head':expected='c'*40
    if mode=='draft':world.pull['draft']=True
    if mode=='record':world.pull['body']='Missing release fields'
    if mode=='queue':world.rules=[{'type':'merge_queue'}]
    with pytest.raises(github.Unavailable):merge.merge('member',542,expected,True,'Proceed without advisory CI today')
    assert not world.writes


def test_no_automatic_retry_or_green_claim_for_unverified_merge(world):
    world.confirmed=False
    with pytest.raises(github.Unavailable,match='not verified'):
        merge.merge('member',542,HEAD,True,'CI execution unavailable today')
    assert len(world.writes)==1 and world.events[-1][1]=='github.merge_unverified'


def test_timeout_can_only_be_confirmed_by_fresh_github_read(world):
    world.fail_write=True
    assert merge.merge('member',542,HEAD,True,'CI execution unavailable today')['status']=='merged'
    assert len(world.writes)==1


def test_audit_failure_or_revoked_permission_prevents_write(world,monkeypatch):
    world.fail_audit=True
    with pytest.raises(github.Unavailable):merge.merge('member',542,HEAD,True,'CI execution unavailable today')
    assert not world.writes
    world.fail_audit=False
    def refused(*args,**kwargs):raise PermissionError('revoked')
    monkeypatch.setattr(merge.configuration_policy,'require',refused)
    with pytest.raises(PermissionError):merge.merge('member',542,HEAD,True,'CI execution unavailable today')
    assert not world.writes


def test_successful_checks_do_not_need_manual_ci_exception(world):
    world.checks[0].update(status='completed',conclusion='success')
    assert merge.merge('member',542,HEAD,False,'')['manual_ci'] is False


def test_public_preview_never_returns_access_token_or_private_record(world):
    result=merge.public_preview('member',542)
    assert result['can_merge'] is True and result['requires_manual_ci'] is True
    assert '_token' not in result and '_body' not in result
    assert 'synthetic-private-token' not in str(result)


def test_replaced_or_disconnected_authorization_cannot_merge_with_captured_token(world,monkeypatch):
    generations=iter(['original-config','replacement-config'])
    monkeypatch.setattr(merge.app_connection,'generation',lambda:next(generations))
    with pytest.raises(github.Unavailable,match='authorization changed'):
        merge.merge('member',542,HEAD,True,'CI execution unavailable today')
    assert not world.writes and not world.events
