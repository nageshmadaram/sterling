"""Indian-market unified backtest schemas."""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


_EMA_CONTRACT_TYPES = {"spot", "future", "futures", "option", "options", "auto"}
_UNIFIED_CONTRACT_TYPES = {
    "spot", "futures", "options_atm", "options_itm", "options_otm",
    "options_itm_1", "options_itm_2", "options_deep_itm",
    "options_otm_1", "options_otm_2", "options_deep_otm",
}


class AdaptiveEdgeBacktestParams(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    strategy_version: Literal["v1_baseline", "v2_hardened"] = "v2_hardened"
    vol_surge_mult: float = Field(default=1.8, gt=0)
    atr_mult: float = Field(default=1.35, gt=0)
    min_body_ratio: float = Field(default=0.70, ge=0, le=1)
    tranche_a_r: float = Field(default=1.0, gt=0)
    stagnation_bars: int = Field(default=6, ge=1)

    @model_validator(mode="before")
    @classmethod
    def normalize_version_alias(cls, value):
        if isinstance(value, dict) and "version" in value:
            value = dict(value)
            version = value.pop("version")
            if value.setdefault("strategy_version", version) != version:
                raise ValueError("Adaptive Edge strategy_version and version disagree")
        return value

    @model_validator(mode="after")
    def validate_version_parameters(self):
        if self.strategy_version == "v1_baseline" and self.model_fields_set - {"strategy_version"}:
            raise ValueError("Adaptive Edge V1 accepts only its fixed baseline parameters")
        return self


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
    scan_all_stocks: bool = Field(default=False, description="Scan full eligible ~180+ F&O universe")
    contract_type: str = Field(
        default="futures",
        description="Contract type to simulate: 'futures', 'options_atm', 'options_itm', 'options_otm', 'spot'; EMA exact instruments also accept 'auto', 'future', 'option'",
    )
    expiry_cycle: Literal["weekly", "next_week", "monthly"] = Field(
        default="weekly",
        description="Expiry cycle for indicative option pricing",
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
        default=True,
        description="Dynamic Autonomous Mode: calculates dynamic ATR Stop Loss, Volatility TP, and Break-Even/TSL upgrades automatically per trade",
    )
    timeframe: str = Field(default="5m", description="Candle timeframe: 1m, 3m, 5m, 15m, 30m, 1h, mtf_confluence")
    lookback_days: int = Field(default=30, strict=True, ge=3, le=365, description="Lookback window in calendar days")
    starting_capital: float = Field(default=100000.0, strict=True, ge=1000.0, description="Starting capital in INR")
    lot_size: Optional[int] = Field(default=None, strict=True, gt=0, description="Lot size override. Default: instrument master, else the dated exchange table for index underlyings")
    num_lots: int = Field(default=1, strict=True, ge=1, le=100, description="Number of lots traded per setup")
    slippage_points: float = Field(default=0.5, strict=True, ge=0.0, le=20.0, description="Slippage buffer in points per fill")
    brokerage_per_order: float = Field(default=20.0, strict=True, ge=0.0, description="Flat brokerage in INR per order")
    stt_pct: Optional[float] = Field(default=None, strict=True, ge=0.0, description="Futures STT override on sell turnover. Default None = shared dated statutory schedule (0.05% from 2026-04-01)")
    stop_points: Optional[float] = Field(default=None, strict=True, gt=0, description="Manual hard stop override in points (if dynamic_mode is disabled)")
    target_points: Optional[float] = Field(default=None, strict=True, gt=0, description="Manual profit target override in points (if dynamic_mode is disabled)")
    trail_points: Optional[float] = Field(default=None, strict=True, gt=0, description="Manual trailing stop override in points (if dynamic_mode is disabled)")
    session_cutoff_hour: int = Field(default=15, strict=True, ge=9, le=15, description="Intraday session cutoff hour (IST)")
    session_cutoff_min: int = Field(default=15, strict=True, ge=0, le=59, description="Intraday session cutoff minute (IST)")
    strategy_params: Dict[str, Any] = Field(default_factory=dict, description="Custom hyperparameters for selected strategy")

    @model_validator(mode="after")
    def validate_strategy_configuration(self):
        supported = (
            _EMA_CONTRACT_TYPES if self.strategy == "ema_trend" else _UNIFIED_CONTRACT_TYPES
        )
        if self.contract_type not in supported:
            raise ValueError(f"Unsupported contract_type for {self.strategy}: {self.contract_type}")
        if self.strategy == "adaptive_edge":
            params = AdaptiveEdgeBacktestParams.model_validate(self.strategy_params)
            self.strategy_params = params.model_dump(exclude_unset=True)
        return self


class BacktestTradeLog(BaseModel):
    trade_id: int
    entry_time: str
    exit_time: str
    symbol: Optional[str] = None
    direction: str   # LONG or SHORT
    entry_price: float
    exit_price: float
    qty: int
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


class PerformanceMetrics(BaseModel):
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate_pct: float
    profit_factor: float
    net_pnl_inr: float
    total_return_pct: float
    cagr_pct: float
    max_drawdown_inr: float
    max_drawdown_pct: float
    max_drawdown_duration_bars: int
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    payoff_ratio: float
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
    monte_carlo: Optional[MonteCarloResult] = None
    timestamp_ms: int
    ema_trend_report: Optional[Dict[str, Any]] = None
    # How the P&L was produced, so the UI can label it: "modelled_premium" (options priced by
    # a delta/theta model, not real option prices) or "underlying_points" (futures/spot).
    pricing_model: Optional[str] = None
    lot_size: Optional[int] = None
    lot_size_source: Optional[str] = None
    model_notes: List[str] = Field(default_factory=list)


