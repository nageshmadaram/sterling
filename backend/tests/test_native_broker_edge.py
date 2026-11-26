import logging

import pytest
from app.core.logging import redact_secrets, RedactSecretsFilter
from app.core.http_hardening import _should_audit


@pytest.mark.parametrize('field', ['code', 'auth_code', 'state'])
def test_native_oauth_values_are_redacted_even_in_uvicorn_access_records(field):
    secret = 'synthetic-private-value'
    path = '/api/v1/brokers/oauth/upstox/callback?' + field + '=' + secret
    assert secret not in redact_secrets('GET ' + path + ' HTTP/1.1')
    record = logging.LogRecord('uvicorn.access', logging.INFO, '', 0, '%s - "%s %s HTTP/%s" %d',
                               ('127.0.0.1', 'GET', path, '1.1', 303), None)
    assert RedactSecretsFilter().filter(record)
    assert secret not in record.getMessage()


def test_native_callbacks_are_audited_without_turning_ordinary_reads_into_writes():
    for provider in ('upstox', 'fyers'):
        assert _should_audit('GET', '/api/v1/brokers/oauth/' + provider + '/callback')
    assert not _should_audit('GET', '/api/v1/brokers/research')


def test_native_oauth_callback_is_a_provider_route_not_a_bearer_route(monkeypatch):
    # The provider redirect carries no Sterling bearer token. Its authority is
    # the one-use state + HttpOnly cookie, rechecked by the handler (store.consume
    # -> require_permission). The global workspace gate must not 401 it first.
    from fastapi import Depends, FastAPI
    from fastapi.testclient import TestClient
    from app.core.feature_access import enforce_feature_access, route_policy

    for provider in ('upstox', 'fyers'):
        assert route_policy('/api/v1/brokers/oauth/' + provider + '/callback', 'GET') == 'provider'
        assert route_policy('/api/v1/brokers/oauth/' + provider + '/callback', 'POST') == 'kite'
    for path in ('/api/v1/brokers/oauth/dhan/callback', '/api/v1/brokers/oauth/upstox/callback/x',
                 '/api/v1/brokers', '/api/v1/brokers/research/capture', '/api/v1/brokers/access/users'):
        assert route_policy(path, 'GET') == 'kite', path

    monkeypatch.setenv('ENVIRONMENT', 'production')
    app = FastAPI(dependencies=[Depends(enforce_feature_access)])

    @app.get('/api/v1/brokers/oauth/{broker}/callback')
    async def callback(broker: str):
        return {'reached': broker}

    @app.get('/api/v1/brokers')
    async def inventory():
        return {'private': True}

    with TestClient(app) as client:
        assert client.get('/api/v1/brokers/oauth/upstox/callback').status_code == 200
        assert client.get('/api/v1/brokers').status_code == 401


@pytest.mark.parametrize('production', [False, True])
def test_native_callback_uses_configured_named_origin(monkeypatch, production):
    from app.core import runtime_env
    from app.services.brokers import providers
    monkeypatch.setattr(runtime_env, 'is_production', lambda: production)
    monkeypatch.delenv('STERLING_BROKER_PUBLIC_ORIGIN', raising=False)
    monkeypatch.setenv('STERLING_CLOUDFLARE_HOSTNAME', 'https://sterling.example/')
    assert providers.redirect_uri('upstox') == 'https://sterling.example/api/v1/brokers/oauth/upstox/callback'
    monkeypatch.setenv('STERLING_BROKER_PUBLIC_ORIGIN', 'https://broker.sterling.example')
    assert providers.public_origin() == 'https://broker.sterling.example'


@pytest.mark.parametrize('origin', ['http://sterling.example', 'https://user:pass@sterling.example',
    'https://sterling.example/path', 'https://sterling.example?redirect=bad', 'https://sterling.example#bad'])
def test_native_callback_rejects_invalid_named_origin(monkeypatch, origin):
    from app.services.brokers import providers, store
    monkeypatch.delenv('STERLING_BROKER_PUBLIC_ORIGIN', raising=False)
    monkeypatch.setenv('STERLING_CLOUDFLARE_HOSTNAME', origin)
    with pytest.raises(store.Unavailable):
        providers.public_origin()
