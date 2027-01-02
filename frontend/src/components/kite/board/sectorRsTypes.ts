export type SectorRsSignalStatus =
  | 'ACTIVE'
  | 'TARGET_HIT'
  | 'STOP_HIT'
  | 'EOD_EXIT'
  | 'SKIPPED'
  | 'OPTIMAL_ENTRY'
  | 'ARMED_WATCH'
  | 'TOO_EARLY'
  | 'TOO_LATE'
  | 'LOW_RR'
  | 'INVALIDATED';

export interface SectorRsDayAnchor {
  regime: 'BULLISH' | 'BEARISH' | 'NEUTRAL_CHOP' | 'PRE_30M_CLOSE' | string;
  symbol: string;
  chg_pct: number;
  clv: number;
  body_ratio: number;
  or_high: number;
  or_low: number;
  reason: string;
}

export interface SectorRsDaySector {
  index_key: string;
  label: string;
  rs_score: number | null;
  chg_prev_pct: number | null;
  rank: number | null;
  picked: boolean;
  overlap_warning: boolean;
  available: boolean;
}

export interface SectorRsDaySummary {
  session_date: string;
  anchor: SectorRsDayAnchor;
  sectors: SectorRsDaySector[];
  unmapped_sectors: string[];
}

export interface SectorRsLevels {
  pdh: number | null;
  pdl: number | null;
  pdc: number | null;
  orh_30: number;
  orl_30: number;
  r1_30?: number;
  s1_30?: number;
  swing_high_15: number;
  swing_low_15: number;
  ema20_15: number;
  atr_15: number;
}

export interface SectorRsFeedSignal {
  id: string;
  session_date: string;
  signal_time: string;
  symbol: string;
  symbol_key: string;
  exchange: string;
  sector_key: string;
  sector_label: string;
  direction: 'LONG' | 'SHORT';
  side: 'BUY' | 'SELL';
  setup_type: string;
  entry_price: number;
  current_price: number;
  live_ltp?: number;
  stop_loss: number;
  target: number;
  target_2?: number;
  exit_price: number | null;
  exit_time: string | null;
  points_diff: number;
  points_pct: number;
  status: SectorRsSignalStatus;
  proximity_state: string;
  signed_dist_pct: number;
  chase_risk_ratio: number;
  chase_band: number;
  nominal_rr: number;
  effective_rr: number;
  rs_vs_nifty: number;
  rs_vs_sector: number;
  consolidated_rank: number;
  selected_pick: boolean;
  overlap_blocked: boolean;
  levels: SectorRsLevels;
  historical: boolean;
  order_eligible: boolean;
  reason: string;
}

export interface SectorRsSignalsFeedPayload {
  strategy: 'sector_rs';
  strategy_name: string;
  source: string;
  source_note?: string | null;
  scan_state?: 'ready' | 'scanning' | 'disconnected' | 'simulation' | 'account_mismatch' | 'error' | 'empty' | 'idle';
  scanned_count?: number;
  universe_count?: number;
  market_open: boolean;
  as_of: string;
  total_signals: number;
  active_count: number;
  closed_count: number;
  wins: number;
  losses: number;
  net_points: number;
  mapping_source: string;
  unmapped_sectors: string[];
  days: SectorRsDaySummary[];
  signals: SectorRsFeedSignal[];
  rules_summary?: {
    style: string;
    entry_window: string;
    eod_exit: string;
    filters: string;
  };
  read_only: boolean;
  live_execution: boolean;
  auto_execution: boolean;
  disclaimer: string;
}

export interface SectorRsSnapshotAnchor extends SectorRsDayAnchor {
  open: number;
  high: number;
  low: number;
  close: number;
  prev_close: number;
  confirmed_at: string | null;
}

export interface SectorRsSnapshotSector extends SectorRsDaySector {
  tradingsymbol?: string;
  open?: number | null;
  close?: number | null;
  prev_close?: number | null;
  chg_open_pct?: number | null;
  rs_prev_pct?: number | null;
  rs_open_pct?: number | null;
  constituent_count?: number;
  unavailable_reason?: string | null;
}

export interface SectorRsCandidate {
  key: string;
  tradingsymbol: string;
  exchange: string;
  sector_key: string;
  sector_label: string;
  direction: 'LONG' | 'SHORT';
  chg_prev_pct: number;
  chg_open_pct: number;
  rs_vs_nifty: number;
  rs_vs_sector: number;
  setup_type: string;
  levels: SectorRsLevels;
  entry: number;
  stop_loss: number;
  target_1: number;
  target_2: number;
  ltp: number;
  signed_dist_pct: number;
  chase_risk_ratio: number;
  chase_band: number;
  nominal_rr: number;
  effective_rr: number;
  state: 'OPTIMAL_ENTRY' | 'ARMED_WATCH' | 'TOO_EARLY' | 'TOO_LATE' | 'LOW_RR' | 'INVALIDATED';
  consolidated_rank: number;
  selected_pick: boolean;
  overlap_blocked: boolean;
  reason: string;
  signal_at: string | null;
}

export interface SectorRsSnapshot {
  strategy: 'sector_rs';
  strategy_name: string;
  session_date: string;
  evaluated_at: string;
  market_open: boolean;
  mapping_source: string;
  classification_issue: string | null;
  universe_fingerprint: string;
  catalog_count: number;
  selected_count: number;
  unmapped_sectors: string[];
  unavailable_indices: string[];
  anchor: SectorRsSnapshotAnchor;
  sectors: SectorRsSnapshotSector[];
  candidates: SectorRsCandidate[];
  winner: SectorRsCandidate | null;
  read_only: boolean;
  live_execution: boolean;
  auto_execution: boolean;
  order_eligible: boolean;
  disclaimer: string;
}

export interface SectorRsConfig {
  clv_bull: number;
  clv_bear: number;
  min_body_ratio: number;
  top_sectors: number;
  per_sector_stocks: number;
  max_exhaustion_pct: number;
  max_stop_pct: number;
  min_effective_rr: number;
  max_concurrent_picks: number;
  allow_overlap_bank_fin: boolean;
  anchor_index: string;
  sector_keys: string[];
  sector_members: Record<string, string[]>;
}

export interface SectorRsIndexOption {
  key: string;
  symbol: string;
  name: string;
  selected: boolean;
  enabled?: boolean;
  is_anchor?: boolean;
  resolved_count?: number;
  manual_count?: number;
  source?: 'manual' | 'classification' | 'none';
}

export interface SectorRsClassificationSummary {
  source: string | null;
  total_rows: number;
  known_at: string | null;
  valid_until: string | null;
  issue: string | null;
}

export interface SectorRsConfigResponse {
  config: SectorRsConfig;
  available_indices: SectorRsIndexOption[];
  mapping_source?: string;
  classification_summary?: SectorRsClassificationSummary;
  universe_fingerprint: string;
}

export interface SectorRsCatalogSearchResponse {
  items: Array<{ key: string; symbol: string; name: string; kind: string; fno: boolean; selected: boolean }>;
  total_matches: number;
}
