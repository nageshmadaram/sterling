"""Shared pure settings decoder for the worker and operator provisioning."""
from decimal import Decimal

from .entry import parse_rules
from .adaptive_trail import parse_trail
from .regime import parse_regime
from .risk import Risk
from .runtime import Settings


def settings_and_risk(cfg, session_date):
    """Pure configuration preflight; no broker, journal or capture effects."""
    s = dict(cfg["settings"])
    s["session_date"] = session_date
    try:
        s["rules"] = parse_rules(s["rules"])
        for key in ("max_friction", "trail_distance", "adverse_points", "round_trip_cost_inr"):
            s[key] = Decimal(str(s[key]))
        if not s["max_friction"].is_finite() or s["max_friction"] < 0:
            raise ValueError("invalid scanner friction limit")
        s["volatility_trail"] = parse_trail(s.get("volatility_trail"))
        s["regime"] = parse_regime(s.get("regime"))
        if type(cfg.get("max_positions", 1)) is not int or cfg.get("max_positions", 1) != 1:
            raise ValueError("Apex paper worker supports one position until multi-position parity is verified")
        risk = Risk(Decimal(str(cfg["capital_inr"])), Decimal(str(cfg["daily_loss_limit_inr"])), cfg["max_trades"])
        return Settings(**s), risk
    except ArithmeticError as exc:
        raise ValueError("invalid Apex numerical configuration") from exc

