"""Indian-market unified backtest schemas."""

from typing import Any, Dict, List, Optional, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AdaptiveEdgeV2ReplayParameters(BaseModel):
    """Parameters consumed by the V2 unified research replay."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, frozen=True)

    vol_surge_mult: float = Field(default=1.8, gt=0)
    atr_mult: float = Field(default=1.35, gt=0)
    min_body_ratio: float = Field(default=0.70, ge=0, le=1)
    tranche_a_r: float = Field(default=1.0, gt=0)
    stagnation_bars: int = Field(default=6, gt=0)


UNIFIED_REPLAY_CONTRACTS = frozenset({
    "futures", "spot", "options_atm", "options_itm", "options_otm",
    "options_itm_1", "options_itm_2", "options_otm_1", "options_otm_2",
    "options_deep_itm", "options_deep_otm",
})
EMA_REPLAY_CONTRACTS = frozenset({"spot", "future", "futures", "option", "options", "auto"})
REPLAY_EXPIRIES = frozenset({"weekly", "next_week", "monthly"})


class UnifiedBacktestRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, revalidate_instances="always")

    strategy: str = Field(
        default="adaptive_edge",
        description="Strategy to backtest: adaptive_edge, supertrend, navigator, directional, mean_reversion",
    )
    symbol: str = Field(default="NIFTY 50", description="Primary tradingsymbol or universe label")
    instrument_scope: str = Field(
        default="single",
        description="Scope of instruments: 'single', 'indices', 'fno_all', 'fno_selected'",
    )
    scan_indices: List[str] = Field(
        default_factory=lambda: ["NIFTY 50", "NIFTY BANK"],
        description="List of index symbols when scanning indices",
    )
    scan_stocks: List[str] = Field(
        default_factory=lambda: ["RELIANCE", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "TCS"],
        description="List of selected F&O stock symbols",
    )
    scan_all_stocks: bool = Field(default=False, strict=True, description="Legacy universe flag; multi-instrument replay is unsupported")
    contract_type: str = Field(
        default="futures",
        description="Contract type to simulate: 'futures', 'options_atm', 'options_itm', 'options_otm', 'spot'; EMA exact instruments also accept 'auto', 'future', 'option'",
    )
    expiry_cycle: str = Field(
        default="weekly",
        description="Expiry cycle to trade: 'weekly' or 'monthly'",
    )
    strike_moneyness: List[str] = Field(
        default_factory=lambda: ["ATM"],
        description="Strike moneyness resolved: ['ATM'], ['ITM', 'ATM'], etc.",
    )
    data_source: str = Field(
        default="kite",
        description="Historical data source provider: 'kite' (Zerodha Kite) or 'truedata' (TrueData V2.6)",
    )
    dynamic_mode: bool = Field(
        default=True, strict=True,
        description="Dynamic Autonomous Mode: calculates dynamic ATR Stop Loss, Volatility TP, and Break-Even/TSL upgrades automatically per trade",
    )
    timeframe: str = Field(default="5m", description="Candle timeframe: 1m, 3m, 5m, 15m, 30m, 1h, mtf_confluence")
    lookback_days: int = Field(default=30, ge=3, le=365, strict=True, description="Lookback window in calendar days")
    starting_capital: float = Field(default=100000.0, ge=1000.0, strict=True, description="Starting capital in INR")
    lot_size: Optional[int] = Field(default=None, gt=0, strict=True, description="Explicit research lot-size assumption. Default: indicative dated index bands; no current-master historical fallback")
    num_lots: int = Field(default=1, ge=1, le=100, strict=True, description="Number of lots traded per setup")
    slippage_points: float = Field(default=0.5, ge=0.0, le=20.0, strict=True, description="Slippage buffer in points per fill")
    brokerage_per_order: float = Field(default=20.0, ge=0.0, strict=True, description="Flat brokerage in INR per order")
    stt_pct: Optional[float] = Field(default=None, ge=0.0, strict=True, description="Futures STT override on sell turnover. Default None = shared dated statutory schedule (0.05% from 2026-04-01)")
    stop_points: Optional[float] = Field(default=None, gt=0, strict=True, description="Manual hard stop override in points (if dynamic_mode is disabled)")
    target_points: Optional[float] = Field(default=None, gt=0, strict=True, description="Manual profit target override in points (if dynamic_mode is disabled)")
    trail_points: Optional[float] = Field(default=None, gt=0, strict=True, description="Manual trailing stop override in points (if dynamic_mode is disabled)")
    session_cutoff_hour: int = Field(default=15, ge=9, le=15, strict=True, description="Intraday session cutoff hour (IST)")
    session_cutoff_min: int = Field(default=15, ge=0, le=59, strict=True, description="Intraday session cutoff minute (IST)")
    strategy_params: Dict[str, Any] = Field(default_factory=dict, description="Custom hyperparameters for selected strategy")


    @model_validator(mode="after")
    def supported_model(self):
        if self.strategy != "ema_trend" and self.timeframe not in {"1m", "3m", "5m", "15m", "30m", "1h"}:
            raise ValueError("timeframe is unsupported by the intraday research replay")
        contracts = EMA_REPLAY_CONTRACTS if self.strategy == "ema_trend" else UNIFIED_REPLAY_CONTRACTS
        if self.contract_type not in contracts:
            raise ValueError("contract_type is unsupported for the selected strategy")
        if self.expiry_cycle not in REPLAY_EXPIRIES:
            raise ValueError("expiry_cycle is unsupported")
        if self.strategy == "adaptive_edge":
            params = dict(self.strategy_params)
            canonical = params.pop("strategy_version", None)
            alias = params.pop("version", None)
            if canonical is not None and alias is not None and canonical != alias:
                raise ValueError("Conflicting Adaptive Edge strategy versions")
            version = canonical if canonical is not None else alias
            if version is not None and version not in ("v1_baseline", "v2_hardened"):
                raise ValueError("Unsupported Adaptive Edge strategy version")
            if version == "v1_baseline":
                if params:
                    raise ValueError("Unsupported Adaptive Edge V1 parameters")
            else:
                AdaptiveEdgeV2ReplayParameters.model_validate(params)
            self.strategy_params = ({"strategy_version": version, **params}
                                    if version is not None else params)
        elif self.strategy == "supertrend":
            # The single replay and walk-forward must admit the same bounded
            # parameters. Keep omitted fields omitted for the walk-forward grid.
            SupertrendResearchCandidate.model_validate(self.strategy_params)
        return self


class BacktestTradeLog(BaseModel):
    trade_id: int
    entry_time: str
    exit_time: str
    exit_time_kind: Optional[Literal["BAR_OPEN", "BAR_CLOSE", "INTRABAR_ASSUMED"]] = None
    exit_time_lower_bound: Optional[str] = None
    exit_time_upper_bound: Optional[str] = None
    symbol: Optional[str] = None
    direction: str   # LONG or SHORT
    entry_price: float
    exit_price: float
    qty: int
    lot_size: Optional[int] = None
    lot_size_source: Optional[str] = None
    required_entry_capital: Optional[float] = None
    sl_points: Optional[float] = None
    tp_points: Optional[float] = None
    reward_to_risk: Optional[float] = None
    gross_pnl: float
    friction_cost: float
    net_pnl: float
    return_pct: float
    mae_points: float
    mfe_points: float
    holding_bars: int
    exit_reason: str  # TARGET, STOP_LOSS, TRAILING_STOP, SESSION_CUTOFF, SIGNAL_REVERSAL
    partial_exit_qty: int = 0


class BacktestOpenPosition(BaseModel):
    """Unresolved research exposure; a terminal valuation is never an exit fill."""
    model_config = ConfigDict(allow_inf_nan=False)
    status: Literal["OPEN_AT_END"] = "OPEN_AT_END"
    trade_id: int
    entry_time: str
    mark_time: str
    symbol: str
    direction: str
    entry_price: float
    mark_price: float
    estimated_liquidation_price: float
    qty: int = Field(gt=0)
    partial_exit_qty: int = Field(default=0, ge=0)
    modelled_realized_pnl_inr: float
    modelled_unrealized_pnl_inr: float
    modelled_equity_pnl_inr: float
    estimated_exit_cost_inr: float
    total_modelled_friction_inr: float
    mae_points: float
    mfe_points: float


class PerformanceMetrics(BaseModel):
    total_trades: int
    winning_trades: int
    losing_trades: int
    breakeven_trades: int = 0
    win_rate_pct: float
    profit_factor: Optional[float]
    net_pnl_inr: float
    total_return_pct: float
    cagr_pct: Optional[float]
    max_drawdown_inr: float
    max_drawdown_pct: float
    max_drawdown_duration_bars: int
    sharpe_ratio: Optional[float]
    sortino_ratio: Optional[float]
    calmar_ratio: Optional[float]
    payoff_ratio: Optional[float]
    avg_win_inr: float
    avg_loss_inr: float
    expectancy_inr: float
    max_consecutive_wins: int
    max_consecutive_losses: int
    total_friction_inr: float
    friction_drag_pct: float


class EquityPoint(BaseModel):
    timestamp: str
    equity: float
    drawdown_pct: float
    high_water_mark: float


class MonteCarloResult(BaseModel):
    simulations: int
    method: Optional[str] = None
    seed: Optional[int] = None
    sample_trades: Optional[int] = None
    block_length: Optional[int] = None
    funding_rejection_path_pct: Optional[float] = None
    capital_exhaustion_path_pct: Optional[float] = None
    mean_return_pct: float
    median_return_pct: float
    p5_return_pct: float
    p95_return_pct: float
    p95_max_drawdown_pct: float
    prob_profit_pct: float


class UnifiedBacktestResult(BaseModel):
    strategy: str
    symbol: str
    timeframe: str
    data_source: str
    candles_evaluated: int
    funding_rejections: int = 0
    start_date: str
    end_date: str
    starting_capital: float
    ending_capital: float
    metrics: PerformanceMetrics
    equity_curve: List[EquityPoint]
    trades: List[BacktestTradeLog]
    open_positions: List[BacktestOpenPosition] = Field(default_factory=list)
    monte_carlo: Optional[MonteCarloResult] = None
    timestamp_ms: int
    ema_trend_report: Optional[Dict[str, Any]] = None
    # How the P&L was produced, so the UI can label it: "modelled_premium" (options priced by
    # a delta/theta model, not real option prices) or "underlying_points" (futures/spot).
    pricing_model: Optional[str] = None
    lot_size: Optional[int] = None
    lot_size_source: Optional[str] = None
    model_notes: List[str] = Field(default_factory=list)




class SupertrendResearchCandidate(BaseModel):
    """Explicit finite parameter grid; no implicit optimization."""
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False, frozen=True)
    period1: int = Field(default=10, ge=2, le=100)
    mult1: float = Field(default=1.5, gt=0, le=20)
    period2: int = Field(default=14, ge=2, le=100)
    mult2: float = Field(default=3.0, gt=0, le=20)


class UnifiedWalkForwardRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    replay: UnifiedBacktestRequest
    candidates: List[SupertrendResearchCandidate] = Field(min_length=1, max_length=12)
    warmup_sessions: int = Field(ge=1, le=120, strict=True)
    validation_sessions: int = Field(ge=1, le=120, strict=True)
    embargo_sessions: int = Field(ge=0, le=30, strict=True)
    holdout_sessions: int = Field(ge=1, le=120, strict=True)
    folds: int = Field(ge=1, le=8, strict=True)
    min_validation_trades: int = Field(ge=1, strict=True)

    @model_validator(mode="after")
    def supported_research(self):
        if (self.replay.strategy != "supertrend" or self.replay.instrument_scope != "single"
                or self.replay.timeframe not in {"1m", "3m", "5m", "15m", "30m", "1h"}):
            raise ValueError("Walk-forward requires single-instrument intraday SuperTrend research")
        if self.replay.strategy_params:
            raise ValueError("Specify SuperTrend parameters only through the candidate grid")
        if len({tuple(c.model_dump().items()) for c in self.candidates}) != len(self.candidates):
            raise ValueError("Duplicate research candidates")
        return self
