export interface StrategyDescriptor {
  id: string;
  name: string;
  category: string;
  description: string;
  default_timeframe: string;
  default_stop_points: number;
  default_target_points: number;
  default_trail_points: number;
}

export interface BacktestPreset {
  name: string;
  strategy: string;
  symbol: string;
  timeframe: string;
  lookback_days: number;
  lot_size: number;
  num_lots: number;
  starting_capital: number;
  stop_points: number;
  target_points: number;
  trail_points: number;
  slippage_points: number;
}

export interface UnifiedBacktestRequest {
  strategy: string;
  symbol: string;
  instrument_scope?: 'single' | 'indices' | 'fno_all' | 'fno_selected';
  scan_indices?: string[];
  scan_stocks?: string[];
  scan_all_stocks?: boolean;
  contract_type?: 'futures' | 'spot' | 'options_atm' | 'options_itm' | 'options_otm'
    | 'options_itm_1' | 'options_itm_2' | 'options_otm_1' | 'options_otm_2'
    | 'options_deep_itm' | 'options_deep_otm' | 'auto' | 'option' | 'options' | 'future';
  expiry_cycle?: 'weekly' | 'next_week' | 'monthly';
  strike_moneyness?: string[];
  data_source?: 'kite' | 'truedata' | 'auto';
  dynamic_mode?: boolean;
  timeframe: string;
  lookback_days: number;
  starting_capital: number;
  lot_size?: number;
  num_lots: number;
  slippage_points: number;
  brokerage_per_order: number;
  /** Futures STT override; omit to use the shared dated statutory schedule. */
  stt_pct?: number;
  stop_points?: number;
  target_points?: number;
  trail_points?: number;
  session_cutoff_hour: number;
  session_cutoff_min: number;
  strategy_params?: Record<string, any>;
}

export interface BacktestTrade {
  trade_id: number;
  entry_time: string;
  exit_time: string;
  exit_time_kind?: 'BAR_OPEN' | 'BAR_CLOSE' | 'INTRABAR_ASSUMED' | null;
  exit_time_lower_bound?: string | null;
  exit_time_upper_bound?: string | null;
  symbol?: string;
  direction: 'LONG' | 'SHORT';
  entry_price: number;
  exit_price: number;
  qty: number;
  lot_size?: number | null;
  lot_size_source?: string | null;
  required_entry_capital?: number | null;
  sl_points?: number;
  tp_points?: number;
  reward_to_risk?: number;
  gross_pnl: number;
  friction_cost: number;
  net_pnl: number;
  return_pct: number;
  mae_points: number;
  mfe_points: number;
  holding_bars: number;
  exit_reason: string;
  partial_exit_qty?: number;
}

export interface BacktestOpenPosition {
  status: 'OPEN_AT_END';
  trade_id: number;
  entry_time: string;
  mark_time: string;
  symbol: string;
  direction: string;
  entry_price: number;
  mark_price: number;
  estimated_liquidation_price: number;
  qty: number;
  partial_exit_qty: number;
  modelled_realized_pnl_inr: number;
  modelled_unrealized_pnl_inr: number;
  modelled_equity_pnl_inr: number;
  estimated_exit_cost_inr: number;
  total_modelled_friction_inr: number;
  mae_points: number;
  mfe_points: number;
}

export interface PerformanceMetrics {
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  breakeven_trades?: number;
  win_rate_pct: number;
  profit_factor: number | null;
  net_pnl_inr: number;
  total_return_pct: number;
  cagr_pct: number | null;
  max_drawdown_inr: number;
  max_drawdown_pct: number;
  max_drawdown_duration_bars: number;
  sharpe_ratio: number | null;
  sortino_ratio: number | null;
  calmar_ratio: number | null;
  payoff_ratio: number | null;
  avg_win_inr: number;
  avg_loss_inr: number;
  expectancy_inr: number;
  max_consecutive_wins: number;
  max_consecutive_losses: number;
  total_friction_inr: number;
  friction_drag_pct: number;
}

export interface EquityPoint {
  timestamp: string;
  equity: number;
  drawdown_pct: number;
  high_water_mark: number;
}

export interface MonteCarloSummary {
  simulations: number;
  method?: string | null;
  seed?: number | null;
  sample_trades?: number | null;
  block_length?: number | null;
  funding_rejection_path_pct?: number | null;
  capital_exhaustion_path_pct?: number | null;
  mean_return_pct: number;
  median_return_pct: number;
  p5_return_pct: number;
  p95_return_pct: number;
  p95_max_drawdown_pct: number;
  prob_profit_pct: number;
}

export interface UnifiedBacktestResult {
  strategy: string;
  symbol: string;
  timeframe: string;
  data_source: string;
  candles_evaluated: number;
  funding_rejections?: number;
  start_date: string;
  end_date: string;
  starting_capital: number;
  ending_capital: number;
  metrics: PerformanceMetrics;
  equity_curve: EquityPoint[];
  trades: BacktestTrade[];
  open_positions?: BacktestOpenPosition[];
  monte_carlo?: MonteCarloSummary;
  timestamp_ms: number;
  /** "modelled_premium" (options P&L from a delta/theta model) or "underlying_points". */
  pricing_model?: string | null;
  lot_size?: number | null;
  lot_size_source?: string | null;
  /** Plain-language caveats about how the result was produced. */
  model_notes?: string[];
}

/** Native fill/campaign result; never cast into the legacy one-entry/one-exit ledger. */
export interface EmaTrendUnifiedBacktestResult {
  format: 'EMA_TREND_LIFECYCLE_V1'; strategy: 'ema_trend'; report: import('./emaTrend').EmaTrendReplayReport;
}
export type UnifiedBacktestResponse = UnifiedBacktestResult | EmaTrendUnifiedBacktestResult;
