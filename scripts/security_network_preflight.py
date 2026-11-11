#!/usr/bin/env python3
"""Read-only listener and local Cloudflare-ingress safety preflight.

Run on the actual Sterling Ubuntu host. A remote/cloud test box CANNOT prove
the host's local listener bindings. Never print tokens, URLs, PIDs, process
arguments, or credentials. Cloudflare dashboard-managed routes remain UNKNOWN.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

# Canonical backend and gateway must not expose origin ports directly.
_REQUIRED_LOCAL = frozenset({8000, 5180})
# The legacy Syndicate engine has no approved public execution surface.
_LEGACY_PORT = 9000


def parse_listener_bindings(text: str) -> dict[int, set[str]]:
    results: dict[int, set[str]] = {}
    for line in text.splitlines():
        columns = line.split()
        if len(columns) < 4:
            continue
        # ss -H -ltn: STATE RECV-Q SEND-Q LOCAL-ADDRESS:PORT PEER-ADDRESS:PORT
        addr = columns[3]
        if ":" not in addr:
            continue
        host, _, raw_port = addr.rpartition(":")
        if not raw_port.isdecimal():
            continue
        port = int(raw_port)
        if port not in _REQUIRED_LOCAL | {_LEGACY_PORT}:
            continue
        results.setdefault(port, set()).add(host.strip("[]"))
    return results


def is_loopback(address: str) -> bool:
    if address.lower() == "localhost":
        return True
    try:
        parsed = ipaddress.ip_address(address.split("%", 1)[0])
        if getattr(parsed, "ipv4_mapped", None) is not None:
            parsed = parsed.ipv4_mapped
        return parsed.is_loopback
    except ValueError:
        return False


def classify_listeners(bindings: dict[int, set[str]]) -> dict[str, object]:
    exposed = sorted(
        port for port, addresses in bindings.items()
        if any(not is_loopback(addr) for addr in addresses)
    )
    missing = sorted(_REQUIRED_LOCAL - bindings.keys())
    if exposed:
        status = "FAIL"
        finding = "At least one sensitive port binds beyond loopback"
    elif missing:
        status = "UNKNOWN"
        finding = "Required frontend/backend listener absent from this snapshot"
    else:
        status = "PASS"
        finding = "Recognized sensitive ports bind to loopback only"
    return {
        "status": status,
        "finding": finding,
        "ports_checked": [8000, 5180, 9000],
        "exposed_ports": exposed,
        "missing_required_ports": missing,
        "legacy_listener_present": _LEGACY_PORT in bindings,
    }


def classify_ingress_services(services: list[str]) -> dict[str, object]:
    """Only a local YAML config can be examined; dashboard rules aren't known."""
    if not services:
        return {"status": "UNKNOWN", "finding": "No local tunnel ingress rules available"}
    for service in services:
        if service in {"http_status:404", "http_status:403"}:
            continue
        try:
            parsed = urlsplit(service)
            host = parsed.hostname or ""
            port = parsed.port
        except ValueError:
            return {
                "status": "FAIL",
                "finding": "Tunnel ingress has a malformed service target",
            }
        if (
            parsed.scheme not in {"http", "https"}
            or not is_loopback(host)
            or port != 5180
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            return {
                "status": "FAIL",
                "finding": "Tunnel ingress includes an unapproved service target",
            }
    return {
        "status": "PASS",
        "finding": "Local tunnel ingress routes only to the loopback web gateway",
    }


def read_local_ingress(config: str | None) -> dict[str, object]:
    if not config:
        return {"status": "UNKNOWN", "finding": "Local tunnel config not supplied; dashboard routing unverified"}
    path = Path(config)
    if not path.is_file():
        return {"status": "UNKNOWN", "finding": "Local tunnel config unavailable"}
    try:
        import yaml
        obj = yaml.safe_load(path.read_text(encoding="utf-8"))
        entries = obj.get("ingress") if isinstance(obj, dict) else None
        if not isinstance(entries, list):
            return {"status": "UNKNOWN", "finding": "No parseable local tunnel ingress list"}
        values: list[str] = []
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("service"), str):
                return {"status": "FAIL", "finding": "Invalid local tunnel ingress entry"}
            values.append(entry["service"])
        return classify_ingress_services(values)
    except Exception:
        return {"status": "UNKNOWN", "finding": "Local tunnel ingress could not be inspected"}


def preflight(ss_output: str, tunnel_config: str | None = None) -> dict[str, object]:
    listeners = classify_listeners(parse_listener_bindings(ss_output))
    tunnel = read_local_ingress(tunnel_config)
    outcomes = {listeners["status"], tunnel["status"]}
    overall = "FAIL" if "FAIL" in outcomes else ("UNKNOWN" if "UNKNOWN" in outcomes else "PASS")
    return {
        "overall": overall,
        "listeners": listeners,
        "tunnel_ingress": tunnel,
        "cloudflare_dashboard_managed_rules": "UNKNOWN",
        "notes": (
            "Evidence is host-local, read-only and credential-free. "
            "Firewall, Cloudflare dashboard routes, authenticated client behavior, "
            "live brokerage positions, and remote reachability require independent checks."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ss-file", help="Optional isolated listener fixture; omit on production host")
    parser.add_argument("--tunnel-config", help="Optional local named-tunnel YAML path; no secrets are printed")
    args = parser.parse_args()
    if args.ss_file:
        ss_output = Path(args.ss_file).read_text(encoding="utf-8")
    else:
        try:
            result = subprocess.run(
                ["ss", "-H", "-ltn"], capture_output=True, text=True,
                timeout=8, check=True,
            )
            ss_output = result.stdout
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            print(json.dumps({"overall": "UNKNOWN", "reason": "Cannot inspect local listeners"}))
            return 2
    outcome = preflight(ss_output, args.tunnel_config)
    print(json.dumps(outcome, indent=2, sort_keys=True))
    return {"PASS": 0, "FAIL": 1, "UNKNOWN": 2}[outcome["overall"]]


if __name__ == "__main__":
    raise SystemExit(main())
