import React, { useMemo, useState } from 'react';
import {useEditionStore} from '../../../studio/editionStore';
import {StudioOverflow} from '../../../studio/StudioOverflow';
import { useQueryClient } from '@tanstack/react-query';
import { Glyph } from '../../../art/glyphs/Glyph';
import { useKiteStatus } from '../../../hooks/useKite';
import { resyncStepUpSignals, useStepUpSignals, type StepUpRow } from '../../../hooks/useStepUp';
import { useIsSimulation } from '../../../store/useViewStore';
import { openSettingsSection } from '../config/registry';
import { StepUpNextPane } from './StepUpNextPane';
import { StepUpHybridPane } from './StepUpHybridPane';
import './StepUpBoard.css';

interface Props {
  onOpenChart?: (symbol: string) => void;
}

const REASON_MESSAGES: Record<string, string> = {
  REAL_WORKSPACE_REQUIRED: 'StepUp reads your live Zerodha session. Switch to Broker book to view StepUp signals.',
  MARKET_DATA_ACCOUNT_REQUIRED: 'Connect an active Zerodha Kite account to load StepUp signals.',
  MARKET_DATA_LOGIN_REQUIRED: 'Zerodha Kite login required to stream real-time StepUp quotes and 1m candles.',
  BROKER_SESSION_EXPIRED_OR_UNKNOWN: 'Broker session expired or unverified. Reconnect Zerodha Kite to continue.',
  BROKER_MARKET_DATA_PERMISSION_REQUIRED: 'Zerodha refused market-data access. Check Kite API permissions.',
  BROKER_QUOTE_UNAVAILABLE: 'Unable to fetch batch Kite quotes cleanly right now. Retry shortly.',
  ACCOUNT_CHANGED: 'Active Kite account changed. Refreshing StepUp signals.',
};

function fmtPx(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—';
  return value.toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1');
}

function fmtPct(value: number | null | undefined): string {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '';
  return `(${value.toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1')}%)`;
}

function fmtLevel(label: string | null | undefined): string {
  if (!label) return '—';
  return label === 'open' ? 'Open' : label;
}

function ohlSameLabel(
  open: number | null | undefined,
  high: number | null | undefined,
  low: number | null | undefined,
): string | null {
  if (typeof open !== 'number' || !Number.isFinite(open)) return null;
  const oText = fmtPx(open);
  const sameHigh = typeof high === 'number' && Number.isFinite(high) && fmtPx(high) === oText;
  const sameLow = typeof low === 'number' && Number.isFinite(low) && fmtPx(low) === oText;
  if (sameHigh && sameLow) return 'O-H-L same';
  if (sameHigh) return 'O-H same';
  if (sameLow) return 'O-L same';
  return null;
}

