"""Pytest plugin for the local regression runner: no TCP connections to any server.

ASGI TestClient and mocked providers do not need sockets. This also prevents a
missed mock from reaching the operator's loopback backend. No production import.
"""
import socket
import pytest

@pytest.fixture(autouse=True)
def _block_real_tcp(monkeypatch):
    original_connect=socket.socket.connect
    original_connect_ex=socket.socket.connect_ex
    def blocked_connect(sock,address):
        if sock.family in (socket.AF_INET,socket.AF_INET6):
            raise AssertionError('Unmocked TCP connection blocked by Sterling regression runner')
        return original_connect(sock,address)
    def blocked_connect_ex(sock,address):
        if sock.family in (socket.AF_INET,socket.AF_INET6):
            raise AssertionError('Unmocked TCP connection blocked by Sterling regression runner')
        return original_connect_ex(sock,address)
    monkeypatch.setattr(socket.socket,'connect',blocked_connect)
    monkeypatch.setattr(socket.socket,'connect_ex',blocked_connect_ex)
