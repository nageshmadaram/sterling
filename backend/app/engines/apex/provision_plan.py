"""Prepare operator-reviewed Apex environment bindings; never install or start."""
import argparse
import json
import re
from pathlib import Path
from datetime import date
from zoneinfo import ZoneInfo
from datetime import datetime

from .provisioning import audit, read_declaration


def prepare(config, journal, validation=None, *, new_journal=False):
    """Return only the canonical environment fragment after local preflight.

    Existing files are never edited. A new journal is not created here. The
    operator must separately install these bindings and authorize maintenance.
    """
    paths = {"CONFIG": config, "DB": journal}
    if validation is not None:
        paths["VALIDATION"] = validation
    env = {}
    for suffix, raw in paths.items():
        p = Path(raw).expanduser()
        if not p.is_absolute() or not re.fullmatch(r"/[A-Za-z0-9_./ -]+", str(p)):
            raise ValueError("Use absolute paths without shell or environment metacharacters")
        env["STERLING_APEX_" + suffix] = str(p)
    states = audit(env)
    if states["config"] != "PRESENT":
        raise ValueError("Configuration: " + states["config"])
    if states["db"] not in ({"PRESENT", "NOT_CREATED"} if new_journal else {"PRESENT"}):
        raise ValueError("Journal: " + states["db"] + "; recover the existing journal or explicitly approve a new path")
    if validation is not None and states["validation"] != "PRESENT":
        raise ValueError("Validation: " + states["validation"])
    cfg = read_declaration(env["STERLING_APEX_CONFIG"])
    for key in ("owner", "account", "research_experiment_id"):
        if not isinstance(cfg.get(key), str) or not cfg[key].strip():
            raise ValueError("Missing declared " + key)
    # Shared pure settings parser; imports no broker, worker or application.
    from .configuration import settings_and_risk
    discovery = cfg.get("discovery", {})
    if not isinstance(discovery, dict):
        raise ValueError("Invalid discovery declaration")
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    day = today if discovery.get("source") == "kite" else date.fromisoformat(cfg["settings"]["session_date"])
    settings_and_risk(cfg, day)
    if validation is not None:
        declaration = read_declaration(env["STERLING_APEX_VALIDATION"])
        if (declaration.get("owner"), declaration.get("account")) != (cfg["owner"], cfg["account"]):
            raise ValueError("Research declaration belongs to a different scope")
    return env, states


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--db", required=True)
    parser.add_argument("--validation")
    parser.add_argument("--new-journal", action="store_true", help="Explicitly permit a previously unused journal path; does not create it")
    args = parser.parse_args(argv)
    try:
        env, states = prepare(args.config, args.db, args.validation, new_journal=args.new_journal)
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
        # Do not print raw exception values, config contents or identifiers.
        print("BLOCKED: declaration, risk settings, or journal path failed preflight")
        return 2
    print("# Prepared Apex environment fragment; not installed or activated")
    print("# Readiness: " + json.dumps(states, sort_keys=True))
    for key, value in env.items():
        print(f'{key}="{value}"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
