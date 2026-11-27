"""Versioned configuration identity for Apex research, not code attestation.

Only session date and date-effective discovery outputs vary within a dynamic
universe experiment. Manual universes must remain identical. JSON representation
is deliberately strict: even equivalent values with different encodings may
require a new experiment. No market results or account secrets are returned.
"""
from hashlib import sha256
import json

SCHEMA = "apex-experiment-v1"


def fingerprint(config):
    if not isinstance(config, dict) or not isinstance(config.get("settings"), dict):
        raise ValueError("invalid experiment configuration")
    payload = {k:v for k,v in config.items() if k not in {
        "owner", "account", "research_experiment_id", "research_fingerprint",
        "discovery_evidence", "session_capital_evidence",
    }}
    payload["settings"] = {k:v for k,v in config["settings"].items() if k != "session_date"}
    if "discovery" in payload:
        if not isinstance(payload["discovery"], dict):
            raise ValueError("invalid discovery configuration")
        # Keep the selection recipe, not the resulting daily instrument master.
        payload.pop("contracts", None)
        payload.pop("stock_tokens", None)
    encoded = json.dumps({"schema": SCHEMA, "configuration": payload},
                         sort_keys=True, separators=(",", ":"), allow_nan=False)
    return SCHEMA + ":" + sha256(encoded.encode("utf-8")).hexdigest()


def experiment_key(config):
    key = config.get("research_experiment_id")
    if not isinstance(key, str) or not key.strip():
        raise ValueError("one predeclared experiment required")
    digest = fingerprint(config)
    if "research_fingerprint" in config and config["research_fingerprint"] != digest:
        raise ValueError("experiment fingerprint mismatch")
    return key, digest


def require_same(previous, config):
    current = experiment_key(config)
    if previous is not None and previous != current:
        raise ValueError("incompatible experiment configurations")
    return current
