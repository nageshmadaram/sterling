"""No-network safety and classification tests for read-only public diagnostics."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import urllib.error

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('diagnose_public_routes', ROOT/'scripts/diagnose_public_routes.py')
subject = importlib.util.module_from_spec(spec)
spec.loader.exec_module(subject)


class FakeResponse:
    status = 200
    headers = {'CF-Ray': 'a5c562bc6e7151cb-BOS'}
    def __init__(self, body): self.body = body
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, amount): return self.body[:amount]


class FakeOpener:
    def __init__(self, response): self.response = response
    def open(self, request, timeout):
        assert timeout == 8
        assert request.get_header('User-agent') == 'Sterling-Launcher/1'
        assert request.get_header('X-sterling-launcher') == '1'
        if isinstance(self.response, Exception): raise self.response
        return self.response


def test_login_private_health_and_liveness_contracts():
    good = b'<form id="password-form"></form>'
    assert subject._evaluate_contract('login', 200, good) == 'PASS'
    assert subject._evaluate_contract('login', 200, good+b'id="root"') == 'FAIL'
    assert subject._evaluate_contract('private', 401, b'') == 'PASS'
    assert subject._evaluate_contract('private', 200, b'') == 'FAIL'
    assert subject._evaluate_contract('health', 200, b'{"status":"ok"}') == 'PASS'
    assert subject._evaluate_contract('health', 200, b'{"status":"ok","secrets":"x"}') == 'FAIL'
    assert subject._evaluate_contract('liveness', 200, b'{"service":"sterling-web","ready":true}') == 'PASS'
    assert subject._evaluate_contract('liveness', 403, b'') == 'FAIL'


def test_probe_success_reports_contract_without_body():
    r = subject.probe(('public /tma', subject.PUBLIC+'/tma','login'),
                      opener=FakeOpener(FakeResponse(b'<form id="password-form"></form>')))
    assert r['status']=='HTTP 200' and r['contract']=='PASS'
    assert r['ray']=='a5c562bc6e7151cb-BOS'
    assert 'body' not in r


def test_probe_reset_is_token_free_and_does_not_raise():
    exc = urllib.error.URLError(ConnectionResetError(104, 'secret token'))
    r = subject.probe(('public /tma',subject.PUBLIC+'/tma','login'), opener=FakeOpener(exc))
    assert r['status']=='ConnectionResetError(errno=104)' and r['contract']=='UNKNOWN'
    assert 'secret' not in repr(r)


def test_probe_http401_fails_closed_for_private_route():
    exc = urllib.error.HTTPError(subject.PUBLIC+'/api/v1/tma/data',401,'secret',{},None)
    r = subject.probe(('public protected API',subject.PUBLIC+'/api/v1/tma/data','private'),
                      opener=FakeOpener(exc))
    assert r['status']=='HTTP 401' and r['contract']=='PASS'
    assert 'secret' not in repr(r)


def test_signer_failures_do_not_leak_or_block_plain_routes():
    def bad(url): raise ValueError('sensitive release probe key')
    r = subject.probe(('public /',subject.PUBLIC+'/','login'),
                      opener=FakeOpener(FakeResponse(b'<form id="password-form"></form>')),
                      probe_header_fn=bad)
    assert r['contract']=='PASS' and r['signed'] is False
    assert 'sensitive' not in repr(r)


def test_response_headers_strictly_filtered():
    assert subject._safe_header({'CF-Ray': 'abc-BOS'},'CF-Ray')=='abc-BOS'
    assert subject._safe_header({'CF-Ray': 'secret=leak'},'CF-Ray')=='-'
