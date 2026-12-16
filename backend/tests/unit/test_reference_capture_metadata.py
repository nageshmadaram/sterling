import gzip
import hashlib
from email.message import Message

import pytest
from scripts import capture_stepup_reference as reference


HTML = ('<html><head><title>Reference page</title>'
        '<meta http-equiv="refresh" content="5"></head><body>'
        'Updated Time:10:00:00<table><tr>' + ''.join('<td>' + c + '</td>' for c in
        ['1.BSE', '100', 'BUY 10:00:00', '100 (Open)', '110 (high1)',
         '95', 'O:100 H:105 L:99', 'Buy/target :100']) + '</tr></table></body></html>')


class Response:
    status = 200

    def __init__(self, body=HTML.encode(), headers=(), url=reference.URL):
        self.body, self.url = body, url
        self.headers = Message()
        for name, value in headers:
            self.headers[name] = value

    def geturl(self):
        return self.url

    def read(self, limit):
        return self.body[:limit]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def test_capture_keeps_cache_metadata_without_changing_request_rows_or_raw(tmp_path, monkeypatch):
    response = Response(headers=[('Cache-Control', 'public, max-age=5'), ('Age', '3'),
                                ('ETag', '"version-a"'), ('CF-Cache-Status', 'HIT'),
                                ('Date', 'Wed, 16 Dec 2026 04:30:00 GMT'),
                                ('Set-Cookie', 'session=secret'), ('Authorization', 'secret'),
                                ('X-Api-Key', 'secret')])
    requests = []

    def open_response(request, timeout):
        requests.append((request, timeout))
        return response

    monkeypatch.setattr(reference, 'urlopen', open_response)
    result = reference.capture(tmp_path)
    assert result['metadata_schema'] == 1 and result['response_status'] == 200
    assert result['response_headers']['age'] == '3'
    assert result['response_headers']['etag'] == '"version-a"'
    assert result['response_headers']['cf-cache-status'] == 'HIT'
    assert not {'set-cookie', 'authorization', 'x-api-key'} & result['response_headers'].keys()
    assert 'secret' not in str(result)
    request, timeout = requests[0]
    assert request.get_method() == 'GET' and timeout == 15
    assert set(k.lower() for k in request.headers) == {'user-agent', 'accept'}
    assert result['rows'] == reference.parse(HTML)['rows']
    assert gzip.open(tmp_path / 'raw' / (result['content_sha256'] + '.html.gz'), 'rb').read() == response.body
    assert result['content_sha256'] == hashlib.sha256(response.body).hexdigest()
    assert result['page_metadata']['body_bytes'] == len(response.body)
    assert result['page_metadata']['page_update_times'] == ['10:00:00']
    assert result['page_metadata']['meta_refresh'] == ['5']


def test_absent_cache_headers_are_not_invented():
    result = reference.response_metadata(Response())
    assert result['response_headers'] == {} and result['response_headers_truncated'] == []


def test_repeated_headers_are_retained_and_bounded():
    response = Response(headers=[('Cache-Control', 'public'), ('Cache-Control', 'max-age=5'),
                                ('X-Cache', 'x' * 2000)])
    result = reference.response_metadata(response)
    assert result['response_headers']['cache-control'] == 'public, max-age=5'
    assert len(result['response_headers']['x-cache']) == reference.MAX_METADATA_VALUE
    assert result['response_headers_truncated'] == ['x-cache']


def test_response_page_excludes_query_fragment_and_userinfo():
    response = Response(url='https://user:password@marketmaddy.com/rgs1/ymad5new.php?token=secret#private')
    assert reference.response_metadata(response)['response_page'] == reference.URL


def test_markup_fingerprint_ignores_quotes_but_detects_new_controls():
    def metadata(html):
        return reference.page_metadata(html, body_bytes=len(html.encode()), charset='utf-8',
                                       parsed=reference.parse(html))
    first = metadata(HTML)
    quotes = metadata(HTML.replace('>100<', '>101<'))
    controls = metadata(HTML.replace('</body>', '<form><input><select></select></form><script></script></body>'))
    assert first['structure_sha256'] == quotes['structure_sha256']
    assert first['structure_sha256'] != controls['structure_sha256']
    assert [controls[k] for k in ('form_count', 'input_count', 'select_count', 'script_count')] == [1, 1, 1, 1]


def test_page_values_are_bounded():
    html = '<title>' + 'x' * 2000 + '</title>' + ('<meta http-equiv="refresh" content="' + '9' * 2000 + '">') * 12
    result = reference.page_metadata(html, body_bytes=len(html), charset='utf-8', parsed=reference.parse(html))
    assert len(result['title']) == reference.MAX_METADATA_VALUE
    assert all(len(v) <= reference.MAX_METADATA_VALUE for v in result['meta_refresh'])
    assert len(result['meta_refresh']) == 8


@pytest.mark.parametrize('response, message', [
    (Response(url='https://example.com/login'), 'Unexpected redirect'),
    (Response(body=b'x' * (reference.MAX_BODY + 1)), 'Response exceeded'),
])
def test_access_and_body_limits_remain_in_force(tmp_path, monkeypatch, response, message):
    monkeypatch.setattr(reference, 'urlopen', lambda *args, **kwargs: response)
    with pytest.raises(ValueError, match=message):
        reference.capture(tmp_path)
    assert not (tmp_path / 'raw').exists()
