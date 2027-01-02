"""Read-only Nifty 50 Options Regime Strategy engine."""
from app.engines.nifty_regime.baseline import (
    BASELINE_DATE,
    BASELINE_INPUTS,
    BUDGET_2026_IV_CRUSH,
    EXPOST_VRP_2026,
    NIFTY_LOT_SIZE,
    SMILE_2026_12_30,
    TERM_STRUCTURE_2026_12_30,
    MarketInputs,
    build_baseline_chain,
    get_baseline_snapshot,
)
from app.engines.nifty_regime.engine import (
    SIGNAL_SCHEMA,
    STRATEGY_ID,
    build_sterling_signal,
    classify_regime,
    resolve_inputs,
)
from app.engines.nifty_regime.field_guide import (
    CONCEPT_FIELD_GUIDE,
    FIELD_GUIDE_CATEGORIES,
    get_field_guide,
)
from app.engines.nifty_regime.playbooks import (
    PLAYBOOK_IDS,
    build_playbook,
    evaluate_all_playbooks,
)
from app.engines.nifty_regime.pricing import (
    OptionLegSpec,
    black76_snapshot,
    daily_gamma_scalp_breakeven,
    expected_move,
    multi_leg_analytics,
    put_call_parity_check,
)
from app.engines.nifty_regime.signals_feed import (
    build_pdf_baseline_watch_signals,
    build_signals_feed,
    evaluate_overnight_carry_exception,
    expand_carry_forward_signals,
    scan_archive_sessions,
)
from app.engines.nifty_regime.universal_scanner import (
    INDEX_SPECS,
    PRIORITY_FNO_STOCKS,
    build_universe_from_master,
    ensure_background_scan,
    pick_nearest_option_row,
    scan_spot_bars_for_setups,
)

__all__ = [
    "BASELINE_DATE",
    "BASELINE_INPUTS",
    "BUDGET_2026_IV_CRUSH",
    "CONCEPT_FIELD_GUIDE",
    "EXPOST_VRP_2026",
    "FIELD_GUIDE_CATEGORIES",
    "INDEX_SPECS",
    "MarketInputs",
    "NIFTY_LOT_SIZE",
    "OptionLegSpec",
    "PLAYBOOK_IDS",
    "PRIORITY_FNO_STOCKS",
    "SIGNAL_SCHEMA",
    "SMILE_2026_12_30",
    "STRATEGY_ID",
    "TERM_STRUCTURE_2026_12_30",
    "black76_snapshot",
    "build_baseline_chain",
    "build_pdf_baseline_watch_signals",
    "build_playbook",
    "build_signals_feed",
    "build_sterling_signal",
    "build_universe_from_master",
    "classify_regime",
    "daily_gamma_scalp_breakeven",
    "ensure_background_scan",
    "evaluate_all_playbooks",
    "evaluate_overnight_carry_exception",
    "expand_carry_forward_signals",
    "expected_move",
    "get_baseline_snapshot",
    "get_field_guide",
    "multi_leg_analytics",
    "pick_nearest_option_row",
    "put_call_parity_check",
    "resolve_inputs",
    "scan_archive_sessions",
    "scan_spot_bars_for_setups",
]
