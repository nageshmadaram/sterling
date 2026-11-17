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
