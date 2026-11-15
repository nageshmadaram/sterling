"""Pytest plugin for the local regression runner: no TCP connections except test-owned loopback listeners.

ASGI TestClient and mocked providers do not need sockets. Only ephemeral TCP
ports bound by this test are reachable. A missed mock cannot reach the operator's
backend or an external destination. No production import.
"""
import socket
import pytest

@pytest.fixture(autouse=True)
def _block_real_tcp(monkeypatch):
    allocated=set()
    original_bind=socket.socket.bind
    def test_bind(sock,address):
        result=original_bind(sock,address)
        if (sock.family in (socket.AF_INET,socket.AF_INET6)
                and sock.type == socket.SOCK_STREAM and address[0] in {"127.0.0.1","::1"}
                and address[1] == 0):
            allocated.add(sock.getsockname()[:2])
        return result
    def permitted(address):
        return (isinstance(address,tuple) and len(address)>=2
                and address[0] in {"127.0.0.1","::1"}
                and address[1] not in {8000,5180,5173,5174}
                and address[:2] in allocated)
    monkeypatch.setattr(socket.socket,"bind",test_bind)
    original_connect=socket.socket.connect
    original_connect_ex=socket.socket.connect_ex
    def blocked_connect(sock,address):
        if sock.family in (socket.AF_INET,socket.AF_INET6) and not (sock.type == socket.SOCK_STREAM and permitted(address)):
            raise AssertionError('Unmocked TCP connection blocked by Sterling regression runner')
        return original_connect(sock,address)
    def blocked_connect_ex(sock,address):
        if sock.family in (socket.AF_INET,socket.AF_INET6) and not (sock.type == socket.SOCK_STREAM and permitted(address)):
            raise AssertionError('Unmocked TCP connection blocked by Sterling regression runner')
        return original_connect_ex(sock,address)
    monkeypatch.setattr(socket.socket,'connect',blocked_connect)
    monkeypatch.setattr(socket.socket,'connect_ex',blocked_connect_ex)
