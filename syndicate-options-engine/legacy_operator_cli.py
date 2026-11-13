#!/usr/bin/env python3
"""Local, explicit operator recovery CLI for the retired PAPER-ONLY Syndicate server.

Never routes through Cloudflare or a browser, never stores the operator token,
and never attempts to enter trades. This is NOT Sterling's canonical broker
exit facility; real brokerage exposure must be reconciled separately.
"""
from __future__ import annotations

import argparse
import getpass
import http.client
import json
import sys
from urllib.parse import quote

_HOST = "127.0.0.1"
_PORT = 9000
_MAX_RESPONSE = 512 * 1024


class OperatorFailure(RuntimeError):
    pass


def _request(method: str, path: str, bearer: str) -> dict:
    if method not in {"GET", "POST"} or not path.startswith("/") or "//" in path:
        raise OperatorFailure("Unrecognized legacy operation")
    if not (32 <= len(bearer) <= 256) or not bearer.isascii() or not bearer.isprintable():
        raise OperatorFailure("Operator credential unavailable or invalid")
    conn = http.client.HTTPConnection(_HOST, _PORT, timeout=5)
    try:
        conn.request(
            method, path,
            headers={
                "Authorization": "Bearer " + bearer,
                "Accept": "application/json",
                "Cache-Control": "no-store",
            },
        )
        response = conn.getresponse()
        data = response.read(_MAX_RESPONSE + 1)
        if len(data) > _MAX_RESPONSE:
            raise OperatorFailure("Legacy response too large")
        if response.status != 200:
            raise OperatorFailure("Legacy operation refused (HTTP %d)" % response.status)
        try:
            obj = json.loads(data)
        except (ValueError, UnicodeError):
            raise OperatorFailure("Invalid legacy API response") from None
        if not isinstance(obj, dict):
            raise OperatorFailure("Unexpected legacy API response")
        return obj
    except (OSError, http.client.HTTPException):
        raise OperatorFailure("Local legacy API unavailable") from None
    finally:
        conn.close()


def _paper_snapshot(token: str) -> tuple[dict, list[dict]]:
    status = _request("GET", "/health", token)
    if status.get("paper_mode") is not True:
        raise OperatorFailure("Refusing exit: legacy paper-only state not verified")
    positions = _request("GET", "/api/positions", token)
    if positions.get("paper_mode") is not True:
        raise OperatorFailure("Refusing exit: positions are not certified paper-only")
    rows = positions.get("positions")
    if not isinstance(rows, list) or not all(isinstance(x, dict) for x in rows):
        raise OperatorFailure("Invalid legacy position snapshot")
    return status, rows


def _read_operator_token() -> str:
    try:
        return getpass.getpass("Local legacy operator token (not echoed): ")
    except (KeyboardInterrupt, EOFError):
        raise OperatorFailure("Credential entry cancelled") from None


def execute(args: argparse.Namespace, *, token: str, confirm=input) -> dict:
    if args.action == "status":
        status = _request("GET", "/health", token)
        return {
            "operation": "status",
            "paper_mode": status.get("paper_mode"),
            "kite_authenticated": status.get("kite_authenticated"),
            "websocket_connected": status.get("websocket_connected"),
        }

    status, positions = _paper_snapshot(token)
    active = [
        row for row in positions
        if row.get("state") not in {"CLOSED", "EXITING"}
    ]
    if args.action == "positions":
        # No account identifiers, API keys or access tokens are ever printed.
        return {
            "operation": "positions",
            "paper_mode": status["paper_mode"],
            "open_count": len(active),
            "trade_ids": [str(x.get("trade_id", "")) for x in active],
        }

    if not sys.stdin.isatty():
        raise OperatorFailure("Exits require an interactive terminal")
    if not active:
        raise OperatorFailure("No tracked open legacy paper positions; no action submitted")
    if args.action == "exit":
        trade_id = args.trade_id
        if not trade_id or len(trade_id) > 256:
            raise OperatorFailure("Valid trade ID required")
        match = [x for x in active if x.get("trade_id") == trade_id]
        if len(match) != 1:
            raise OperatorFailure("Selected trade not uniquely present in open snapshot")
        phrase = "EXIT LEGACY PAPER " + trade_id
        if confirm("Type '" + phrase + "' to square off this tracked paper position: ") != phrase:
            raise OperatorFailure("Human confirmation mismatch; no action submitted")
        result = _request("POST", "/api/positions/" + quote(trade_id, safe="") + "/exit", token)
        return {"operation": "exit", "status": result.get("status"), "trade_id": trade_id}

    if args.action == "exit-all":
        phrase = "EXIT ALL LEGACY PAPER POSITIONS"
        if confirm("Type '" + phrase + "' to square off ALL tracked paper positions: ") != phrase:
            raise OperatorFailure("Human confirmation mismatch; no action submitted")
        result = _request("POST", "/kill-switch", token)
        return {"operation": "exit-all", "status": result.get("status"), "closed_count": len(result.get("closed_trades", []))}

    raise OperatorFailure("Unsupported legacy action")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("status", help="Read legacy paper engine readiness only")
    sub.add_parser("positions", help="Summarize tracked legacy paper positions")
    single = sub.add_parser("exit", help="Explicitly exit ONE tracked legacy paper position")
    single.add_argument("--trade-id", required=True)
    sub.add_parser("exit-all", help="Explicitly exit ALL tracked legacy paper positions")
    args = parser.parse_args(argv)

    try:
        token = _read_operator_token()
        result = execute(args, token=token)
        print(json.dumps(result, sort_keys=True))
        return 0
    except OperatorFailure as exc:
        # Exception strings are under our control; never echo credential/API response.
        print("REFUSED: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
