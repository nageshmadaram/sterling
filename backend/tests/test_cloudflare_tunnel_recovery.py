"""Hermetic regression tests for Cloudflare tunnel recovery diagnostics."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    'sterling_stack_cloudflare_test', ROOT / 'scripts/sterling_stack.py'
)
stack = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stack)


def test_cloudflare_diagnostics_classify_transport_without_leaking_detail():
    samples = (
        ('ERR Failed to dial a quic connection error="secret=abc"',
         'Tunnel QUIC UDP/7844 connection failed'),
        ('ERR failed to dial tcp 198.41.192.167:7844 token=secret',
         'Tunnel HTTP2 TCP/7844 connection failed'),
        ('ERR DNS lookup failed for private.example?token=secret',
         'Tunnel DNS lookup failed'),
        ('ERR failed to connect to origin 127.0.0.1 secret',
         'Tunnel origin connection failed'),
        ('ERR unexpected provider error key=secret',
         'Tunnel transport error'),
        ('INF Registered tunnel connection id=private',
         'Tunnel connection registered'),
    )
    for raw, expected in samples:
        observed = stack.cloudflared_diagnostic_event(raw)
        assert observed == expected
        assert 'secret' not in observed
        assert 'private' not in observed.lower()
    assert stack.cloudflared_diagnostic_event('INF retrying connection') == ''


def test_rotation_drops_old_public_readiness_error_and_callback(monkeypatch, tmp_path):
    monkeypatch.setattr(stack, 'STATE', tmp_path)
    manager = stack.Stack(SimpleNamespace(
        provider='cloudflare', hostname='', port=5180, dev=False, dev_port=5174
    ))
    manager.binary = '/usr/bin/cloudflared'
    manager.status.update(
        app_url='https://expired.trycloudflare.com',
        cloudflare_url='https://expired.trycloudflare.com',
        public_ready={'cloudflare': True},
        public_errors={'cloudflare': 'APP_gaierror(errno=-2)'},
        urls={'cloudflare': 'https://expired.trycloudflare.com'},
        mini_app_url='https://expired.trycloudflare.com/tma',
        callback_url='https://expired.trycloudflare.com/api/v1/kite/callback',
        telegram_menu_updated=True,
        tunnel_transport_diagnostic='Tunnel QUIC UDP/7844 connection failed',
    )
    monkeypatch.setattr(manager, 'stop_child', lambda name: None)
    commands = []
    def spawn(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(pid=123, stdout=())
    monkeypatch.setattr(stack.subprocess, 'Popen', spawn)

    manager.launch_tunnel()

    assert commands[0][-2:] == ['--url', 'http://127.0.0.1:5180']
    assert manager.status['app_url'] == ''
    assert manager.status['cloudflare_url'] == ''
    assert manager.status['public_ready'] == {'cloudflare': False}
    assert manager.status['public_errors'] == {'cloudflare': ''}
    assert manager.status['urls'] == {}
    assert manager.status['mini_app_url'] == ''
    assert manager.status['callback_url'] == ''
    assert manager.status['telegram_menu_updated'] is False
    assert manager.status['tunnel_transport_diagnostic'] == ''


def test_named_tunnel_preserves_hostname_but_not_old_verified_state(monkeypatch, tmp_path):
    monkeypatch.setattr(stack, 'STATE', tmp_path)
    manager = stack.Stack(SimpleNamespace(
        provider='cloudflare', hostname='https://app.example.test',
        port=5180, dev=False, dev_port=5174
    ))
    manager.binary = '/usr/bin/cloudflared'
    manager.status['public_ready'] = {'cloudflare': True}
    manager.status['urls'] = {'cloudflare': 'https://app.example.test'}
    monkeypatch.setattr(manager, 'stop_child', lambda name: None)
    monkeypatch.setattr(
        stack.subprocess, 'Popen',
        lambda command, **kwargs: SimpleNamespace(pid=123, stdout=()),
    )

    manager.launch_tunnel()

    assert manager.status['app_url'] == 'https://app.example.test'
    assert manager.status['cloudflare_url'] == manager.status['app_url']
    assert manager.status['public_ready'] == {'cloudflare': False}
    assert manager.status['urls'] == {}
    assert manager.status['callback_url'] == ''