function StepUpSideTable({
  title,
  countText,
  rows,
  emptyLabel,
  onOpenChart,
}: {
  title: string;
  countText: string;
  rows: StepUpRow[];
  emptyLabel: string;
  onOpenChart?: (symbol: string) => void;
}) {
  return (
    <div className="stepup-panel">
      <div className="stepup-panel-head">
        <span className="stepup-panel-title">{title}</span>
        <span className="stepup-panel-count">{countText}</span>
      </div>
      <div className="stepup-table-wrap">
        <table className="stepup-table" data-studio-records="stepup" aria-label={title}>
          <thead>
            <tr>
              <th scope="col">Indices</th>
              <th scope="col">Ltp</th>
              <th scope="col">signal</th>
              <th scope="col">Entry</th>
              <th scope="col">Exit</th>
              <th scope="col">stoploss</th>
              <th scope="col">OHL</th>
              <th scope="col">Last signal</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={8} className="stepup-empty">{emptyLabel}</td>
              </tr>
            ) : (
              rows.map((row) => {
                const cellCls = row.direction === 'SELL' ? 'stepup-cell-sell' : 'stepup-cell-buy';
                const moveCls = row.chg == null ? '' : row.chg > 0 ? 'stepup-pos' : row.chg < 0 ? 'stepup-neg' : '';
                const chartKey = `${row.exchange}:${row.tradingsymbol}`;
                const sameNote = ohlSameLabel(row.open, row.high, row.low);
                return (
                  <tr key={`${row.side_table}-${row.symbol}`}>
                    <td data-label="Instrument">
                      <button
                        type="button"
                        className="stepup-sym-btn"
                        title={`Open ${row.symbol} chart`}
                        onClick={() => onOpenChart?.(chartKey)}
                      >
                        {row.rank}.{row.symbol}
                      </button>
                      {!row.active && row.unavailable_reason && (
                        <span className="stepup-abstain" title={row.unavailable_reason}>ABSTAINED</span>
                      )}
                    </td>
                    <td data-label="LTP" className="stepup-num">
                      <strong className={moveCls}>{fmtPx(row.ltp)}</strong>
                      {row.settlement_observation && (
                        <span className="stepup-sub" title="Post-close broker observation; not a signal trigger">
                          Settlement: {fmtPx(row.settlement_observation.ltp)} · {row.settlement_observation.time}
                        </span>
                      )}
                      <span className={`stepup-sub ${moveCls}`}>
                        {fmtPx(row.chg)} {fmtPct(row.pct_chg)}
                      </span>
                    </td>
                    <td data-label="Signal" className={cellCls} title={row.signal_time_note ?? undefined}>
                      <strong>{row.direction ?? '—'}</strong>
                      <span className="stepup-sub">{row.signal_time ?? '—'}</span>
                    </td>
                    <td data-label="Entry" className={`${cellCls} stepup-num`}>
                      <strong>{fmtPx(row.entry)}</strong>
                      <span className="stepup-sub">({fmtLevel(row.entry_level)})</span>
                    </td>
                    <td data-label="Exit" className={`${cellCls} stepup-num`}>
                      <strong>{fmtPx(row.exit)}</strong>
                      <span className="stepup-sub">({fmtLevel(row.exit_level)})</span>
                    </td>
                    <td data-label="Stop" className="stepup-num">
                      <strong>{fmtPx(row.stoploss)}</strong>
                    </td>
                    <td data-label="OHLC" className="stepup-num">
                      <span>O:{fmtPx(row.open)}</span>
                      <span className="stepup-sub">H:{fmtPx(row.high)}</span>
                      <span className="stepup-sub">L:{fmtPx(row.low)}</span>
                      {sameNote && <span className="stepup-sub">{sameNote}</span>}
                    </td>
                    <td data-label="Last signal">{row.last_signal ?? '—'}</td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

/** Read-only StepUp V4 open-anchored ladder board matching ymad5new.php. */
export function StepUpBoard({ onOpenChart }: Props) {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const qc = useQueryClient();
  const isSim = useIsSimulation();
  const broker = useKiteStatus();
  const [version, setVersion] = useState<'classic' | 'next' | 'hybrid'>('classic');
  const query = useStepUpSignals(version !== 'next');
  const [search, setSearch] = useState('');
  const [sideFilter, setSideFilter] = useState<'ALL' | 'BUY' | 'SELL'>('ALL');
  const [phpTheme, setPhpTheme] = useState<boolean>(() => {
    try { return localStorage.getItem('sterling.stepup.phpTheme') === '1'; } catch { return false; }
  });
  const [resyncPending, setResyncPending] = useState(false);
  const [resyncError, setResyncError] = useState<string | null>(null);

  const togglePhpTheme = () => {
    setPhpTheme((prev) => {
      const next = !prev;
      try { localStorage.setItem('sterling.stepup.phpTheme', next ? '1' : '0'); } catch { /* ignore */ }
      return next;
    });
  };

  const data = query.data;
  const normalizedQuery = search.trim().toUpperCase();
  const { buyRows, sellRows, pendingRows } = useMemo(() => {
    const match = (r: StepUpRow) => !normalizedQuery || r.symbol.toUpperCase().includes(normalizedQuery);
    return {
      buyRows: (data?.buy_rows ?? []).filter(match),
      sellRows: (data?.sell_rows ?? []).filter(match),
      pendingRows: (data?.pending_rows ?? []).filter(match),
    };
  }, [data?.buy_rows, data?.sell_rows, data?.pending_rows, normalizedQuery]);

  const handleResync = async () => {
    setResyncPending(true);
    setResyncError(null);
    try {
      const accountId = (broker.data as { account_id?: string | null } | undefined)?.account_id ?? null;
      const fresh = await resyncStepUpSignals(accountId);
      if (fresh.reason || fresh.hydrate_error) {
        setResyncError(fresh.reason || fresh.hydrate_error || 'StepUp resync incomplete');
      }
      qc.setQueryData(['stepup-signals', accountId ?? 'active', isSim ? 'sim' : 'live'], fresh);
    } catch (error) {
      setResyncError(error instanceof Error ? error.message : 'StepUp resync failed');
    } finally {
      setResyncPending(false);
    }
  };

  const showBuy = sideFilter === 'ALL' || sideFilter === 'BUY';
  const showSell = sideFilter === 'ALL' || sideFilter === 'SELL';
  const brokerConnected = broker.isSuccess && broker.data?.connected === true;
  const blockerMessage = isSim
    ? REASON_MESSAGES.REAL_WORKSPACE_REQUIRED
    : !brokerConnected
      ? REASON_MESSAGES.MARKET_DATA_LOGIN_REQUIRED
      : data?.reason
        ? (REASON_MESSAGES[data.reason] ?? data.reason)
        : null;

  const secondaryControls=<>
          <button
            type="button"
            className="stepup-btn"
            aria-pressed={phpTheme}
            title="Switch between SterlingHQ theme and Classic PHP high-contrast colors"
            onClick={togglePhpTheme}
          >
            <Glyph name="contrast" size={12} />
            {phpTheme ? 'Classic PHP' : 'Sterling Theme'}
          </button>
          <button
            type="button"
            className="stepup-btn"
            disabled={!brokerConnected || isSim || resyncPending}
            title="Re-hydrate 09:15 IST 1m Kite candles and refresh quotes"
            onClick={() => { void handleResync(); }}
          >
            <Glyph name="refresh" size={12} />
            {resyncPending ? 'Syncing…' : 'Resync 09:15'}
          </button>
          <a
            href="/stepup-signals.html"
            className="stepup-btn"
            title="Open standalone StepUp HTML signal page in this tab (preserves session login)"
          >
            <Glyph name="external" size={12} />
            HTML View
          </a>
  </>;

  return (
    <section
      className="stepup-board"
      aria-label="StepUp ladder signals"
      data-php-theme={version==='classic' && phpTheme ? 'true' : 'false'}
    >
      {studio&&<label className="su-stepup-version"><span>Version</span><select aria-label="StepUp version" value={version} onChange={e=>setVersion(e.currentTarget.value as typeof version)}><option value="classic">StepUp PHP</option><option value="next">StepUp Next</option><option value="hybrid">PHP + Maddy-style exits</option></select></label>}
      <div className="stepup-version-tabs" role="tablist" aria-label="StepUp versions">
        <button type="button" role="tab" id="stepup-classic-tab" aria-selected={version === 'classic'}
          aria-controls="stepup-classic-panel" onClick={() => setVersion('classic')}>StepUp PHP</button>
        <button type="button" role="tab" id="stepup-next-tab" aria-selected={version === 'next'}
          aria-controls="stepup-next-panel" onClick={() => setVersion('next')}>StepUp Next <span className="stepup-new-tag">New</span></button>
        <button type="button" role="tab" id="stepup-hybrid-tab" aria-selected={version === 'hybrid'}
          aria-controls="stepup-hybrid-panel" onClick={() => setVersion('hybrid')}>PHP + Maddy-style exits</button>
      </div>
      {version === 'hybrid' ? (
        <div className="stepup-version-panel" id="stepup-hybrid-panel" role="tabpanel" aria-labelledby="stepup-hybrid-tab">
          <StepUpHybridPane data={data?.php_maddy_hybrid} blocker={blockerMessage} />
        </div>
      ) : version === 'next' ? (
        <div className="stepup-version-panel" id="stepup-next-panel" role="tabpanel" aria-labelledby="stepup-next-tab">
          <StepUpNextPane />
        </div>
      ) : (
      <div className="stepup-version-panel" id="stepup-classic-panel" role="tabpanel" aria-labelledby="stepup-classic-tab">
      <div className="stepup-toolbar">
        <div className="stepup-meta">
          <span>Updated: <strong>{data?.updated_time ?? '--:--:--'}</strong></span>
          <span>Session: <strong>{data?.session_date ?? '—'}</strong></span>
          <span>Hydrated: <strong>{data ? `${data.hydrated_count}/${data.total_count}` : '0/42'}</strong></span>
          {data?.provenance && (
            <span
              title={`Real Zerodha Kite feed · Open live ${data.provenance.live_open_symbols}/42 · Ticks replayed ${data.provenance.recorded_ticks_replayed + data.provenance.live_ticks_applied} · 1m backfill bars ${data.provenance.backfill_1m_bars}`}
            >
              Feed: <strong>{data.provenance.backfill_1m_bars > 0 ? '1m close proxy + observed quotes' : 'Coverage unverified'}</strong>
            </span>
          )}
          <span>Local PHP reconstruction · publisher parity unverified · regular-session signals only</span>
        </div>

        <div className="stepup-controls">
          <input
            type="search"
            name="stepup-symbol-search"
            className="stepup-input"
            placeholder={studio?'Symbol':'Filter symbol...'}
            aria-label="Filter StepUp symbols"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {studio&&<select className="su-stepup-side" aria-label="StepUp side" value={sideFilter} onChange={e=>setSideFilter(e.currentTarget.value as typeof sideFilter)}><option value="ALL">All ({(data?.buy_count??0)+(data?.sell_count??0)+(data?.pending_rows?.length??0)})</option><option value="BUY">Buy ({data?.buy_count??0})</option><option value="SELL">Sell ({data?.sell_count??0})</option></select>}
          <span className="su-stepup-side-buttons" style={{display:'contents'}}>
          <button
            type="button"
            className="stepup-btn"
            aria-pressed={sideFilter === 'ALL'}
            onClick={() => setSideFilter('ALL')}
          >
            All ({(data?.buy_count ?? 0) + (data?.sell_count ?? 0) + (data?.pending_rows?.length ?? 0)})
          </button>
          <button
            type="button"
            className="stepup-btn"
            aria-pressed={sideFilter === 'BUY'}
            onClick={() => setSideFilter('BUY')}
          >
            BUY ({data?.buy_count ?? 0})
          </button>
          <button
            type="button"
            className="stepup-btn"
            aria-pressed={sideFilter === 'SELL'}
            onClick={() => setSideFilter('SELL')}
          >
            SELL ({data?.sell_count ?? 0})
          </button>
          </span>
          {studio?<StudioOverflow label="StepUp actions">{secondaryControls}</StudioOverflow>:secondaryControls}
        </div>
      </div>

      {blockerMessage && (
        <div className="stepup-notice" role="status">
          <span>{blockerMessage}</span>
          {!isSim && !brokerConnected && (
            <button
              type="button"
              className="stepup-btn"
              style={{ marginLeft: 8 }}
              onClick={() => openSettingsSection('account')}
            >
              Reconnect Zerodha Kite
            </button>
          )}
        </div>
      )}

      {!blockerMessage && query.isError && (
        <div className="stepup-notice" role="alert">
          StepUp service is unavailable right now. Retry with Resync 09:15 after verifying backend health.
        </div>
      )}

      {resyncError && (
        <div className="stepup-notice" role="alert">Resync failed or incomplete: {resyncError}</div>
      )}
      {!blockerMessage && data?.hydrate_error && (
        <div className="stepup-notice" role="alert">Data incomplete: {data.hydrate_error}. Review pending symbols or resync.</div>
      )}
      {!blockerMessage && data?.hydrating && (
        <div className="stepup-notice" role="status">
          Hydrating 09:15 IST 1m Kite history ({data.hydrated_count}/{data.total_count})… Awaiting verified symbol observations.
        </div>
      )}

      <div className="stepup-scroll">
        <div className="stepup-dual" data-both={showBuy && showSell ? 'true' : 'false'}>
          {showBuy && (
            <StepUpSideTable
              title="NIFTY & WEIGHTAGE STOCKS"
              countText={`${buyRows.length} BUY`}
              rows={blockerMessage || query.isError || resyncError ? [] : buyRows}
              emptyLabel={query.isLoading ? 'Loading StepUp BUY signals…' : 'No BUY rows'}
              onOpenChart={onOpenChart}
            />
          )}
          {showSell && (
            <StepUpSideTable
              title="BANKNIFTY & WEIGHTAGE STOCKS"
              countText={`${sellRows.length} SELL`}
              rows={blockerMessage || query.isError || resyncError ? [] : sellRows}
              emptyLabel={query.isLoading ? 'Loading StepUp SELL signals…' : 'No SELL rows'}
              onOpenChart={onOpenChart}
            />
          )}
        </div>
        {pendingRows.length > 0 && (
          <div className="stepup-panel" aria-label="Pending and unavailable symbols">
            <div className="stepup-panel-head">
              <span className="stepup-panel-title">Pending / unavailable</span>
              <span className="stepup-panel-count">{pendingRows.length}</span>
            </div>
            <div className="stepup-table-wrap">
              <table className="stepup-table">
                <thead><tr><th scope="col">Symbol</th><th scope="col">Reason</th><th scope="col">Data source</th></tr></thead>
                <tbody>{pendingRows.map(row => (
                  <tr key={row.symbol}><td>{row.symbol}</td><td>{row.unavailable_reason ?? 'Awaiting history'}</td><td>{row.data_source ?? '—'}</td></tr>
                ))}</tbody>
              </table>
            </div>
          </div>
        )}
      </div>
      </div>
      )}
    </section>
  );
}
