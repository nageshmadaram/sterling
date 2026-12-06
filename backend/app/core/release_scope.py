"""Production release strategy scope.

This is the canonical allowlist for NEW exposure in the production build.
It is deliberately separate from the lane/evidence registry: the latter still
models the Snapback/SuperTrend research lanes, while Gamma-Unwind is deferred
and can be restored for observation and virtual research only. Legacy strategies remain readable and may manage existing
risk. Archive opt-in does not restore live origination permission.
"""
from __future__ import annotations

from typing import Final

RELEASE_ORIGINATORS: Final[dict[str, str]] = {
    "sterling-kite": "SuperTrend",
    "snapback": "Snapback",
    "price_rules": "Price Rules",
}


def normalize_strategy_id(strategy_id: str) -> str:
    return str(strategy_id or "").strip().lower()


def may_originate(strategy_id: str, uid: str = "") -> bool:
    strategy = normalize_strategy_id(strategy_id)
    # Archived Gamma can resume virtual research only; archive restoration
    # is not live-entry authorization. Existing exposure is managed separately.
    if strategy == "gamma_move":
        from app.services.simulation.identity import is_sim_uid
        from app.services.archived_strategies import enabled
        return is_sim_uid(uid) and enabled(uid, strategy)
    # Archived EMA Trend may originate only after owner opt-in, and only
    # for virtual tenants. Existing exposure management is independent.
    if strategy == "ema_trend":
        from app.services.simulation.identity import is_sim_uid
        from app.services.archived_strategies import enabled
        return is_sim_uid(uid) and enabled(uid, strategy)
    if strategy == "apex":
        # APEX is opt-in per owner; the canonical release/economic and risk
        # authority remains independently mandatory for each actual order.
        from app.services.apex_dispatch_policy import permitted_owner
        return permitted_owner(uid)
    if strategy in RELEASE_ORIGINATORS:
        return True
    # Navigator remains advisory: it has no standalone owned execution lifecycle.
    if uid and strategy in {"adaptive_edge", "intraday", "opening_volume_leaders"}:
        from app.services.simulation.identity import is_sim_uid
        if not is_sim_uid(uid):
            return False
        from app.services.archived_strategies import enabled
        return enabled(uid, strategy)
    return False


def release_originator_ids() -> tuple[str, ...]:
    return tuple(sorted(RELEASE_ORIGINATORS))


__all__ = [
    "RELEASE_ORIGINATORS",
    "may_originate",
    "normalize_strategy_id",
    "release_originator_ids",
]
