"""Admin-owned installation authentication, with synthetic keys and no network."""
import base64
import json
from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from app.services import github_app_connection as app
from app.services import github_delivery as delivery

@pytest.fixture
def world(monkeypatch):
    store={};calls=[];clock=SimpleNamespace(now=10000)
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    pem=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.TraditionalOpenSSL,serialization.NoEncryption()).decode()
    monkeypatch.setenv('STERLING_SECRET_KEY','synthetic-admin-encryption-'+'x'*40)
    monkeypatch.setattr(delivery,'_read',lambda k:store.get(k,''))
    monkeypatch.setattr(delivery,'_write',lambda k,v:store.__setitem__(k,v))
    monkeypatch.setattr(app,'_TOKENS',{})
    monkeypatch.setattr(app,'_FAILURES',{})
    monkeypatch.setattr(app,'time',SimpleNamespace(time=lambda:clock.now))
    def request(url,**kw):
        calls.append((url,kw))
        if url.endswith('/installation'):
            return {'id':42,'account':{'login':'nageshmadaram'},'suspended_at':None}
        assert url=='https://api.github.com/app/installations/42/access_tokens'
        assert kw['method']=='POST'
        assert kw['json_body']['repositories']==['sterling']
        return {'token':'synthetic-installation-'+str(len(calls)),
            'expires_at':datetime.fromtimestamp(clock.now+3600,timezone.utc).isoformat(),
            'permissions':kw['json_body']['permissions'],
            'repositories':[{'full_name':delivery.REPOSITORY}]}
    monkeypatch.setattr(delivery,'_request',request)
    return SimpleNamespace(store=store,calls=calls,key=key,pem=pem,clock=clock,request=request)


def test_app_jwt_uses_client_id_rs256_and_bounded_clock(world):
    jwt=app._jwt({'client_id':'Iv1.syntheticClient','private_key':world.pem})
    header,payload,signature=jwt.split('.')
    decode=lambda s:base64.urlsafe_b64decode(s+'='*(-len(s)%4))
    assert json.loads(decode(header))=={'alg':'RS256','typ':'JWT'}
    assert json.loads(decode(payload))=={'iat':9940,'exp':10540,'iss':'Iv1.syntheticClient'}
    world.key.public_key().verify(decode(signature),(header+'.'+payload).encode(),padding.PKCS1v15(),hashes.SHA256())


def test_shared_encrypted_storage_read_scope_write_scope_and_automatic_renewal(world):
    app.configure('Iv1.syntheticClient',world.pem)
    assert world.pem not in str(world.store) and 'PRIVATE KEY' not in str(world.store)
    first=app.token()
    assert app.token()==first  # shared App token is reserved for privileged administrator merges
    assert len(world.calls)==2  # Reads reuse the tested token.
    status=app.status()
    assert status['connected'] and status['managed_by_admin'] and status['key_saved']
    assert first not in json.dumps(status) and 'private_key' not in json.dumps(status)
    assert world.calls[-1][1]['json_body']['permissions']['contents']=='read'
    assert app.token(write=True)!=first
    assert world.calls[-1][1]['json_body']['permissions']['contents']=='write'
    world.clock.now+=3541
    assert app.token()!=first
    app.disconnect()
    assert app.token()=='' and not app.status()['connected'] and not app._TOKENS


@pytest.mark.parametrize('failure',['wrong_owner','suspended','foreign_repo','permissions','expiry','transport'])
def test_failed_replacement_preserves_previous_working_connection(world,monkeypatch,failure):
    app.configure('Iv1.syntheticClient',world.pem)
    before=dict(world.store);token=app.token()
    def request(url,**kw):
        if failure=='transport':raise delivery.Unavailable('GitHub could not be reached or access was refused')
        value=world.request(url,**kw)
        if url.endswith('/installation'):
            if failure=='wrong_owner':value['account']['login']='another-owner'
            if failure=='suspended':value['suspended_at']='2026-11-01'
        else:
            if failure=='foreign_repo':value['repositories']=[{'full_name':'another/repo'}]
            if failure=='permissions':value['permissions']={}
            if failure=='expiry':value['expires_at']='invalid'
        return value
    monkeypatch.setattr(delivery,'_request',request)
    with pytest.raises(delivery.Unavailable):app.configure('Iv1.replacementClient',world.pem)
    assert world.store==before and app.token()==token


def test_invalid_credentials_insecure_storage_and_corruption_fail_closed(world,monkeypatch):
    for client,pem in [('123456',world.pem),('Iv1.syntheticClient','not a PEM'),('Iv1.syntheticClient','x'*20001)]:
        with pytest.raises(delivery.Unavailable):app.configure(client,pem)
    assert not world.calls and not world.store
    monkeypatch.delenv('STERLING_SECRET_KEY')
    with pytest.raises(delivery.Unavailable,match='secure server storage'):app.configure('Iv1.syntheticClient',world.pem)
    assert not world.calls and not world.store
    world.store[app._KEY]='plaintext-synthetic-key'
    assert not app.status()['connected']
    with pytest.raises(delivery.Unavailable):app.token()


def test_expired_token_refresh_failure_never_reuses_saved_token(world,monkeypatch):
    app.configure('Iv1.syntheticClient',world.pem);old=app.token()
    world.clock.now+=3601
    monkeypatch.setattr(delivery,'_request',lambda *a,**kw:(_ for _ in ()).throw(delivery.Unavailable('GitHub refused access')))
    status=app.status()
    assert not status['connected'] and status['needs_reconnect']
    assert old not in str(status)
    with pytest.raises(delivery.Unavailable):app.token()


def test_personal_authorizations_are_never_used_as_shared_credentials(world):
    delivery._save('alice','auth',{'token':'synthetic-personal-token'})
    assert not app.token() and not app.status()['connected']
