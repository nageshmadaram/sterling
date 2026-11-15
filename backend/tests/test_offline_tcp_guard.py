"""Local integration fixtures may talk only to their own allocated endpoints."""
import importlib.util
from pathlib import Path
import socket
import pytest

@pytest.fixture
def guarded_tcp(monkeypatch):
    path=Path(__file__).resolve().parents[2]/'frontend/scripts/offline_test_guard.py'
    spec=importlib.util.spec_from_file_location('guard_under_test',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._block_real_tcp.__wrapped__(monkeypatch)

@pytest.mark.parametrize('method',['connect','connect_ex'])
@pytest.mark.parametrize('address',[('127.0.0.1',8000),('127.0.0.1',5180),('127.0.0.1',12345),('192.0.2.1',443)])
def test_operator_and_external_ports_stay_blocked(guarded_tcp,method,address):
    with socket.socket() as client:
        with pytest.raises(AssertionError,match='Unmocked TCP connection blocked'):
            getattr(client,method)(address)

@pytest.mark.parametrize('method',['connect','connect_ex'])
def test_own_ephemeral_listener_is_reachable(guarded_tcp,method):
    with socket.socket() as server:
        server.bind(('127.0.0.1',0));server.listen(1)
        with socket.socket() as client:
            result=getattr(client,method)(server.getsockname())
            assert result in (None,0)
            connection,_=server.accept()
            connection.close()

def test_wildcard_listener_does_not_grant_loopback_access(guarded_tcp):
    with socket.socket() as server:
        server.bind(('0.0.0.0',0));server.listen(1)
        with socket.socket() as client:
            with pytest.raises(AssertionError,match='Unmocked TCP connection blocked'):
                client.connect(('127.0.0.1',server.getsockname()[1]))
