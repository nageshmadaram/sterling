import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../../utils/api';
import { useKiteStatus } from '../../../hooks/useKite';
import {
  PanelCard,
  PanelSectionHeading,
  ConfigNote,
  SettingsDraftBar,
} from '../config/ConfigPrimitives';
import type {
  SectorRsCatalogSearchResponse,
  SectorRsConfig,
  SectorRsConfigResponse,
  SectorRsIndexOption,
} from './sectorRsTypes';

const DEFAULT_CORE_INDICES = [
  'NSE:NIFTY BANK',
  'NSE:NIFTY IT',
  'NSE:NIFTY PHARMA',
  'NSE:NIFTY AUTO',
  'NSE:NIFTY FIN SERVICE',
  'NSE:NIFTY REALTY',
];

const NON_EQUITY_INDEX_RE = /\b(?:BHARATBOND|G-SEC|GSEC|TBILL|SDL|GS\s*\d|LIQUID|BHARAT\s*22)\b/i;

function displayIndexLabel(key: string, idx?: SectorRsIndexOption): string {
  if (idx?.symbol) return idx.symbol;
  return key.includes(':') ? key.split(':', 2)[1] : key;
}

function isEquityIndex(idx: SectorRsIndexOption): boolean {
  const hay = `${idx.key} ${idx.symbol} ${idx.name}`;
  if (NON_EQUITY_INDEX_RE.test(hay)) return false;
  return hay.toUpperCase().includes('NIFTY') || hay.toUpperCase().includes('SENSEX') || (idx.resolved_count ?? 0) > 0;
}

