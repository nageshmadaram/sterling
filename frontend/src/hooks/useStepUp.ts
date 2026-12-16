import { useQuery } from '@tanstack/react-query';
import { api } from '../utils/api';
import { useKiteStatus } from './useKite';
import { useIsSimulation } from '../store/useViewStore';

export interface StepUpRow {
  rank: number;
  side_table: 'BUY' | 'SELL';
  symbol: string;
  exchange: string;
  tradingsymbol: string;
  instrument_type: 'index' | 'stock';
  ltp: number | null;
  chg: number | null;
  pct_chg: number | null;
  open: number | null;
  high: number | null;
  low: number | null;
  direction: 'BUY' | 'SELL' | null;
  signal_time: string | null;
  signal_time_note?: string | null;
  settlement_observation?: { time: string; ltp: number; source: string } | null;
  publisher_parity_verified?: false;
  data_source?: string | null;
  entry: number | null;
  entry_level: string | null;
  exit: number | null;
  exit_level: string | null;
  stoploss: number | null;
  last_signal: string | null;
  active: boolean;
  unavailable_reason: string | null;
}

export interface StepUpNextRow {
  symbol: string;
  status: 'WATCH' | 'WAIT';
  direction: 'BUY' | 'SELL' | null;
  watch_side: 'CE' | 'PE' | null;
  ltp: number | null;
  entry: number | null;
  target: number | null;
  stop: number | null;
  reward_risk: number | null;
  momentum_r: number | null;
  efficiency: number | null;
  trigger_price: number | null;
  trigger_time: string | null;
  received_at: string | null;
  transitions: number;
  reason: string;
}

export interface StepUpHistoricalWatch extends Omit<StepUpNextRow, 'status'> {
  status: 'HISTORICAL';
  data_eligible?: false;
  qualified_at: string;
  replayed?: boolean;
  signal_id?: string;
  evidence_kind?: 'TICKER_QUALIFICATION' | 'RECORDED_TICKER_REPLAY' | 'MINUTE_CLOSE_PROXY' | 'FRESH_MINUTE_CLOSE';
  outcome?: string;
  outcome_at?: string | null;
  outcome_price?: number | null;
}

export interface StepUpNextResponse {
  policy: string;
  research_only: true;
  live_execution: false;
  option_economics_verified: false;
  profitability_verified: false;
  observed_symbols: number;
  watch_count: number;
  rows: StepUpNextRow[];
  historical_watches?: StepUpHistoricalWatch[];
  signal_ledger?: StepUpHistoricalWatch[];
  minute_proxy_signals?: StepUpHistoricalWatch[];
  minute_proxy_symbols?: number;
  minute_cache_status?: string;
  minute_proxy_gate_audit?: {
    source: 'completed_minute_close_proxy';
    by_symbol: Record<string, {transition:number;transition_at:string;decision_at:string;direction:'BUY'|'SELL'|null;
      confirmation:'WAIT'|'PASS';momentum:'PASS'|'FAIL'|'UNAVAILABLE';reward_risk:'PASS'|'FAIL'|'UNAVAILABLE';disposition:string}[]>;
    unavailable_live_gates: string[];
    live_execution: false;
    unified_qualified: false;
  };
  minute_proxy_as_of?: Record<string,string>;
  minute_proxy_errors?: Record<string,string>;
  minute_candidates?: StepUpHistoricalWatch[];
  opening_window_missed?: boolean;
  live_feed_blocked?: boolean;
  live_blockers?: Record<string,string>;
  replay_coverage?: { recorded_ticker_symbols?: number; recorded_ticker_ticks?: number; seeded_symbols?: number; invalid_symbols?: Record<string, string> };
}

export interface PhpMaddyHybrid {
  policy: string;
  qualification: string;
  live_execution: false;
  feed_blocked: boolean;
  counts: Record<string, number>;
  rows: HybridObservation[];
  recent: HybridObservation[];
}
export interface HybridObservation {
  symbol: string; exchange: string; signal_id: number; direction: string;
  entry_time: string; entry: number; target?: number; target_level?: string;
  stop?: number; evidence: string; last_time?: string; last_price?: number;
  status: 'OPEN' | 'CLOSED' | 'UNRESOLVED' | 'SKIPPED';
  exit_time?: string | null; exit_price?: number | null; reason?: string | null;
}

export interface StepUpSignalsResponse {
  mode: 'SIGNALS';
  live_execution: false;
  account_id: string | null;
  session_date: string;
  session_phase: string;
  market_open: boolean;
  updated_time: string;
  hydrated_count: number;
  total_count: number;
  hydrating: boolean;
  reason: string | null;
  hydrate_error: string | null;
  provenance?: {
    source: string;
    synthetic: boolean;
    ticker_subscribed: boolean;
    live_open_symbols: number;
    live_tick_symbols: number;
    recorded_ticks_replayed: number;
    live_ticks_applied: number;
    backfill_1m_bars: number;
  };
  next_strategy?: StepUpNextResponse | null;
  php_maddy_hybrid?: PhpMaddyHybrid | null;
  buy_count: number;
  sell_count: number;
  abstained_count: number;
  buy_rows: StepUpRow[];
  sell_rows: StepUpRow[];
  pending_rows: StepUpRow[];
}

