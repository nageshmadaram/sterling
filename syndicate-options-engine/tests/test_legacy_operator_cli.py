"""Local paper-only recovery client tests. No network or broker calls."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace

FILE = Path(__file__).resolve().parents[1] / "legacy_operator_cli.py"
SPEC = importlib.util.spec_from_file_location("legacy_operator_cli", FILE)
cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)

TOKEN = "synthetic-only-test-operator-token-32-characters-long"
ROWS = [
    {"trade_id": "SYN-ONE", "state": "ACTIVE"},
    {"trade_id": "SYN-TWO", "state": "CLOSED"},
]
STATUS = {"paper_mode": True, "kite_authenticated": False, "websocket_connected": False}
POSITION_BODY = {"paper_mode": True, "positions": ROWS}


class TestLegacyOperatorRecovery(unittest.TestCase):
    def test_status_reads_only_health(self):
        calls = []
        def request(method, path, token):
            calls.append((method, path, token))
            return STATUS.copy()
        with patch.object(cli, "_request", side_effect=request):
            obj = cli.execute(SimpleNamespace(action="status"), token=TOKEN)
        self.assertEqual("status", obj["operation"])
        self.assertEqual([("GET", "/health", TOKEN)], calls)

    def test_positions_filters_closed_ids_and_does_not_make_orders(self):
        calls = []
        def request(method, path, token):
            calls.append((method, path))
            return STATUS if path == "/health" else POSITION_BODY
        with patch.object(cli, "_request", side_effect=request):
            result = cli.execute(SimpleNamespace(action="positions"), token=TOKEN)
        self.assertEqual(["SYN-ONE"], result["trade_ids"])
        self.assertEqual([("GET", "/health"), ("GET", "/api/positions")], calls)

    def test_no_execution_if_snapshot_reports_live_mode(self):
        calls = []
        def request(method, path, token):
            calls.append((method, path))
            return {**STATUS, "paper_mode": False}
        with patch.object(cli, "_request", side_effect=request):
            with self.assertRaises(cli.OperatorFailure):
                cli.execute(SimpleNamespace(action="exit", trade_id="SYN-ONE"), token=TOKEN)
        self.assertEqual([("GET", "/health")], calls)

    def test_no_execution_if_positions_mode_not_paper(self):
        calls = []
        def request(method, path, token):
            calls.append((method, path))
            return STATUS if path == "/health" else {**POSITION_BODY, "paper_mode": False}
        with patch.object(cli, "_request", side_effect=request):
            with self.assertRaises(cli.OperatorFailure):
                cli.execute(SimpleNamespace(action="exit-all"), token=TOKEN)
        self.assertEqual([("GET", "/health"), ("GET", "/api/positions")], calls)

    def test_wrong_confirmation_never_submits_order(self):
        calls = []
        def request(method, path, token):
            calls.append((method, path))
            return STATUS if path == "/health" else POSITION_BODY
        with patch.object(cli.sys.stdin, "isatty", return_value=True):
            with patch.object(cli, "_request", side_effect=request):
                with self.assertRaises(cli.OperatorFailure):
                    cli.execute(
                        SimpleNamespace(action="exit", trade_id="SYN-ONE"),
                        token=TOKEN, confirm=lambda prompt: "no",
                    )
        self.assertEqual([("GET", "/health"), ("GET", "/api/positions")], calls)

    def test_single_exit_requires_exact_trade_id_and_confirmation(self):
        calls = []
        def request(method, path, token):
            calls.append((method, path))
            if path == "/health": return STATUS
            if path == "/api/positions": return POSITION_BODY
            return {"status": "CLOSED", "trade_id": "SYN-ONE"}
        with patch.object(cli.sys.stdin, "isatty", return_value=True):
            with patch.object(cli, "_request", side_effect=request):
                result = cli.execute(
                    SimpleNamespace(action="exit", trade_id="SYN-ONE"),
                    token=TOKEN, confirm=lambda prompt: "EXIT LEGACY PAPER SYN-ONE",
                )
        self.assertEqual("exit", result["operation"])
        self.assertEqual(("POST", "/api/positions/SYN-ONE/exit"), calls[-1])

    def test_exit_all_requires_exact_confirmation(self):
        calls = []
        def request(method, path, token):
            calls.append((method, path))
            if path == "/health": return STATUS
            if path == "/api/positions": return POSITION_BODY
            return {"status": "KILL_SWITCH_EXECUTED", "closed_trades": ["SYN-ONE"]}
        with patch.object(cli.sys.stdin, "isatty", return_value=True):
            with patch.object(cli, "_request", side_effect=request):
                result = cli.execute(
                    SimpleNamespace(action="exit-all"),
                    token=TOKEN, confirm=lambda prompt: "EXIT ALL LEGACY PAPER POSITIONS",
                )
        self.assertEqual("exit-all", result["operation"])
        self.assertEqual(("POST", "/kill-switch"), calls[-1])

    def test_unrecognized_trade_cannot_exit(self):
        calls = []
        def request(method, path, token):
            calls.append((method, path))
            return STATUS if path == "/health" else POSITION_BODY
        with patch.object(cli.sys.stdin, "isatty", return_value=True):
            with patch.object(cli, "_request", side_effect=request):
                with self.assertRaises(cli.OperatorFailure):
                    cli.execute(
                        SimpleNamespace(action="exit", trade_id="SYN-UNKNOWN"),
                        token=TOKEN, confirm=lambda p: "EXIT LEGACY PAPER SYN-UNKNOWN",
                    )
        self.assertTrue(all(method == "GET" for method, _ in calls))

    def test_noninteractive_exit_refused(self):
        calls = []
        def request(method, path, token):
            calls.append((method, path))
            return STATUS if path == "/health" else POSITION_BODY
        with patch.object(cli.sys.stdin, "isatty", return_value=False):
            with patch.object(cli, "_request", side_effect=request):
                with self.assertRaises(cli.OperatorFailure):
                    cli.execute(
                        SimpleNamespace(action="exit-all"), token=TOKEN,
                        confirm=lambda p: "EXIT ALL LEGACY PAPER POSITIONS",
                    )
        self.assertTrue(all(method == "GET" for method, _ in calls))

    def test_request_connects_only_to_fixed_loopback_endpoint(self):
        calls = []
        class FakeHTTP:
            def __init__(self, host, port, timeout):
                calls.append(("connection", host, port, timeout))
            def request(self, method, path, headers):
                calls.append(("request", method, path))
                self.auth = headers["Authorization"]
            def getresponse(self):
                return SimpleNamespace(status=200, read=lambda max_size: b'{"status":"ONLINE"}')
            def close(self):
                pass
        with patch.object(cli.http.client, "HTTPConnection", FakeHTTP):
            self.assertEqual(
                {"status": "ONLINE"}, cli._request("GET", "/health", TOKEN)
            )
        self.assertEqual(("connection", "127.0.0.1", 9000, 5), calls[0])
        self.assertEqual(("request", "GET", "/health"), calls[1])

    def test_invalid_operator_token_refused_before_network(self):
        with patch.object(cli.http.client, "HTTPConnection") as connection:
            with self.assertRaises(cli.OperatorFailure):
                cli._request("GET", "/health", "bad")
            connection.assert_not_called()


if __name__ == "__main__":
    unittest.main()
