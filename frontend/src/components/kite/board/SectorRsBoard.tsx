import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../../utils/api';
import { useKiteLtp, useKiteStatus } from '../../../hooks/useKite';
import { useIsSimulation } from '../../../store/useViewStore';
import { useOrderWindowStore } from '../../../store/useOrderWindowStore';
import { openSettingsSection } from '../config/registry';
import { PanelCard, PanelSectionHeading, ConfigNote } from '../config/ConfigPrimitives';
import './SectorRsBoard.css';

export interface SectorRsAnchor {
  regime: 'BULLISH' | 'BEARISH' | 'NEUTRAL_CHOP' | 'PRE_30M_CLOSE';
  symbol: string;
  open: number;
  high: number;
  low: number;
  close: number;
  prev_close: number;
  chg_pct: number;
  clv: number;
  body_ratio: number;
  or_high: number;
  or_low: number;
  confirmed_at: string | null;
  reason: string;
}

export interface SectorRsSector {
  index_key: string;
  label: string;
  tradingsymbol: string;
  open: number | null;
  close: number | null;
  prev_close: number | null;
  chg_prev_pct: number | null;
  chg_open_pct: number | null;
  rs_prev_pct: number | null;
  rs_open_pct: number | null;
  rs_score: number | null;
  rank: number | null;
  picked: boolean;
  overlap_warning: boolean;
  constituent_count: number;
  available: boolean;
  unavailable_reason: string | null;
}

