import React from 'react';
import { useQueryClient } from '@tanstack/react-query';
import {
  DEFAULT_KITE_EXCHANGES,
  KITE_EXCHANGES,
  readKiteExchanges,
  writeKiteExchanges,
  type KiteExchange,
} from '../../utils/kiteExchanges';
import { notifyOrder } from '../../store/useKiteNotifications';
import {useKiteExchangeSelection} from '../../hooks/useKiteExchanges';

const ORANGE = 'var(--k-brand)';

export function KiteExchangeSettingsCard() {
  const queryClient = useQueryClient();
  const {exchanges:selected,sessionOnly}=useKiteExchangeSelection();

  const apply = (next: readonly string[]) => {
    const saved = writeKiteExchanges(next);
    void queryClient.invalidateQueries({ queryKey: ['kite-instruments'] });
    void queryClient.invalidateQueries({ queryKey: ['kite-engine-signals'] });
    void queryClient.invalidateQueries({ queryKey: ['kite-engine-open-positions'] });
    notifyOrder({context:'settings',
      kind: 'info',
      title: 'Exchange filters updated',
      message: `Active: ${saved.join(', ')}`,
    });
  };

  const toggle = (exchange: KiteExchange) => {
    const current=readKiteExchanges();
    const next = current.includes(exchange)
      ? current.filter((item) => item !== exchange)
      : [...current, exchange];
    apply(next.length ? next : DEFAULT_KITE_EXCHANGES);
  };

  const isDefault = selected.length === DEFAULT_KITE_EXCHANGES.length
    && DEFAULT_KITE_EXCHANGES.every((exchange) => selected.includes(exchange));
  const isAll = selected.length === KITE_EXCHANGES.length;

  const presetStyle = (active: boolean): React.CSSProperties => ({
    minHeight: 32,
    border: 'none',
    borderRadius: 6,
    background: active ? 'var(--k-bg)' : 'transparent',
    color: active ? 'var(--k-text)' : 'var(--k-ink-5)',
    boxShadow: active ? `inset 0 -2px ${ORANGE}, 0 1px 2px rgba(0,0,0,.08)` : 'none',
    padding: '0 13px',
    fontSize: 11,
    fontWeight: active ? 700 : 550,
    cursor: 'pointer',
    fontFamily: 'inherit',
  });

  return (
    <div role="group" aria-label="Exchange filters" style={{ background: 'var(--k-bg)', border: '1px solid var(--k-border)', borderRadius: 9, padding: 18, marginBottom: 16, boxShadow: '0 1px 2px rgba(0,0,0,.025)' }}>
      <div style={{ color: 'var(--k-ink-5)', fontSize: 10.5, letterSpacing: .75, marginBottom: 6, fontWeight: 750 }}>
        EXCHANGE FILTERS
      </div>
      <div style={{ color: 'var(--k-ink-5)', fontSize: 11.5, lineHeight: 1.5, marginBottom: 12 }}>
        Controls instruments shown in search, synced watchlists, ticker tiles and Sterling signals.
      </div>

      <div style={{ display: 'inline-flex', maxWidth: '100%', gap: 2, padding: 3, marginBottom: 14, border: '1px solid var(--k-border)', borderRadius: 8, background: 'var(--k-surface-warm)', flexWrap: 'wrap' }}>
        <button
          type="button"
          onClick={() => apply(DEFAULT_KITE_EXCHANGES)}
          aria-pressed={isDefault}
          style={presetStyle(isDefault)}
        >
          Core (NSE, NFO, BSE, BFO)
        </button>
        <button
          type="button"
          onClick={() => apply(KITE_EXCHANGES)}
          aria-pressed={isAll}
          style={presetStyle(isAll)}
        >
          All exchanges
        </button>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(110px, 1fr))', gap: 8 }}>
        {KITE_EXCHANGES.map((exchange) => {
          const active = selected.includes(exchange);
          return (
            <label
              key={exchange}
              style={{
                minHeight: 42, display: 'flex', alignItems: 'center', gap: 9, padding: '7px 10px',
                border: `1px solid ${active ? 'var(--k-border-brand)' : 'var(--k-border)'}`,
                background: active ? 'var(--k-surface-warm)' : 'var(--k-bg)',
                borderRadius: 7, cursor: 'pointer', color: 'var(--k-text)',
                fontSize: 12, fontWeight: active ? 700 : 500,
              }}
            >
              <input
                type="checkbox"
                checked={active}
                onChange={() => toggle(exchange)}
                style={{ accentColor: ORANGE, width: 14, height: 14 }}
              />
              {exchange}
            </label>
          );
        })}
      </div>

      {sessionOnly&&<div role="status" style={{color:'var(--k-text)',fontSize:12,lineHeight:1.6,marginTop:12}}>
        <p>Filters are active in this page. Saving could not be confirmed; reopening may restore the previous selection.</p>
        <button type="button" onClick={()=>apply(selected)} style={{...presetStyle(false),minHeight:44,border:'1px solid var(--k-border)'}}>Retry saving exchange filters</button>
      </div>}

      <div style={{ color: 'var(--k-dim)', fontSize: 10.5, lineHeight: 1.5, marginTop: 10 }}>
        Default: NSE, NFO, BSE, BFO. Currency exchanges and MCX are opt-in.
      </div>
    </div>
  );
}

export default KiteExchangeSettingsCard;