const isAuthDenied = (err: unknown): boolean =>
  [401, 403].includes((err as { status?: number } | null)?.status ?? 0);

/** Read-only StepUp V4 ladder signals query backed by active Zerodha Kite data. */
export function useStepUpSignals(enabled = true) {
  const isSim = useIsSimulation();
  const broker = useKiteStatus();
  const brokerConnected = broker.isSuccess && broker.data?.connected === true;
  const accountId = (broker.data as { account_id?: string | null } | undefined)?.account_id ?? null;

  return useQuery<StepUpSignalsResponse>({
    queryKey: ['stepup-signals', accountId ?? 'active', isSim ? 'sim' : 'live'],
    enabled: enabled && !isSim && brokerConnected,
    retry: false,
    gcTime: 0,
    refetchOnMount: 'always',
    refetchInterval: (query) => {
      if (isAuthDenied(query.state.error)) return false;
      return query.state.data?.hydrating ? 1800 : 5000;
    },
    queryFn: ({ signal }) => {
      const qs = accountId ? `?account_id=${encodeURIComponent(accountId)}` : '';
      return api.get<StepUpSignalsResponse>(`/api/v1/stepup/signals${qs}`, { signal });
    },
  });
}

export async function resyncStepUpSignals(accountId: string | null): Promise<StepUpSignalsResponse> {
  const params = new URLSearchParams({ refresh: 'true' });
  if (accountId) params.set('account_id', accountId);
  return api.get<StepUpSignalsResponse>(`/api/v1/stepup/signals?${params.toString()}`);
}


export interface StepUpHistoryResponse {
  session_date: string;
  reason: string | null;
  next_strategy: StepUpNextResponse | null;
}

export function useStepUpHistory(sessionDate: string, enabled: boolean) {
  const isSim = useIsSimulation();
  const broker = useKiteStatus();
  const accountId = (broker.data as { account_id?: string | null } | undefined)?.account_id ?? null;
  return useQuery<StepUpHistoryResponse>({
    queryKey: ['stepup-history', accountId, sessionDate, isSim],
    enabled: enabled && !isSim && !!accountId && !!sessionDate,
    retry: false,
    staleTime: 5 * 60_000,
    gcTime: 5 * 60_000,
    refetchOnWindowFocus: false,
    queryFn: ({signal}) => {
      // Manual refetch bypasses React Query's enabled flag.
      if (isSim || !accountId || !sessionDate) {
        throw new Error('StepUp history requires an active real broker account');
      }
      const qs = new URLSearchParams({history_date: sessionDate});
      if (accountId) qs.set('account_id', accountId);
      return api.get<StepUpHistoryResponse>(`/api/v1/stepup/signals?${qs}`, {signal});
    },
  });
}


export interface StepUpPaperCard {
  symbol: string; contract: string; side: 'CE' | 'PE'; strike: number; expiry: string;
  quantity: number; entry_at: string; entry_premium_proxy: number; entry_fee: number;
  underlying_entry: number; underlying_stop: number; underlying_target: number;
  modeled_premium_risk_inr: number; status: 'PAPER_CLOSED' | 'PAPER_UNRESOLVED';
  net_pnl?: number; exit_premium_proxy?: number; exit_at?: string; exit_reason?: string;
  actual_fill: false; actionable: false; option_target: null; option_stop_price: null;
}
export interface StepUpPaperHistoryResponse {
  session_date: string; reason: string | null; live_execution: false; actionable: false;
  report: null | {session_date: string; research_only: true; live_execution: false;
    actionable: false; capture_issues: string[]; cards: StepUpPaperCard[]; slippage_bps_per_side: number};
}
export function useStepUpPaperHistory(sessionDate: string, enabled: boolean) {
  const isSim=useIsSimulation();
  const broker=useKiteStatus();
  const accountId=(broker.data as {account_id?: string | null} | undefined)?.account_id ?? null;
  return useQuery<StepUpPaperHistoryResponse>({
    queryKey:['stepup-paper-history',accountId,sessionDate,isSim],
    enabled:enabled && !isSim && !!accountId && !!sessionDate,
    retry:false,gcTime:0,staleTime:0,refetchOnWindowFocus:false,
    queryFn:({signal}) => {
      if (isSim || !accountId || !sessionDate) throw new Error('StepUp paper history requires an active real broker account');
      return api.get<StepUpPaperHistoryResponse>(
        '/api/v1/stepup/paper-history?'+new URLSearchParams({session_date:sessionDate,account_id:accountId}),{signal});
    },
  });
}
