"""Explicit, audited PR merges. Never changes checks, rules or deployment state."""
import base64
import json
import re
import threading
import time
from app.services import github_delivery as github
from app.services import github_app_connection as app_connection
from app.services import db, work_record
from app.services.auth import account_policy, configuration_policy

_LOCK=threading.Lock()


def _audit(uid, action, details):
    try:
        with db._conn() as connection:
            connection.execute('BEGIN IMMEDIATE')
            return account_policy.audit(connection, uid, uid, action, {}, details, int(time.time()*1000))
    except Exception:
        raise github.Unavailable('Merge audit storage is unavailable; refresh before retrying') from None


def last_decision(uid, number):
    try:
        with db._conn() as c:
            rows=c.execute("SELECT action,after_json,created_at_ms FROM auth_audit_events WHERE actor_id=? AND action LIKE 'github.merge_%' ORDER BY created_at_ms DESC LIMIT 50",(uid,)).fetchall()
        for row in rows:
            data=json.loads(row['after_json'])
            if data.get('pr')==number:
                return {**data,'action':row['action'],'recorded_at_ms':row['created_at_ms']}
    except Exception:
        raise github.Unavailable('Merge decision history is unavailable') from None
    return None


def _record(body, head, token):
    document=None
    pending=work_record.values(body,'Todo ID')
    if pending and work_record.PENDING_ID.fullmatch(pending[0]):
        raw=github.repo_get('/contents/'+work_record.PENDING_PATH+'?ref='+head,token)
        if raw.get('encoding')!='base64' or raw.get('size',2_000_001)>2_000_000:
            raise github.Unavailable('Pending tracking record could not be verified')
        try:document=base64.b64decode(raw['content']).decode('utf-8')
        except Exception:raise github.Unavailable('Pending tracking record could not be read') from None
    return work_record.validate(body, document)


def preview(uid, number):
    configuration_policy.require(uid,'integrations','merge','github',administrator_only=True)
    generation=app_connection.generation()
    token=app_connection.token(write=True)
    if not token:raise github.Unavailable('Connect GitHub before merging')
    pull=github.repo_get(f'/pulls/{number}',token)
    head=(pull.get('head') or {}).get('sha')
    if pull.get('number')!=number or not github._SHA.fullmatch(str(head or '')):
        raise github.Unavailable('Pull request identity is unavailable')
    if (pull.get('base') or {}).get('ref')!='main' or ((pull.get('base') or {}).get('repo') or {}).get('full_name')!=github.REPOSITORY:
        raise github.Unavailable('Only Sterling pull requests targeting main can merge here')
    checks=github._checks(head,token)
    blockers=[]
    if pull.get('state')!='open' or pull.get('draft'):
        blockers.append('PR must be open and ready for review')
    if pull.get('mergeable') is not True or pull.get('mergeable_state') not in {'clean','unstable','has_hooks'}:
        blockers.append('GitHub has not reported a mergeable, current PR; refresh or resolve its blockers')
    required=[]
    try:
        protection=github.repo_get('/branches/main/protection',token)
        if not isinstance(protection,dict) or protection.get('enforce_admins',{}).get('enabled') is not True:
            raise ValueError()
        policy=protection.get('required_status_checks') or {}
        for check in policy.get('checks',[]):required.append({'name':check['context'],'provider_id':check.get('app_id')})
        for name in policy.get('contexts',[]):
            if not any(r['name']==name for r in required):required.append({'name':name,'provider_id':None})
        rules=github.repo_get('/rules/branches/main',token)
        if not isinstance(rules,list):raise ValueError()
        for rule in rules:
            if rule.get('type')=='merge_queue':blockers.append('Use the GitHub merge queue for this repository rule')
            if rule.get('type')=='required_status_checks':
                for check in rule['parameters']['required_status_checks']:
                    required.append({'name':check['context'],'provider_id':check.get('integration_id')})
    except (github.Unavailable,KeyError,TypeError,ValueError,AttributeError):
        blockers.append('Cannot verify branch protection and rulesets; enable Administration read access and refresh')
    for need in required:
        matching=[c for c in checks or [] if c['name']==need['name'] and
                  (need['provider_id'] in (None,-1) or c.get('provider_id')==need['provider_id'])]
        if not matching or any(c['status']!='completed' or c['conclusion'] not in {'success','neutral','skipped'} for c in matching):
            blockers.append('Required check is not satisfied: '+need['name'])
    body=pull.get('body') or ''
    if not isinstance(body,str) or len(body)>65_536:raise github.Unavailable('PR release record is unavailable')
    errors=_record(body,head,token)
    if errors:blockers.append('Complete the PR work record: '+'; '.join(errors))
    needs_manual=not checks or any(c['status']!='completed' or c['conclusion']!='success' for c in checks)
    return {'number':number,'title':str(pull.get('title') or '')[:200],'head_sha':head,
            'can_merge':not blockers,'blockers':blockers,'checks':checks,'required_checks':required,
            'requires_manual_ci':needs_manual,'last_decision':last_decision(uid,number),
            '_body':body,'_token':token,'_generation':generation}


