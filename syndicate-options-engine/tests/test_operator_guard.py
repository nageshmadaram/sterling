"""Isolated fail-closed security tests; no Kite/network connections required."""
import ast
import asyncio
import importlib.util
import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "operator_guard.py"
SPEC = importlib.util.spec_from_file_location("syndicate_operator_guard", MODULE_PATH)
guard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(guard)

SECRET = "a-test-only-operator-secret-with-at-least-32-characters"


def request(path="/api/kite/order", method="POST", headers=None,
            peer="127.0.0.1", host="127.0.0.1:9000"):
    delivered = []

    async def downstream(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        delivered.append(message)

    request_headers = [(b"host", host.encode("ascii")), *(headers or [])]
    scope = {
        "type": "http", "path": path, "method": method,
        "client": (peer, 38000), "headers": request_headers,
    }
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

    def test_remote_peer_denied_even_with_valid_bearer(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            auth = (b"authorization", ("Bearer " + SECRET).encode())
            for peer in ("192.168.1.22", "10.0.0.5", "2001:db8::1"):
                with self.subTest(peer=peer):
                    status, _ = request(peer=peer, headers=[auth])
                    self.assertEqual(403, status)

    def test_public_host_denied_even_from_loopback_proxy(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            auth = (b"authorization", ("Bearer " + SECRET).encode())
            for host in ("www.sterlinghq.me", "192.168.1.5:9000", "evil.localhost.attacker"):
                with self.subTest(host=host):
                    status, _ = request(host=host, headers=[auth])
                    self.assertEqual(403, status)

    def test_cf_forwarding_headers_denied_even_when_host_is_local(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            auth = (b"authorization", ("Bearer " + SECRET).encode())
            for name in (
                b"cf-ray", b"cf-connecting-ip", b"x-forwarded-host",
                b"x-forwarded-for", b"x-forwarded-proto", b"cf-visitor",
                b"x-real-ip", b"true-client-ip", b"x-original-host",
                b"forwarded",
            ):
                with self.subTest(header=name):
                    status, _ = request(headers=[auth, (name, b"public-route")])
                    self.assertEqual(403, status)

    def test_cross_site_origin_and_fetch_metadata_denied(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            auth = (b"authorization", ("Bearer " + SECRET).encode())
            for origin in (b"https://evil.example", b"null", b"http://127.0.0.1:9999"):
                with self.subTest(origin=origin):
                    status, _ = request(headers=[auth, (b"origin", origin)])
                    self.assertEqual(403, status)
            status, _ = request(headers=[auth, (b"sec-fetch-site", b"cross-site")])
            self.assertEqual(403, status)
            status, _ = request(headers=[
                auth, (b"origin", b"http://127.0.0.1:9000"),
                (b"sec-fetch-site", b"same-origin")
            ])
            self.assertEqual(200, status)

    def test_legacy_public_root_not_exposed_on_public_host(self):
        status, _ = request(path="/", method="GET", host="www.sterlinghq.me")
        self.assertEqual(403, status)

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

    def test_retired_engine_has_no_mutating_kite_order_apis(self):
        source = (MODULE_PATH.parent / "syndicate_kite_engine.py").read_text()
        for method in (
            "place_order", "modify_order", "cancel_order",
            "place_gtt", "modify_gtt", "delete_gtt", "order_history",
        ):
            with self.subTest(method=method):
                self.assertNotIn("self.kite." + method, source)
        module = ast.parse(source)
        cls = next(
            n for n in module.body
            if isinstance(n, ast.ClassDef) and n.name == "KiteOrderRouter"
        )
        close = next(
            n for n in cls.body
            if isinstance(n, ast.AsyncFunctionDef) and n.name == "safe_close_position"
        )
        self.assertIsInstance(close.body[0], ast.If)
        self.assertIsInstance(close.body[0].test, ast.Compare)

    def test_legacy_router_rejects_real_money_mode_without_broker_imports(self):
        """Exercise just __init__ without importing or initializing Kite."""
        router_source = (MODULE_PATH.parent / "syndicate_kite_engine.py").read_text(
            encoding="utf-8"
        )
        module = ast.parse(router_source)
        cls = next(
            n for n in module.body
            if isinstance(n, ast.ClassDef) and n.name == "KiteOrderRouter"
        )
        initializer = next(
            n for n in cls.body
            if isinstance(n, ast.FunctionDef) and n.name == "__init__"
        )
        isolated = ast.Module(body=[
            ast.ImportFrom(
                module="__future__", names=[ast.alias(name="annotations")], level=0
            ),
            initializer,
        ], type_ignores=[])
        namespace = {}
        exec(compile(ast.fix_missing_locations(isolated), "<legacy-router-init>", "exec"),
             namespace)
        initial = namespace["__init__"]
        class Dummy:
            pass
        for paper_mode in (False, None, 0, "true"):
            with self.subTest(paper_mode=paper_mode):
                with self.assertRaises(RuntimeError):
                    initial(Dummy(), None, None, {}, paper_mode=paper_mode)
        dummy = Dummy()
        initial(dummy, None, None, {}, paper_mode=True)
        self.assertIs(dummy.paper_mode, True)

    def test_mutated_legacy_router_cannot_send_live_order(self):
        """Execute both broker-order entrypoints with an unsafe mutated router."""
        router_source = (MODULE_PATH.parent / "syndicate_kite_engine.py").read_text(
            encoding="utf-8"
        )
        module = ast.parse(router_source)
        cls = next(
            n for n in module.body
            if isinstance(n, ast.ClassDef) and n.name == "KiteOrderRouter"
        )
        methods = [
            n for n in cls.body
            if isinstance(n, ast.AsyncFunctionDef)
            and n.name in {"execute_pegged_limit_chase", "place_exchange_sl_airbag"}
        ]
        self.assertEqual(2, len(methods))
        scope = ast.Module(
            body=[
                ast.ImportFrom(
                    module="__future__", names=[ast.alias(name="annotations")], level=0
                ),
                *methods,
            ],
            type_ignores=[],
        )
        ns = {}
        exec(compile(ast.fix_missing_locations(scope), "<legacy-router-order-guard>", "exec"),
             ns)

        class MutatedRouter:
            paper_mode = False

        with self.assertRaises(RuntimeError):
            asyncio.run(ns["execute_pegged_limit_chase"](
                MutatedRouter(), "NFO", "TEST", 1, "BUY", 1, 0.2,
            ))
        with self.assertRaises(RuntimeError):
            asyncio.run(ns["place_exchange_sl_airbag"](MutatedRouter(), None))

    def test_root_csp_hashes_static_code_without_inline_script_exceptions(self):
        import base64
        import hashlib
        import re
        from html.parser import HTMLParser

        page = (MODULE_PATH.parent / "syndicate_signal_terminal.html").read_text(
            encoding="utf-8"
        )
        scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", page, re.I | re.S)
        styles = re.findall(r"<style\b[^>]*>(.*?)</style>", page, re.I | re.S)
        self.assertEqual(1, len(scripts))
        self.assertEqual(2, len(styles))
        csp = guard._legacy_root_csp()
        for script_or_style in scripts + styles:
            encoded = base64.b64encode(
                hashlib.sha256(script_or_style.encode("utf-8")).digest()
            ).decode("ascii")
            self.assertIn("'sha256-" + encoded + "'", csp)
        self.assertIn("connect-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertNotIn("unsafe-inline", csp)
        self.assertNotIn("unsafe-eval", csp)

        class InlineEvents(HTMLParser):
            count = 0

            def handle_starttag(self, tag, attrs):
                self.count += sum(
                    name.startswith("on") for name, value in attrs
                )

        parser = InlineEvents()
        parser.feed(page)
        self.assertEqual(0, parser.count)

    def test_public_root_receives_strict_content_security_policy(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": ""}):
            status, messages = request(path="/", method="GET")
        self.assertEqual(200, status)
        headers = dict(messages[0]["headers"])
        csp = headers[b"content-security-policy"].decode("ascii")
        self.assertIn("'sha256-", csp)
        self.assertNotIn("unsafe-inline", csp)
        self.assertIn("default-src 'none'", csp)

    def test_health_does_not_return_broker_identity_or_balances(self):
        source = (MODULE_PATH.parent / "main.py").read_text(encoding="utf-8")
        module = ast.parse(source)
        handler = next(
            n for n in module.body
            if isinstance(n, ast.AsyncFunctionDef) and n.name == "health_check"
        )
        result = next(n for n in ast.walk(handler) if isinstance(n, ast.Return))
        self.assertIsInstance(result.value, ast.Dict)
        keys = {
            key.value for key in result.value.keys
            if isinstance(key, ast.Constant) and isinstance(key.value, str)
        }
        self.assertTrue({"status", "paper_mode"}.issubset(keys))
        self.assertTrue(keys.isdisjoint({
            "user_id", "user_name", "available_margin", "access_token", "auth_mode"
        }))

    def test_headless_broker_password_and_totp_route_is_retired(self):
        source = (MODULE_PATH.parent / "main.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        route = next(
            item for item in tree.body
            if isinstance(item, ast.AsyncFunctionDef)
            and item.name == "generate_token_from_ui"
        )
        self.assertEqual([], route.args.args)
        self.assertNotIn("_headless_kite_token_exchange", source)
        self.assertNotIn("KiteAutoLoginPayload", source)
        self.assertNotIn("totp_secret_or_code", source)
        raises = [item for item in ast.walk(route) if isinstance(item, ast.Raise)]
        self.assertEqual(1, len(raises))
        exception = raises[0].exc
        self.assertIsInstance(exception, ast.Call)
        self.assertIsInstance(exception.func, ast.Name)
        self.assertEqual("HTTPException", exception.func.id)
        kwargs = {kw.arg: kw.value for kw in exception.keywords}
        self.assertIn("status_code", kwargs)
        self.assertIsInstance(kwargs["status_code"], ast.Constant)
        self.assertEqual(410, kwargs["status_code"].value)

    def test_source_does_not_echo_broker_token(self):
        main_source = (MODULE_PATH.parent / "main.py").read_text(encoding="utf-8")
        self.assertNotIn('"access_token": final_token', main_source)

    def test_browser_does_not_persist_sensitive_broker_credentials(self):
        page = (MODULE_PATH.parent / "syndicate_signal_terminal.html").read_text(encoding="utf-8")
        self.assertNotIn("localStorage.setItem('syndicate_access_token'", page)
        self.assertNotIn("localStorage.setItem('syndicate_api_secret'", page)
        self.assertNotIn("data.access_token", page)

    def test_legacy_html_cannot_collect_broker_password_or_totp(self):
        page = (MODULE_PATH.parent / "syndicate_signal_terminal.html").read_text(
            encoding="utf-8"
        )
        for forbidden in (
            "cfgPassword", "cfgTotp", "generateTokenFromUI",
            "/api/kite/auto-token", "totp_secret_or_code",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, page)
        self.assertIn("openKiteBrowserOAuth()", page)
        self.assertIn("encrypted private vault", page)

    def test_private_credential_file_loads_only_broker_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "secrets.env"
            path.write_text(
                "# legacy settings\n"
                "KITE_API_KEY=local-key\n"
                "KITE_ACCESS_TOKEN=local-token\n"
                "PAPER_MODE=false\n"
                "SYNDICATE_OPERATOR_TOKEN=attacker-value\n"
                "STERLING_LIVE_EXECUTION=true\n",
                encoding="utf-8",
            )
            path.chmod(0o600)
            self.assertEqual(
                guard.read_private_broker_env(str(path)),
                {"KITE_API_KEY": "local-key", "KITE_ACCESS_TOKEN": "local-token"},
            )

    def test_private_credential_file_rejects_group_or_world_access(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "secrets.env"
            path.write_text("KITE_API_KEY=local-key\n", encoding="utf-8")
            path.chmod(0o644)
            with self.assertRaises(RuntimeError):
                guard.read_private_broker_env(str(path))

    def test_private_credential_file_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "credentials"
            source.write_text("KITE_API_KEY=local-key\n", encoding="utf-8")
            source.chmod(0o600)
            link = Path(directory) / "shortcut"
            link.symlink_to(source)
            with self.assertRaises(OSError):
                guard.read_private_broker_env(str(link))

    def test_private_credential_file_absent_is_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(
                {},
                guard.read_private_broker_env(str(Path(directory) / "missing.env")),
            )

    def test_operator_header_strict_syntax_and_length(self):
        for secret in ("x" * 31, "x" * 257, "x" * 40 + "\n"):
            with self.subTest(secret_length=len(secret)):
                with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": secret}):
                    self.assertEqual(503, request()[0])

    def test_responses_have_private_cache_and_frame_headers(self):
        with patch.dict(os.environ, {"SYNDICATE_OPERATOR_TOKEN": SECRET}):
            auth = (b"authorization", ("Bearer " + SECRET).encode())
            for path, headers in (("/", []), ("/api/positions", [auth])):
                with self.subTest(path=path):
                    status, messages = request(path=path, method="GET", headers=headers)
                    self.assertEqual(200, status)
                    response_headers = dict(messages[0]["headers"])
                    self.assertEqual(b"no-store", response_headers[b"cache-control"])
                    self.assertEqual(b"DENY", response_headers[b"x-frame-options"])
                    self.assertEqual(b"nosniff", response_headers[b"x-content-type-options"])
                    self.assertEqual(b"no-referrer", response_headers[b"referrer-policy"])

    def test_oauth_redirects_not_logged_with_secret_urls(self):
        main_source = (MODULE_PATH.parent / "main.py").read_text(encoding="utf-8")
        self.assertNotIn("OAuth hop connection warning on {current_url}", main_source)
        self.assertNotIn("last URL: {visited_urls[-1]}", main_source)
        self.assertNotIn("Saved token in {RUNTIME_ENV_PATH} expired or invalid ({e})", main_source)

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