export function SectorRsSettingsPanel() {
  const qc = useQueryClient();
  const kite = useKiteStatus();
  const accountId = kite.data?.connected && kite.data?.account_id ? kite.data.account_id : '';
  const [draft, setDraft] = useState<SectorRsConfig | null>(null);
  const [indexQuery, setIndexQuery] = useState('');
  const [indexFilter, setIndexFilter] = useState<'equity' | 'active' | 'all'>('equity');
  const [activeSector, setActiveSector] = useState<string>('');
  const [stockSearch, setStockSearch] = useState('');
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const cfgQuery = useQuery<SectorRsConfigResponse>({
    queryKey: ['sector-rs-config', accountId],
    enabled: Boolean(accountId),
    queryFn: () =>
      api.get<SectorRsConfigResponse>(`/api/v1/sector-rs/config?account_id=${encodeURIComponent(accountId)}`),
  });

  const searchQuery = useQuery<SectorRsCatalogSearchResponse>({
    queryKey: ['sector-rs-catalog-search', accountId, stockSearch],
    enabled: Boolean(accountId && stockSearch.trim().length >= 2),
    queryFn: () =>
      api.get<SectorRsCatalogSearchResponse>(
        `/api/v1/sector-rs/catalog-search?account_id=${encodeURIComponent(accountId)}&kind=stock&q=${encodeURIComponent(stockSearch.trim())}&limit=16`,
      ),
  });

  const current = draft ?? cfgQuery.data?.config;
  const availableIndices = cfgQuery.data?.available_indices ?? [];
  const clsSummary = cfgQuery.data?.classification_summary;
  const isDirty = draft !== null;

  const indexByKey = useMemo(() => {
    const map = new Map<string, SectorRsIndexOption>();
    for (const row of availableIndices) map.set(row.key, row);
    return map;
  }, [availableIndices]);

  const effectiveOverrideSector = useMemo(() => {
    if (!current) return '';
    if (activeSector && current.sector_keys.includes(activeSector)) return activeSector;
    return current.sector_keys[0] ?? '';
  }, [activeSector, current]);

  const hasMembers = (idx: SectorRsIndexOption): boolean => {
    const manualCount = current?.sector_members[idx.key]?.length ?? 0;
    return (idx.resolved_count ?? 0) > 0 || manualCount > 0;
  };

  const equityCount = useMemo(
    () =>
      availableIndices.filter((idx) => {
        const manualCount = current?.sector_members[idx.key]?.length ?? 0;
        const enabled = current?.sector_keys.includes(idx.key) ?? false;
        return (isEquityIndex(idx) && ((idx.resolved_count ?? 0) > 0 || manualCount > 0)) || enabled;
      }).length,
    [availableIndices, current],
  );

  const populatedCount = useMemo(
    () =>
      availableIndices.filter((idx) => {
        const manualCount = current?.sector_members[idx.key]?.length ?? 0;
        const enabled = current?.sector_keys.includes(idx.key) ?? false;
        return (idx.resolved_count ?? 0) > 0 || manualCount > 0 || enabled;
      }).length,
    [availableIndices, current],
  );

  const filteredIndices = useMemo(() => {
    if (!current) return [];
    const activeSet = new Set(current.sector_keys);
    const needle = indexQuery.trim().toLowerCase();
    return availableIndices.filter((idx) => {
      const enabled = activeSet.has(idx.key);
      if (!enabled && !hasMembers(idx)) return false;
      if (indexFilter === 'active' && !enabled) return false;
      if (indexFilter === 'equity' && !needle && !enabled && !isEquityIndex(idx)) return false;
      if (!needle) return true;
      return `${idx.key} ${idx.symbol} ${idx.name}`.toLowerCase().includes(needle);
    });
  }, [availableIndices, current, indexFilter, indexQuery]);

  const MAX_VISIBLE_ROWS = 12;
  const visibleIndices = useMemo(
    () => (indexQuery.trim() || indexFilter === 'active' ? filteredIndices.slice(0, 30) : filteredIndices.slice(0, MAX_VISIBLE_ROWS)),
    [filteredIndices, indexFilter, indexQuery],
  );

  const saveMut = useMutation({
    mutationFn: (cfg: SectorRsConfig) =>
      api.put(`/api/v1/sector-rs/config?account_id=${encodeURIComponent(accountId)}`, cfg),
    onSuccess: () => {
      setDraft(null);
      setSavedNotice('Saved. Refresh Sector RS to rescan with updated rules.');
      void qc.invalidateQueries({ queryKey: ['sector-rs-config', accountId] });
      void qc.invalidateQueries({ queryKey: ['sector-rs-signals', accountId] });
      void qc.invalidateQueries({ queryKey: ['sector-rs-snapshot', accountId] });
    },
    onError: () => setSavedNotice(null),
  });

  const updateField = <K extends keyof SectorRsConfig>(key: K, val: SectorRsConfig[K]) => {
    if (!current) return;
    setSavedNotice(null);
    setDraft({ ...current, [key]: val });
  };

  const toggleIndex = (key: string) => {
    if (!current) return;
    const exists = current.sector_keys.includes(key);
    if (exists && current.sector_keys.length <= 1) return;
    if (!exists && current.sector_keys.length >= 20) return;
    const next = exists
      ? current.sector_keys.filter((k) => k !== key)
      : [...current.sector_keys, key];
    updateField('sector_keys', next);
    if (!exists) setActiveSector(key);
  };

  const resetCoreIndices = () => {
    if (!current) return;
    const valid = DEFAULT_CORE_INDICES.filter((k) => indexByKey.has(k));
    if (valid.length > 0) updateField('sector_keys', valid);
  };

  const toggleStockOverride = (symKey: string) => {
    if (!current || !effectiveOverrideSector) return;
    const prev = current.sector_members[effectiveOverrideSector] ?? [];
    const next = prev.includes(symKey) ? prev.filter((k) => k !== symKey) : [...prev, symKey];
    const nextMap = { ...current.sector_members };
    if (next.length > 0) {
      nextMap[effectiveOverrideSector] = next;
    } else {
      delete nextMap[effectiveOverrideSector];
    }
    updateField('sector_members', nextMap);
  };

  const clearOverride = (sectorKey: string) => {
    if (!current || !sectorKey) return;
    const nextMap = { ...current.sector_members };
    delete nextMap[sectorKey];
    updateField('sector_members', nextMap);
  };

  const overrideIndexMeta = effectiveOverrideSector ? indexByKey.get(effectiveOverrideSector) : undefined;
  const overrideList = effectiveOverrideSector ? current?.sector_members[effectiveOverrideSector] ?? [] : [];
  const totalImported = clsSummary?.total_rows ?? 0;

  return (
    <PanelCard>
      <PanelSectionHeading
        title="Sector RS"
        description="Configure the 30-minute Nifty anchor, choose which live NSE indices to rank, tune risk thresholds, and optionally override stock lists."
      />

      {!accountId ? (
        <ConfigNote>Connect a live Zerodha Kite account to load broker catalog indices and configure Sector RS.</ConfigNote>
      ) : cfgQuery.isLoading || !current ? (
        <ConfigNote>Loading Sector RS settings and live NSE indices…</ConfigNote>
      ) : (
        <div className="srs-cfg">
          {/* 1. Anchor & Regime */}
          <section className="srs-cfg-card">
            <div className="srs-cfg-head">
              <div>
                <h4 className="srs-cfg-title">30m Anchor &amp; Regime</h4>
                <p className="srs-cfg-sub">Waits for 09:45 IST close before ranking sectors.</p>
              </div>
            </div>
            <label className="srs-cfg-field srs-cfg-field--full">
              <span>Benchmark anchor index</span>
              <select
                value={current.anchor_index}
                onChange={(e) => updateField('anchor_index', e.target.value)}
              >
                {availableIndices.map((idx) => (
                  <option key={idx.key} value={idx.key}>
                    {idx.symbol} — {idx.key}
                  </option>
                ))}
                {!indexByKey.has(current.anchor_index) && (
                  <option value={current.anchor_index}>{current.anchor_index}</option>
                )}
              </select>
            </label>
            <div className="srs-cfg-grid3">
              <label className="srs-cfg-field">
                <span>Bull CLV min</span>
                <input
                  type="number"
                  step="0.05"
                  min="0.5"
                  max="0.95"
                  value={current.clv_bull}
                  onChange={(e) => updateField('clv_bull', Number(e.target.value))}
                />
              </label>
              <label className="srs-cfg-field">
                <span>Bear CLV max</span>
                <input
                  type="number"
                  step="0.05"
                  min="0.05"
                  max="0.5"
                  value={current.clv_bear}
                  onChange={(e) => updateField('clv_bear', Number(e.target.value))}
                />
              </label>
              <label className="srs-cfg-field">
                <span>Min body ratio</span>
                <input
                  type="number"
                  step="0.05"
                  min="0.15"
                  max="0.9"
                  value={current.min_body_ratio}
                  onChange={(e) => updateField('min_body_ratio', Number(e.target.value))}
                />
              </label>
            </div>
          </section>

          {/* 2. Selection, Risk & Consolidation (balanced 3×2 grid) */}
          <section className="srs-cfg-card">
            <div className="srs-cfg-head">
              <div>
                <h4 className="srs-cfg-title">Selection, Risk &amp; Consolidation</h4>
                <p className="srs-cfg-sub">How many sectors, stocks, and final picks qualify each session.</p>
              </div>
            </div>
            <div className="srs-cfg-grid3">
              <label className="srs-cfg-field">
                <span>Top sectors picked</span>
                <input
                  type="number"
                  min="1"
                  max="10"
                  value={current.top_sectors}
                  onChange={(e) => updateField('top_sectors', Number(e.target.value))}
                />
              </label>
              <label className="srs-cfg-field">
                <span>Stocks / sector</span>
                <input
                  type="number"
                  min="1"
                  max="8"
                  value={current.per_sector_stocks}
                  onChange={(e) => updateField('per_sector_stocks', Number(e.target.value))}
                />
              </label>
              <label className="srs-cfg-field">
                <span>Max concurrent picks</span>
                <input
                  type="number"
                  min="1"
                  max="3"
                  value={current.max_concurrent_picks}
                  onChange={(e) => updateField('max_concurrent_picks', Number(e.target.value))}
                />
              </label>
              <label className="srs-cfg-field">
                <span>Min effective R:R</span>
                <input
                  type="number"
                  step="0.1"
                  min="1"
                  max="5"
                  value={current.min_effective_rr}
                  onChange={(e) => updateField('min_effective_rr', Number(e.target.value))}
                />
              </label>
              <label className="srs-cfg-field">
                <span>Max stop %</span>
                <input
                  type="number"
                  step="0.1"
                  min="0.3"
                  max="5"
                  value={current.max_stop_pct}
                  onChange={(e) => updateField('max_stop_pct', Number(e.target.value))}
                />
              </label>
              <label className="srs-cfg-field">
                <span>Max exhaustion %</span>
                <input
                  type="number"
                  step="0.5"
                  min="1"
                  max="15"
                  value={current.max_exhaustion_pct}
                  onChange={(e) => updateField('max_exhaustion_pct', Number(e.target.value))}
                />
              </label>
            </div>
            <label className="srs-cfg-toggle">
              <input
                type="checkbox"
                checked={current.allow_overlap_bank_fin}
                onChange={(e) => updateField('allow_overlap_bank_fin', e.target.checked)}
              />
              <span>Allow simultaneous Bank Nifty and Financial Services picks</span>
            </label>
          </section>

          {/* 3. Ranked Indices Manager */}
          <section className="srs-cfg-card">
            <div className="srs-cfg-head">
              <div>
                <h4 className="srs-cfg-title">Ranked Indices ({current.sector_keys.length} / 20 active)</h4>
                <p className="srs-cfg-sub">Add or remove any live NSE index from your broker catalog.</p>
              </div>
              <button
                type="button"
                className="srs-cfg-link"
                onClick={resetCoreIndices}
              >
                Reset default 6
              </button>
            </div>

            <div className="srs-cfg-chips" aria-label="Active ranked indices">
              {current.sector_keys.map((sk) => {
                const meta = indexByKey.get(sk);
                const count = meta?.resolved_count ?? 0;
                const manualCount = current.sector_members[sk]?.length ?? 0;
                const label = displayIndexLabel(sk, meta);
                return (
                  <span key={sk} className="srs-cfg-chip">
                    <span className="srs-cfg-chip-label">{label}</span>
                    <span className="srs-cfg-chip-num">
                      {manualCount > 0 ? `${manualCount}★` : count}
                    </span>
                    <button
                      type="button"
                      className="srs-cfg-chip-x"
                      aria-label={`Remove ${label}`}
                      disabled={current.sector_keys.length <= 1}
                      onClick={() => toggleIndex(sk)}
                    >
                      ×
                    </button>
                  </span>
                );
              })}
            </div>

            <div className="srs-cfg-toolbar">
              <input
                type="search"
                className="srs-cfg-search"
                placeholder={`Search ${populatedCount} indices with stocks (METAL, FMCG, ENERGY)…`}
                value={indexQuery}
                onChange={(e) => setIndexQuery(e.target.value)}
                aria-label="Search NSE indices"
              />
              <div className="srs-cfg-seg" role="group" aria-label="Filter indices">
                <button
                  type="button"
                  className="srs-cfg-seg-btn"
                  aria-pressed={indexFilter === 'equity'}
                  onClick={() => setIndexFilter('equity')}
                >
                  Equity ({equityCount})
                </button>
                <button
                  type="button"
                  className="srs-cfg-seg-btn"
                  aria-pressed={indexFilter === 'active'}
                  onClick={() => setIndexFilter('active')}
                >
                  Active ({current.sector_keys.length})
                </button>
                <button
                  type="button"
                  className="srs-cfg-seg-btn"
                  aria-pressed={indexFilter === 'all'}
                  onClick={() => setIndexFilter('all')}
                >
                  All ({populatedCount})
                </button>
              </div>
            </div>

            <div className="srs-cfg-list" role="list" aria-label="Available broker NSE indices">
              {visibleIndices.length === 0 ? (
                <div className="srs-cfg-empty">No NSE indices match “{indexQuery}”.</div>
              ) : (
                <>
                  {visibleIndices.map((idx) => {
                    const enabled = current.sector_keys.includes(idx.key);
                    const manualCount = current.sector_members[idx.key]?.length ?? 0;
                    const resolvedCount = idx.resolved_count ?? 0;
                    const countText =
                      manualCount > 0
                        ? `${manualCount} custom`
                        : resolvedCount > 0
                          ? `${resolvedCount} auto`
                          : '0';
                    return (
                      <div
                        key={idx.key}
                        className={`srs-cfg-row ${enabled ? 'srs-cfg-row--on' : ''}`}
                        role="listitem"
                      >
                        <div className="srs-cfg-row-main">
                          <span className="srs-cfg-row-name">{idx.symbol}</span>
                          {current.anchor_index === idx.key && (
                            <span className="srs-cfg-tag">Anchor</span>
                          )}
                          <span className="srs-cfg-row-meta">{idx.key}</span>
                        </div>
                        <div className="srs-cfg-row-end">
                          <span className={`srs-cfg-count ${resolvedCount === 0 && manualCount === 0 ? 'srs-cfg-count--dim' : ''}`}>
                            {countText}
                          </span>
                          <button
                            type="button"
                            className={`srs-cfg-row-btn ${enabled ? 'srs-cfg-row-btn--on' : ''}`}
                            disabled={enabled ? current.sector_keys.length <= 1 : current.sector_keys.length >= 20}
                            onClick={() => toggleIndex(idx.key)}
                          >
                            {enabled ? 'Added' : 'Add'}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                  {filteredIndices.length > visibleIndices.length && (
                    <div className="srs-cfg-empty">
                      Showing {visibleIndices.length} of {filteredIndices.length} — type in search to find more indices.
                    </div>
                  )}
                </>
              )}
            </div>
          </section>

          {/* 4. Optional Custom Stock Overrides */}
          <section className="srs-cfg-card">
            <div className="srs-cfg-head">
              <div>
                <h4 className="srs-cfg-title">Custom Stock Overrides (Optional)</h4>
                <p className="srs-cfg-sub">
                  {totalImported > 0
                    ? `Using ${totalImported.toLocaleString('en-IN')} imported classification stocks automatically. Add stocks here only to override an index.`
                    : 'No imported classification found — assign stocks manually from the live Kite catalog.'}
                </p>
              </div>
              {effectiveOverrideSector && overrideList.length > 0 && (
                <button
                  type="button"
                  className="srs-cfg-link"
                  onClick={() => clearOverride(effectiveOverrideSector)}
                >
                  Clear override
                </button>
              )}
            </div>

            <div className="srs-cfg-toolbar">
              <select
                className="srs-cfg-select"
                value={effectiveOverrideSector}
                onChange={(e) => setActiveSector(e.target.value)}
                aria-label="Target sector index"
              >
                {current.sector_keys.map((sk) => {
                  const meta = indexByKey.get(sk);
                  const mc = current.sector_members[sk]?.length ?? 0;
                  const rc = meta?.resolved_count ?? 0;
                  return (
                    <option key={sk} value={sk}>
                      {displayIndexLabel(sk, meta)} ({mc > 0 ? `${mc} custom` : `${rc} auto`})
                    </option>
                  );
                })}
              </select>
              <input
                type="search"
                className="srs-cfg-search"
                placeholder="Search NSE stock to add/remove (e.g. M&M, INFY)…"
                value={stockSearch}
                onChange={(e) => setStockSearch(e.target.value)}
              />
            </div>

            {searchQuery.data?.items && searchQuery.data.items.length > 0 && (
              <div className="srs-cfg-chips">
                {searchQuery.data.items.map((item) => {
                  const active = overrideList.includes(item.key);
                  return (
                    <button
                      key={item.key}
                      type="button"
                      className={`srs-cfg-stock-btn ${active ? 'srs-cfg-stock-btn--on' : ''}`}
                      onClick={() => toggleStockOverride(item.key)}
                    >
                      {active ? `✓ ${item.symbol}` : `+ ${item.symbol}`}
                    </button>
                  );
                })}
              </div>
            )}

            {overrideList.length > 0 ? (
              <div className="srs-cfg-chips">
                {overrideList.map((sym) => (
                  <span key={sym} className="srs-cfg-chip">
                    <span className="srs-cfg-chip-label">{sym.split(':', 2)[1] ?? sym}</span>
                    <button
                      type="button"
                      className="srs-cfg-chip-x"
                      aria-label={`Remove ${sym}`}
                      onClick={() => toggleStockOverride(sym)}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            ) : (
              <div className="srs-cfg-override-note">
                {displayIndexLabel(effectiveOverrideSector, overrideIndexMeta)}:{' '}
                <strong>
                  {overrideIndexMeta?.resolved_count
                    ? `${overrideIndexMeta.resolved_count} stocks auto-mapped`
                    : 'no stocks yet'}
                </strong>
              </div>
            )}
          </section>

          {!isDirty && savedNotice && (
            <div className="srs-cfg-status srs-cfg-status--ok">{savedNotice}</div>
          )}
          {saveMut.isError && (
            <div className="srs-cfg-status srs-cfg-status--err">{String(saveMut.error)}</div>
          )}

          <SettingsDraftBar
            dirty={isDirty}
            saving={saveMut.isPending}
            onApply={() => saveMut.mutate(current)}
            onDiscard={() => setDraft(null)}
          />
        </div>
      )}

      <ConfigNote>
        Read-only evaluation and manual order ticket confirmation only. Never auto-executes or falls back silently to static stock lists.
      </ConfigNote>
    </PanelCard>
  );
}