def public_preview(uid, number):
    return {k:v for k,v in preview(uid,number).items() if not k.startswith('_')}


def merge(uid, number, expected_head, manual_ci, reason):
    """No retries on unknown outcomes, no forced checks, no automatic deployment."""
    with _LOCK, app_connection._LOCK:
        state=preview(uid,number)
        if state['head_sha']!=expected_head:raise github.Unavailable('The PR changed; review its latest commit before merging')
        if not state['can_merge']:raise github.Unavailable('Merge blocked: '+'; '.join(state['blockers']))
        if (state['requires_manual_ci'] and manual_ci is not True) or (manual_ci is True and len(reason.strip())<10):
            raise github.Unavailable('Confirm continuation without advisory CI and give a reason')
        configuration_policy.require(uid,'integrations','merge','github',administrator_only=True)
        if app_connection.generation()!=state['_generation']:
            raise github.Unavailable('GitHub authorization changed; reconnect and review again')
        decision={'pr':number,'head_sha':expected_head,'manual_ci':bool(manual_ci),
                  'reason':reason.strip(),'ci_snapshot':state['checks'],'status':'requested'}
        event=_audit(uid,'github.merge_requested',decision)
        body=re.sub(r'^Delivery status:.*$',
            'Delivery status: Source merged through Sterling; deployment is separate. Live-trading NO-GO remains.',state['_body'],flags=re.M)
        body+='\n\nSterling merge decision: '+json.dumps({**decision,'event_id':event},ensure_ascii=True)
        payload={'sha':expected_head,'merge_method':'squash','commit_title':state['title']+f' (#{number})','commit_message':body}
        response=None
        try:response=github.repo_merge(number,state['_token'],payload)
        except github.Unavailable:pass
        # GitHub is authoritative. A successful request alone is not enough.
        try:
            actual=github.repo_get(f'/pulls/{number}',state['_token'])
            confirmed=(actual.get('number')==number and actual.get('merged') is True
                       and (actual.get('base') or {}).get('ref')=='main'
                       and ((actual.get('base') or {}).get('repo') or {}).get('full_name')==github.REPOSITORY
                       and (actual.get('head') or {}).get('sha')==expected_head
                       and github._SHA.fullmatch(str(actual.get('merge_commit_sha') or '')))
        except github.Unavailable:
            actual={};confirmed=False
        if not confirmed:
            _audit(uid,'github.merge_unverified',{**decision,'status':'unverified'})
            raise github.Unavailable('Merge was not verified. Refresh GitHub before retrying; required rules or permissions may have refused it')
        result={**decision,'status':'merged','merge_sha':actual['merge_commit_sha'],'merged_by':(actual.get('merged_by') or {}).get('login'),'event_id':event}
        _audit(uid,'github.merge_confirmed',result)
        with github._REPO_LOCK:
            github._REPO_CACHE.clear()
        return result