export interface SectorRsLevels {
  pdh: number | null;
  pdl: number | null;
  pdc: number | null;
  orh_30: number;
  orl_30: number;
  r1_30: number;
  s1_30: number;
  swing_high_15: number;
  swing_low_15: number;
  ema20_15: number;
  atr_15: number;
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
  anchor: SectorRsAnchor;
  sectors: SectorRsSector[];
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

interface SectorRsConfigResponse {
  config: SectorRsConfig;
  available_indices: Array<{ key: string; symbol: string; name: string; selected: boolean }>;
  universe_fingerprint: string;
}

interface CatalogSearchResponse {
  items: Array<{ key: string; symbol: string; name: string; kind: string; fno: boolean; selected: boolean }>;
  total_matches: number;
}

const fmt = (n: number | null | undefined) => (n == null || !Number.isFinite(n) ? '—' : n.toFixed(2));
const fmtPct = (n: number | null | undefined) => (n == null || !Number.isFinite(n) ? '—' : `${n >= 0 ? '+' : ''}${n.toFixed(2)}%`);

function stateBadgeClass(state: SectorRsCandidate['state']): string {
  if (state === 'OPTIMAL_ENTRY') return 'srs-badge srs-badge--bull';
  if (state === 'ARMED_WATCH' || state === 'TOO_EARLY') return 'srs-badge srs-badge--warn';
  return 'srs-badge srs-badge--bear';
}

function stateLabel(c: SectorRsCandidate): string {
  if (c.selected_pick) return 'PICK #1 · OPTIMAL';
  if (c.overlap_blocked) return 'OVERLAP CAP';
  return c.state.replaceAll('_', ' ');
}

function recomputeLiveCandidate(c: SectorRsCandidate, livePx: number): SectorRsCandidate {
  const d = c.direction === 'LONG' ? 1 : -1;
  const risk = d * (c.entry - c.stop_loss);
  const reward = d * (c.target_1 - c.entry);
  if (risk <= 0 || reward <= 0 || c.entry <= 0) return c;
  const progress = d * (livePx - c.entry);
  const distPct = Number(((progress / c.entry) * 100).toFixed(2));
  const chaseR = Number((progress / risk).toFixed(2));
  const remRisk = d * (livePx - c.stop_loss);
  const remReward = d * (c.target_1 - livePx);
  const effRr = remRisk > 0 ? Number((remReward / remRisk).toFixed(2)) : 0;
  let state: SectorRsCandidate['state'] = c.state;
  if (remRisk <= 0) state = 'INVALIDATED';
  else if (progress < 0) state = Math.abs(distPct) <= 0.35 ? 'ARMED_WATCH' : 'TOO_EARLY';
  else if (progress > c.chase_band) state = 'TOO_LATE';
  else if (effRr < 1.5) state = 'LOW_RR';
  else state = 'OPTIMAL_ENTRY';
  return {
    ...c,
    ltp: Number(livePx.toFixed(2)),
    signed_dist_pct: distPct,
    chase_risk_ratio: chaseR,
    effective_rr: effRr,
    state,
  };
}

export function SectorRsBoard({ onOpenChart }: { onOpenChart?: (symbol: string) => void }) {
  const [sessionDate, setSessionDate] = useState<string>('');
  const isSimulation = useIsSimulation();
  const kiteStatus = useKiteStatus();
  const openOrderWindow = useOrderWindowStore((s) => s.openOrderWindow);

  const accountId =
    !isSimulation && kiteStatus.data?.connected === true && kiteStatus.data?.account_id
      ? kiteStatus.data.account_id
      : '';

  const query = useQuery<SectorRsSnapshot>({
    queryKey: ['sector-rs-snapshot', accountId, sessionDate],
    enabled: Boolean(accountId),
    retry: false,
    staleTime: 30_000,
    refetchOnWindowFocus: false,
    refetchInterval: (q) => (q.state.data?.market_open ? 60_000 : false),
    refetchIntervalInBackground: false,
    queryFn: ({ signal }) => {
      const qs = new URLSearchParams({ account_id: accountId });
      if (sessionDate) qs.set('session_date', sessionDate);
      return api.get<SectorRsSnapshot>(`/api/v1/sector-rs/snapshot?${qs.toString()}`, { signal });
    },
  });

  const data = query.data;
  const liveQuoteKeys = useMemo(
    () => (data?.market_open ? data.candidates.map((c) => c.key) : []),
    [data?.market_open, data?.candidates],
  );
  const { data: liveLtp } = useKiteLtp(liveQuoteKeys, liveQuoteKeys.length > 0 && Boolean(accountId));

  const candidates = useMemo(() => {
    if (!data) return [];
    if (!liveLtp || !data.market_open) return data.candidates;
    return data.candidates.map((c) => {
      const px = liveLtp[c.key]?.last_price;
      return typeof px === 'number' && Number.isFinite(px) && px > 0 ? recomputeLiveCandidate(c, px) : c;
    });
  }, [data, liveLtp]);

  const maxAbsRs = useMemo(() => {
    const vals = (data?.sectors ?? []).map((s) => Math.abs(s.rs_score ?? 0));
    return Math.max(0.5, ...vals);
  }, [data?.sectors]);

  if (isSimulation) {
    return (
      <section className="sector-rs-board" aria-label="Sector RS signals">
        <div className="srs-card">
          <div className="srs-title">Sector RS requires Broker book</div>
          <p className="srs-sub">
            Switch from Simulation to a connected Zerodha Kite session to evaluate real 30m Nifty trend, Top-3 sector relative strength, and 30m/15m levels.
          </p>
        </div>
      </section>
    );
  }

  if (!accountId) {
    return (
      <section className="sector-rs-board" aria-label="Sector RS signals">
        <div className="srs-card">
          <div className="srs-title">Connect Zerodha Kite for Sector RS</div>
          <p className="srs-sub">
            Active real Kite credentials are required to resolve the live broker catalog and 30m/15m candles. No fabricated market data is substituted.
          </p>
        </div>
      </section>
    );
  }

  const anchorTone =
    data?.anchor.regime === 'BULLISH'
      ? 'srs-badge srs-badge--bull'
      : data?.anchor.regime === 'BEARISH'
        ? 'srs-badge srs-badge--bear'
        : 'srs-badge srs-badge--warn';

  const handleOrderTicket = (c: SectorRsCandidate) => {
    openOrderWindow({
      symbol: c.tradingsymbol,
      exchange: c.exchange || 'NSE',
      initialSide: c.direction === 'LONG' ? 'BUY' : 'SELL',
      initialQty: 1,
      lotSize: 1,
      lastPrice: c.ltp,
      tag: 'SECTOR_RS',
      fromSignal: true,
      planStop: c.stop_loss,
      initialSlPct: Number((Math.abs((c.entry - c.stop_loss) / c.entry) * 100).toFixed(2)),
      initialTgtPct: Number((Math.abs((c.target_1 - c.entry) / c.entry) * 100).toFixed(2)),
    });
  };

  return (
    <section className="sector-rs-board" aria-label="Sector RS signals">
      <div className="srs-toolbar">
        <div className="srs-toolbar-group">
          <span className="srs-title">Sector RS</span>
          <span className="srs-badge srs-badge--muted">
            {data?.market_open ? 'Live session' : data?.session_date ? `Session ${data.session_date}` : 'Ready'}
          </span>
        </div>
        <div className="srs-toolbar-group">
          <input
            type="date"
            aria-label="Sector RS session date"
            className="srs-date-input"
            value={sessionDate || data?.session_date || ''}
            onChange={(e) => setSessionDate(e.target.value)}
          />
          <button
            type="button"
            className="srs-pill"
            onClick={() => void query.refetch()}
            disabled={query.isFetching}
          >
            {query.isFetching ? 'Scanning…' : 'Scan'}
          </button>
          <button
            type="button"
            className="srs-pill"
            onClick={() => openSettingsSection('sectorRs')}
          >
            Settings
          </button>
        </div>
      </div>

      {query.isError && (
        <div className="srs-card">
          <div className="srs-title srs-neg">Unable to load Sector RS evaluation</div>
          <p className="srs-sub">{String((query.error as Error)?.message || 'Broker data unavailable')}</p>
        </div>
      )}

      {data && (
        <>
          {/* Stage 1: Nifty 50 30m Anchor */}
          <div className="srs-card">
            <div className="srs-card-head">
              <span className="srs-title">1. Nifty 50 30-Min Anchor (09:45 Close)</span>
              <span className={anchorTone}>{data.anchor.regime.replaceAll('_', ' ')}</span>
            </div>
            <p className="srs-sub">{data.anchor.reason}</p>
            <div className="srs-anchor-metrics">
              <div className="srs-metric">
                <div className="srs-metric-lbl">30m Chg</div>
                <div className={`srs-metric-val ${data.anchor.chg_pct >= 0 ? 'srs-pos' : 'srs-neg'}`}>
                  {fmtPct(data.anchor.chg_pct)}
                </div>
              </div>
              <div className="srs-metric">
                <div className="srs-metric-lbl">CLV / Body</div>
                <div className="srs-metric-val">{fmt(data.anchor.clv)} / {fmt(data.anchor.body_ratio)}</div>
              </div>
              <div className="srs-metric">
                <div className="srs-metric-lbl">OR High</div>
                <div className="srs-metric-val">{fmt(data.anchor.or_high)}</div>
              </div>
              <div className="srs-metric">
                <div className="srs-metric-lbl">OR Low</div>
                <div className="srs-metric-val">{fmt(data.anchor.or_low)}</div>
              </div>
            </div>
          </div>

          {/* Stage 2 & 3: Sector Relative Strength Ranking */}
          <div className="srs-card">
            <div className="srs-card-head">
              <span className="srs-title">2. Sector Relative Strength vs Nifty (Top 3 Picked)</span>
              <span className="srs-sub">{data.catalog_count.toLocaleString('en-IN')} broker instruments</span>
            </div>
            <div className="srs-sector-list">
              {data.sectors.map((s) => {
                const score = s.rs_score ?? 0;
                const widthPct = Math.min(100, Math.round((Math.abs(score) / maxAbsRs) * 100));
                const barColor = !s.available
                  ? 'rgba(148,163,184,0.4)'
                  : score >= 0
                    ? 'var(--k-green, #15803d)'
                    : 'var(--k-red, #dc2626)';
                return (
                  <div className="srs-sector-row" key={s.index_key}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 4, minWidth: 0 }}>
                      {s.picked && <span className="srs-badge srs-badge--bull">#{s.rank}</span>}
                      <span style={{ fontWeight: s.picked ? 700 : 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {s.label}
                      </span>
                    </div>
                    <div className="srs-sector-bar-track" title={`RS Score ${fmtPct(s.rs_score)} | Chg ${fmtPct(s.chg_prev_pct)}`}>
                      <div className="srs-sector-bar-fill" style={{ width: `${widthPct}%`, background: barColor }} />
                    </div>
                    <div style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                      {s.available ? (
                        <span className={score >= 0 ? 'srs-pos' : 'srs-neg'}>
                          RS {fmtPct(s.rs_score)}
                        </span>
                      ) : (
                        <span className="srs-sub">N/A</span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {data.sectors.some((s) => s.overlap_warning) && (
              <div className="srs-badge srs-badge--warn">
                BankNifty &amp; Finance overlap detected — shared banking stocks deduplicated; max 1 Financials slot enforced.
              </div>
            )}

            {data.unmapped_sectors.length > 0 && (
              <div className="srs-card" style={{ padding: 8 }}>
                <div className="srs-title">Sector stocks not mapped yet</div>
                <p className="srs-sub">
                  Picked sectors without configured constituents ({data.unmapped_sectors.map((k) => k.replace('NSE:', '')).join(', ')}) have no static fallback. Assign stocks from the live broker catalog in Sector RS Settings or import StepUp sector classification.
                </p>
                <div>
                  <button type="button" className="srs-pill" onClick={() => openSettingsSection('sectorRs')}>
                    Assign Sector Stocks
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Stage 4 & 5: Consolidated Signals & LTP Proximity */}
          <div className="srs-card">
            <div className="srs-card-head">
              <span className="srs-title">3. Consolidated Signals &amp; LTP Proximity Gate</span>
              <span className="srs-sub">{candidates.length} consolidated setups</span>
            </div>
            <div className="srs-prox-legend">
              <div className="srs-badge srs-badge--warn" style={{ justifyContent: 'center' }}>Early (&lt; Entry)</div>
              <div className="srs-badge srs-badge--bull" style={{ justifyContent: 'center' }}>Optimal (0..0.30R)</div>
              <div className="srs-badge srs-badge--bear" style={{ justifyContent: 'center' }}>Late (&gt; ChaseBand)</div>
            </div>

            {candidates.length === 0 ? (
              <p className="srs-sub">
                {data.anchor.regime === 'NEUTRAL_CHOP' || data.anchor.regime === 'PRE_30M_CLOSE'
                  ? data.anchor.reason
                  : 'No aligned constituent candidates met the anti-exhaustion and S/R criteria for this session.'}
              </p>
            ) : (
              <div className="srs-signal-list">
                {candidates.map((c) => {
                  const canTicket = data.market_open && data.order_eligible && c.state === 'OPTIMAL_ENTRY';
                  return (
                    <article
                      key={c.key}
                      className={`srs-signal-row ${c.selected_pick ? 'srs-signal-row--winner' : ''}`}
                    >
                      <div className="srs-signal-top">
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                          <span className="srs-title">#{c.consolidated_rank} {c.tradingsymbol}</span>
                          <span className="srs-badge srs-badge--muted">{c.sector_label}</span>
                          <span className={c.direction === 'LONG' ? 'srs-badge srs-badge--bull' : 'srs-badge srs-badge--bear'}>
                            {c.direction}
                          </span>
                          <span className={stateBadgeClass(c.state)}>{stateLabel(c)}</span>
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          {onOpenChart && (
                            <button type="button" className="srs-pill" onClick={() => onOpenChart(c.key)}>
                              Chart
                            </button>
                          )}
                          <button
                            type="button"
                            className={`srs-action-btn ${c.direction === 'LONG' ? 'srs-action-btn--primary' : 'srs-action-btn--short'}`}
                            disabled={!canTicket}
                            title={canTicket ? 'Open manual order confirmation ticket' : 'Manual ticket enabled only on live market OPTIMAL_ENTRY rows'}
                            onClick={() => handleOrderTicket(c)}
                          >
                            {c.direction === 'LONG' ? 'Buy Ticket' : 'Sell Ticket'}
                          </button>
                        </div>
                      </div>

                      <div className="srs-levels-grid">
                        <div><div className="srs-metric-lbl">Entry (E)</div><div className="srs-metric-val">{fmt(c.entry)}</div></div>
                        <div><div className="srs-metric-lbl">LTP</div><div className="srs-metric-val">{fmt(c.ltp)}</div></div>
                        <div><div className="srs-metric-lbl">Stop Loss</div><div className="srs-metric-val srs-neg">{fmt(c.stop_loss)}</div></div>
                        <div><div className="srs-metric-lbl">Target 1 / 2</div><div className="srs-metric-val srs-pos">{fmt(c.target_1)} / {fmt(c.target_2)}</div></div>
                        <div><div className="srs-metric-lbl">Dist / Eff R:R</div><div className="srs-metric-val">{fmtPct(c.signed_dist_pct)} · {fmt(c.effective_rr)}R</div></div>
                      </div>

                      <div className="srs-sr-strip">
                        <span>Setup: {c.setup_type.replaceAll('_', ' ')}</span>
                        <span>30m OR: {fmt(c.levels.orl_30)}–{fmt(c.levels.orh_30)}</span>
                        <span>15m Swing: {fmt(c.levels.swing_low_15)}–{fmt(c.levels.swing_high_15)}</span>
                        <span>EMA20: {fmt(c.levels.ema20_15)}</span>
                      </div>
                      <div className="srs-sub">{c.reason}</div>
                    </article>
                  );
                })}
              </div>
            )}
          </div>

          <details className="srs-card">
            <summary className="srs-title" style={{ cursor: 'pointer' }}>
              Strategy Guide &amp; Safety Rules (Read-only)
            </summary>
            <p className="srs-sub">
              1) Wait for 09:45 IST Nifty 30m close. 2) Rank 6 sectors (BankNifty, IT, Pharma, Auto, Finance, Realty) vs Nifty and take Top 3. 3) Pick Top Gainers/Losers per sector. 4) Map 30m &amp; 15m S/R for Entry, SL, T1, T2. 5) Consolidate and enter only Rank #1 inside the Optimal Chase Band with Effective R:R &ge; 1.5.
            </p>
            <p className="srs-sub">{data.disclaimer}</p>
          </details>
        </>
      )}
    </section>
  );
}

export function SectorRsSettingsPanel() {
  const qc = useQueryClient();
  const kite = useKiteStatus();
  const accountId = kite.data?.connected && kite.data?.account_id ? kite.data.account_id : '';
  const [draft, setDraft] = useState<SectorRsConfig | null>(null);
  const [activeSector, setActiveSector] = useState<string>('NSE:NIFTY AUTO');
  const [search, setSearch] = useState<string>('');

  const cfgQuery = useQuery<SectorRsConfigResponse>({
    queryKey: ['sector-rs-config', accountId],
    enabled: Boolean(accountId),
    queryFn: () => api.get<SectorRsConfigResponse>(`/api/v1/sector-rs/config?account_id=${encodeURIComponent(accountId)}`),
  });

  const searchQuery = useQuery<CatalogSearchResponse>({
    queryKey: ['sector-rs-catalog-search', accountId, search],
    enabled: Boolean(accountId && search.trim().length >= 2),
    queryFn: () =>
      api.get<CatalogSearchResponse>(
        `/api/v1/sector-rs/catalog-search?account_id=${encodeURIComponent(accountId)}&kind=stock&q=${encodeURIComponent(search.trim())}&limit=12`,
      ),
  });

  const current = draft ?? cfgQuery.data?.config;

  const saveMut = useMutation({
    mutationFn: (cfg: SectorRsConfig) =>
      api.put(`/api/v1/sector-rs/config?account_id=${encodeURIComponent(accountId)}`, cfg),
    onSuccess: () => {
      setDraft(null);
      void qc.invalidateQueries({ queryKey: ['sector-rs-config', accountId] });
      void qc.invalidateQueries({ queryKey: ['sector-rs-snapshot', accountId] });
    },
  });

  const updateField = <K extends keyof SectorRsConfig>(key: K, val: SectorRsConfig[K]) => {
    if (!current) return;
    setDraft({ ...current, [key]: val });
  };

  const toggleStockInSector = (symKey: string) => {
    if (!current) return;
    const prev = current.sector_members[activeSector] ?? [];
    const next = prev.includes(symKey) ? prev.filter((k) => k !== symKey) : [...prev, symKey];
    updateField('sector_members', { ...current.sector_members, [activeSector]: next });
  };

  return (
    <PanelCard>
      <PanelSectionHeading
        title="Sector RS — Nifty 30m Relative Strength & LTP Proximity"
        description="Configure 30-minute Nifty anchor thresholds, Top-3 sector sorting, Effective R:R floor, and dynamic broker-catalog stock assignments per sector index."
      />
      {!accountId ? (
        <ConfigNote>Connect a live Zerodha Kite account to configure dynamic broker catalog sector memberships.</ConfigNote>
      ) : !current ? (
        <ConfigNote>Loading Sector RS settings…</ConfigNote>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 8 }}>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Bull CLV min</span>
              <input type="number" step="0.05" min="0.5" max="0.95" value={current.clv_bull}
                onChange={(e) => updateField('clv_bull', Number(e.target.value))} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Bear CLV max</span>
              <input type="number" step="0.05" min="0.05" max="0.5" value={current.clv_bear}
                onChange={(e) => updateField('clv_bear', Number(e.target.value))} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Top Sectors</span>
              <input type="number" min="1" max="6" value={current.top_sectors}
                onChange={(e) => updateField('top_sectors', Number(e.target.value))} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Stocks / Sector</span>
              <input type="number" min="1" max="8" value={current.per_sector_stocks}
                onChange={(e) => updateField('per_sector_stocks', Number(e.target.value))} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Min Eff. R:R</span>
              <input type="number" step="0.1" min="1" max="5" value={current.min_effective_rr}
                onChange={(e) => updateField('min_effective_rr', Number(e.target.value))} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span>Max Stop %</span>
              <input type="number" step="0.1" min="0.3" max="5" value={current.max_stop_pct}
                onChange={(e) => updateField('max_stop_pct', Number(e.target.value))} />
            </label>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
              <span style={{ fontSize: 11, fontWeight: 700 }}>Sector Basket Assignment:</span>
              <select value={activeSector} onChange={(e) => setActiveSector(e.target.value)} aria-label="Target sector index">
                {current.sector_keys.map((sk) => (
                  <option key={sk} value={sk}>{sk}</option>
                ))}
              </select>
              <input
                type="search"
                placeholder="Search NSE catalog stock (e.g. M&M, INFY)…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                style={{ flex: 1, minWidth: 180 }}
              />
            </div>

            {searchQuery.data?.items && searchQuery.data.items.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {searchQuery.data.items.map((item) => {
                  const active = (current.sector_members[activeSector] ?? []).includes(item.key);
                  return (
                    <button
                      key={item.key}
                      type="button"
                      onClick={() => toggleStockInSector(item.key)}
                      style={{ fontSize: 11, padding: '3px 8px' }}
                    >
                      {active ? `✓ ${item.symbol}` : `+ ${item.symbol}`}
                    </button>
                  );
                })}
              </div>
            )}

            <div style={{ fontSize: 11, opacity: 0.85 }}>
              Assigned to {activeSector}: {(current.sector_members[activeSector] ?? []).join(', ') || 'None (uses imported classification if available)'}
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <button type="button" onClick={() => saveMut.mutate(current)} disabled={saveMut.isPending}>
              {saveMut.isPending ? 'Saving…' : 'Save Sector RS Settings'}
            </button>
            {saveMut.isError && <span style={{ color: 'var(--k-red)', fontSize: 11 }}>{String(saveMut.error)}</span>}
          </div>
        </div>
      )}
      <ConfigNote>
        Read-only evaluation and manual order ticket confirmation only. Never auto-executes or falls back silently to static stock lists.
      </ConfigNote>
    </PanelCard>
  );
}
