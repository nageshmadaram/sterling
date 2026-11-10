"""Isolated fail-closed security tests; no Kite/network connections required."""
import asyncio
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "operator_guard.py"
SPEC = importlib.util.spec_from_file_location("syndicate_operator_guard", MODULE_PATH)
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)

SECRET = "a-test-only-operator-secret-with-at-least-32-characters"


def request(path="/api/kite/order", method="POST", headers=None):
    delivered = []

    async def downstream(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        delivered.append(message)

    scope = {"type": "http", "path": path, "method": method, "headers": headers or []}
    asyncio.run(guard.LegacyOperatorGuard(downstream)(scope, receive, send))
    return delivered[0]["status"], delivered


class OperatorGateTests(unittest.TestCase):
    def test_unconfigured_denies_sensitive_endpoint(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": ""}):
            status, _ = request()
        self.assertEqual(503, status)

    def test_short_secret_fails_closed(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": "short"}):
            status, _ = request(headers=[(b"authorization", b"Bearer short")])
        self.assertEqual(503, status)

    def test_no_bearer_is_unauthorized(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            status, messages = request()
        self.assertEqual(401, status)
        self.assertIn((b"cache-control", b"no-store"), messages[0]["headers"])

    def test_wrong_bearer_is_unauthorized(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            status, _ = request(headers=[(b"authorization", b"Bearer incorrect")])
        self.assertEqual(401, status)

    def test_duplicate_authorization_rejected(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            header = (b"authorization", ("Bearer " + SECRET).encode())
            status, _ = request(headers=[header, header])
        self.assertEqual(401, status)

    def test_authorized_request_passes_to_handler(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            status, _ = request(headers=[(b"authorization", ("Bearer " + SECRET).encode())])
        self.assertEqual(200, status)

    def test_kill_switch_requires_auth(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            status, _ = request(path="/kill-switch")
        self.assertEqual(401, status)

    def test_health_requires_auth(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            status, _ = request(path="/health", method="GET")
        self.assertEqual(401, status)

    def test_docs_require_auth(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            status, _ = request(path="/openapi.json", method="GET")
        self.assertEqual(401, status)

    def test_static_root_can_load(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": ""}):
            status, _ = request(path="/", method="GET")
        self.assertEqual(200, status)

    def test_cross_origin_default_deny(self):
        with patch.dict(os.environ, {"SYNDICATE_CORS_ORIGINS": ""}):
            self.assertEqual([], guard.trusted_cors_origins())

    def test_explicit_origin_and_localhost_allowed(self):
        with patch.dict(os.environ, {
            "SYNDICATE_CORS_ORIGINS": "https://www.sterlinghq.me,http://127.0.0.1:5180"
        }):
            self.assertEqual(
                ["https://www.sterlinghq.me", "http://127.0.0.1:5180"],
                guard.trusted_cors_origins(),
            )

    def test_wildcard_and_insecure_remote_origin_denied(self):
        for origin in ("*", "https://*.sterlinghq.me", "http://example.com"):
            with self.subTest(origin=origin):
                with patch.dict(os.environ, {"SYNDICATE_CORS_ORIGINS": origin}):
                    with self.assertRaises(RuntimeError):
                        guard.trusted_cors_origins()

    def test_paper_mode_accepts_paper_only(self):
        for value in ("true", "TRUE", " true "):
            with self.subTest(value=value):
                guard.require_paper_only(configured_at_import=True, runtime_setting=value)

    def test_paper_mode_rejects_live_and_unset_values(self):
        for value in ("false", "FALSE", "0", "off", "", " true,false "):
            with self.subTest(value=value):
                with self.assertRaises(RuntimeError):
                    guard.require_paper_only(configured_at_import=True, runtime_setting=value)

    def test_paper_mode_rejects_post_import_flip(self):
        with self.assertRaises(RuntimeError):
            guard.require_paper_only(configured_at_import=False, runtime_setting="true")

    def test_legacy_runtime_enforces_paper_mode_at_two_entrypoints(self):
        main_source = (MODULE_PATH.parent / "main.py").read_text(encoding="utf-8")
        self.assertEqual(2, main_source.count("require_paper_only("))

    def test_source_does_not_echo_broker_token(self):
        main_source = (MODULE_PATH.parent / "main.py").read_text(encoding="utf-8")
        self.assertNotIn('"access_token": final_token', main_source)

    def test_browser_does_not_persist_sensitive_broker_credentials(self):
        page = (MODULE_PATH.parent / "syndicate_signal_terminal.html").read_text(encoding="utf-8")
        self.assertNotIn("localStorage.setItem('syndicate_access_token'", page)
        self.assertNotIn("localStorage.setItem('syndicate_api_secret'", page)
        self.assertNotIn("data.access_token", page)

    def test_websocket_refused(self):
        messages = []
        async def unused(scope, receive, send):
            raise AssertionError("untrusted WebSocket passed")
        async def send(message):
            messages.append(message)
        async def receive():
            return {"type": "websocket.connect"}
        asyncio.run(guard.LegacyOperatorGuard(unused)(
            {"type": "websocket", "path": "/ws", "headers": []},
            receive, send
        ))
        self.assertEqual([{"type": "websocket.close", "code": 4403}], messages)


if __name__ == "__main__":
    unittest.main()
