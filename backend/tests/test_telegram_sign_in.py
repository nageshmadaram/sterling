"""Telegram sign-in: controller and linked users, refusal of unlinked accounts, token exchange."""
import hashlib, hmac, json, time
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest
from fastapi import HTTPException

from app.services.notifications import telegram_webapp_auth as auth

TOKEN = 'synthetic-token'


def signed(ident=123, age=0):
    data = {'user': json.dumps({'id': ident}), 'auth_date': str(int(time.time()) - age)}
    check = '\n'.join(f'{k}={v}' for k, v in sorted(data.items()))
    secret = hmac.new(b'WebAppData', TOKEN.encode(), hashlib.sha256).digest()
    data['hash'] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(data)


def user(uid, role='trader', active=True):
    return SimpleNamespace(id=uid, username=uid, role=role, is_active=active, token_version=0)


@pytest.fixture
def world(monkeypatch):
    from app.services.notifications import telegram, kite_telegram_store as store
    from app.services.auth import user_store
    users = {'default': user('default', 'admin'), 'asha': user('asha'), 'ravi': user('ravi', active=False)}
    links = {'asha': '456', 'ravi': '789'}
    monkeypatch.setattr(telegram, 'TELEGRAM_TOKEN', TOKEN)
    monkeypatch.setattr(telegram, 'TELEGRAM_CHAT_ID', '123')
    monkeypatch.setattr(user_store, 'bootstrap', lambda: None)
    monkeypatch.setattr(user_store, 'all_users', lambda: list(users.values()))
    monkeypatch.setattr(user_store, 'get_by_id', lambda uid: users.get(uid))
    monkeypatch.setattr(store, 'own_chat', lambda uid: SimpleNamespace(chat_id=links[uid], enabled=True) if uid in links else None)
    return users, links


def test_controller_maps_to_operator(world):
    assert auth.resolve_user(signed(123)).id == 'default'


def test_linked_chat_maps_to_its_own_user(world):
    assert auth.resolve_user(signed(456)).id == 'asha'


def test_unlinked_or_inactive_account_is_refused_with_its_chat_id(world):
    for ident in (999, 789):
        with pytest.raises(HTTPException) as e:
            auth.resolve_user(signed(ident))
        assert e.value.status_code == 403 and str(ident) in e.value.detail


def test_chat_linked_to_two_users_is_ambiguous(world):
    users, links = world
    users['mira'] = user('mira'); links['mira'] = '456'
    with pytest.raises(HTTPException) as e:
        auth.resolve_user(signed(456))
    assert e.value.status_code == 403


def test_stale_or_forged_data_is_401(world):
    for raw in (signed(456, age=3601), signed(456) + 'x', ''):
        with pytest.raises(HTTPException) as e:
            auth.resolve_user(raw)
        assert e.value.status_code == 401


@pytest.mark.asyncio
async def test_mini_app_requests_act_as_the_linked_user(world):
    request = SimpleNamespace(headers={'X-Telegram-Init-Data': signed(456)})
    with pytest.raises(HTTPException) as exc:
        await auth.tma_user(request)
    assert exc.value.status_code == 401


def test_exchange_issues_a_normal_session(world, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.v1.endpoints import auth as endpoints
    from app.core import tokens
    monkeypatch.setattr(endpoints, 'check_login', lambda request: None)
    monkeypatch.setattr(endpoints.mfa, 'challenge', lambda user: 'synthetic-challenge')
    monkeypatch.setattr(endpoints.mfa, 'status', lambda user_id: {'enrolled': False})
    monkeypatch.setattr('app.services.auth.login_activity.record', lambda *a, **k: None)
    app = FastAPI(); app.include_router(endpoints.router, prefix='/api/v1')
    with TestClient(app) as client:
        ok = client.post('/api/v1/auth/telegram', json={'init_data': signed(456)})
        assert ok.status_code == 200
        assert ok.json()['requires_totp'] is True
        assert ok.json()['challenge_token'] == 'synthetic-challenge'
        assert 'access_token' not in ok.json()
        refused = client.post('/api/v1/auth/telegram', json={'init_data': signed(999)})
        assert refused.status_code == 403 and '999' in refused.json()['detail']
