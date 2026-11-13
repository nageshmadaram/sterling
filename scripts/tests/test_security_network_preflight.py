"""No-network tests for the host read-only security preflight."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1] / "security_network_preflight.py"
SPEC = importlib.util.spec_from_file_location("security_network_preflight", MODULE)
pre = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pre)

GOOD = """LISTEN 0 128 127.0.0.1:8000 0.0.0.0:*
LISTEN 0 128 127.0.0.1:5180 0.0.0.0:*
"""
EXPOSED = """LISTEN 0 128 0.0.0.0:8000 0.0.0.0:*
LISTEN 0 128 [::]:5180 [::]:*
"""


class HostPreflightTests(unittest.TestCase):
    def test_loopback_bindings_pass(self):
        result = pre.classify_listeners(pre.parse_listener_bindings(GOOD))
        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["exposed_ports"])

    def test_wildcard_ipv4_and_ipv6_refused(self):
        result = pre.classify_listeners(pre.parse_listener_bindings(EXPOSED))
        self.assertEqual("FAIL", result["status"])
        self.assertEqual([5180, 8000], result["exposed_ports"])

    def test_missing_frontend_is_unknown_not_silent_success(self):
        result = pre.classify_listeners(pre.parse_listener_bindings(
            "LISTEN 0 128 127.0.0.1:8000 0.0.0.0:*"
        ))
        self.assertEqual("UNKNOWN", result["status"])
        self.assertIn(5180, result["missing_required_ports"])

    def test_legacy_not_listening_is_pass(self):
        result = pre.classify_listeners(pre.parse_listener_bindings(GOOD))
        self.assertFalse(result["legacy_listener_present"])

    def test_legacy_external_listener_is_blocking(self):
        result = pre.classify_listeners(pre.parse_listener_bindings(
            GOOD + "LISTEN 0 128 192.168.1.12:9000 0.0.0.0:*\n"
        ))
        self.assertEqual("FAIL", result["status"])
        self.assertEqual([9000], result["exposed_ports"])

    def test_extra_non_sensitive_port_is_not_reported(self):
        data = pre.parse_listener_bindings(GOOD + "LISTEN 0 128 0.0.0.0:22 0.0.0.0:*\n")
        self.assertNotIn(22, data)

    def test_ipv4_mapped_loopback(self):
        self.assertTrue(pre.is_loopback("::ffff:127.0.0.1"))
        self.assertFalse(pre.is_loopback("::"))
        self.assertFalse(pre.is_loopback("0.0.0.0"))

    def test_explicit_gateway_ingress_passes(self):
        result = pre.classify_ingress_services([
            "http://127.0.0.1:5180", "http_status:404"
        ])
        self.assertEqual("PASS", result["status"])

    def test_backend_and_legacy_ingress_refused(self):
        for service in ("http://localhost:8000", "http://127.0.0.1:9000",
                        "https://evil.example", "http://0.0.0.0:5180",
                        "http://user:pw@localhost:5180"):
            with self.subTest(service=service):
                self.assertEqual("FAIL", pre.classify_ingress_services([service])["status"])

    def test_invalid_ingress_port_is_fail_closed(self):
        self.assertEqual(
            "FAIL", pre.classify_ingress_services(["http://localhost:bad"])["status"]
        )

    def test_missing_tunnel_config_is_unknown(self):
        result = pre.preflight(GOOD)
        self.assertEqual("UNKNOWN", result["overall"])
        self.assertEqual("PASS", result["listeners"]["status"])
        self.assertEqual("UNKNOWN", result["tunnel_ingress"]["status"])

    def test_local_tunnel_config_inspection_never_prints_tokens(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML optional")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tunnel.yaml"
            path.write_text(
                "tunnel: test\ncredentials-file: /secret/path/never-print.json\n"
                "ingress:\n  - hostname: www.example.org\n"
                "    service: http://localhost:5180\n"
                "  - service: http_status:404\n",
                encoding="utf-8",
            )
            result = pre.preflight(GOOD, str(path))
            self.assertEqual("PASS", result["listeners"]["status"])
            self.assertEqual("PASS", result["tunnel_ingress"]["status"])
            self.assertEqual("PASS", result["overall"])
            rendered = json.dumps(result)
            self.assertNotIn("never-print.json", rendered)
            self.assertNotIn("www.example.org", rendered)

    def test_invalid_yaml_tunnel_fails_to_certify(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML optional")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tunnel.yaml"
            path.write_text("ingress: nope\n", encoding="utf-8")
            self.assertEqual("UNKNOWN", pre.read_local_ingress(str(path))["status"])


if __name__ == "__main__":
    unittest.main()
