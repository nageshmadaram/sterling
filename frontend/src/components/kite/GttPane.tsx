import {useStellarTheme} from '../stellar/useStellarTheme';
import {StellarToolbar, StellarQueryState} from '../stellar/StellarWorkspaceUI';
import {StellarEmpty} from '../stellar/StellarUI';
import React, { useState, useEffect } from 'react';
import { useKiteGtts } from '../../hooks/useKite';
import { InstrumentLabel } from './InstrumentLabel';
import { CreateGttModal } from './CreateGttModal';
import { GttOptionsModal } from './GttOptionsModal';
import { KITE_WEB_URL, LIVE_ONLY_IN_KITE, useIsLiveKiteAccount } from './liveAccount';

const S: Record<string, React.CSSProperties> = {
  emptyContainer: { display: 'flex', flexDirection: 'column', alignItems: 'center', marginTop: 100 },
  emptyTitle: { fontSize: 14, color: 'var(--k-dim)', marginBottom: 24, textAlign: 'center', lineHeight: '20px', maxWidth: 350 },
  primaryBtn: { background: 'var(--k-blue-kite-fill)', color: 'var(--k-on-accent)', padding: '10px 20px', borderRadius: 3, border: 'none', cursor: 'pointer', fontSize: 14, fontWeight: 500 },
  th: { textAlign: 'left', color: 'var(--k-dim)', fontSize: 12, fontWeight: 400, padding: '12px 16px', borderBottom: '1px solid var(--k-surface-hover)' },
  td: { padding: '12px 16px', fontSize: 13, color: 'var(--k-text)', borderBottom: '1px solid var(--k-surface-hover)' },
};

const GTT_STATUS_COLOR: Record<string, { fg: string; bg: string }> = {
  active: { fg: 'var(--k-green)', bg: 'rgba(76, 175, 80, 0.1)' },
  triggered: { fg: 'var(--k-blue-kite-fill)', bg: 'rgba(56, 126, 209, 0.1)' },
  expired: { fg: 'var(--k-dim)', bg: 'rgba(155, 155, 155, 0.1)' },
  cancelled: { fg: 'var(--k-red)', bg: 'rgba(223, 81, 76, 0.1)' },
  deleted: { fg: 'var(--k-red)', bg: 'rgba(223, 81, 76, 0.1)' },
  rejected: { fg: 'var(--k-red)', bg: 'rgba(223, 81, 76, 0.1)' },
};
function gttStatusStyle(status: string): React.CSSProperties {
  const c = GTT_STATUS_COLOR[(status || '').toLowerCase()] ?? { fg: 'var(--k-dim)', bg: 'rgba(155, 155, 155, 0.1)' };
  return { padding: '2px 6px', background: c.bg, color: c.fg, borderRadius: 3, fontSize: 11 };
}

const GTT_MODIFIABLE_STATUSES = new Set(['active']);

export function GttPane() {
  const stellar = useStellarTheme();
  const { data: gtts, error, refetch, isFetching } = useKiteGtts(true);
  const [createOpen, setCreateOpen] = useState(false);
  const [optionsGtt, setOptionsGtt] = useState<any | null>(null);
  const isLive = useIsLiveKiteAccount();

  useEffect(() => {
    if (!optionsGtt || !gtts) return;
    const current = gtts.find((g: any) => g.id === optionsGtt.id);
    if (!current || !GTT_MODIFIABLE_STATUSES.has((current.status || '').toLowerCase())) {
      setOptionsGtt(null);
    }
  }, [gtts, optionsGtt]);

  if (stellar) return <section className="st-gtt-ledger st-trading-ledger" aria-label="GTT triggers">
    <StellarToolbar title="Good till triggered" count={gtts == null || error ? '—' : gtts.length}>
      {!isLive && <button type="button" className="st-button" onClick={() => setCreateOpen(true)}>Create new GTT</button>}
    </StellarToolbar>
    {isLive && <p role="note" className="st-ledger-note">{LIVE_ONLY_IN_KITE} <a href={KITE_WEB_URL} target="_blank" rel="noreferrer">Open in Kite</a></p>}
    <StellarQueryState label="GTT triggers" hasData={gtts != null} error={error} fetching={isFetching} retry={refetch}/>
    {gtts != null && (gtts.length ? <div className="st-ledger-scroll"><table className="st-ledger-table su-gtt-table"><thead><tr><th scope="col">ID</th><th scope="col">Instrument</th><th scope="col">Type</th><th scope="col">Status</th><th scope="col"><span className="st-sr-only">Actions</span></th></tr></thead><tbody>{gtts.map((g: any) => <tr key={g.id}><td data-label="ID">{g.id}</td><td data-label="Instrument" data-field="name"><InstrumentLabel symbol={g.condition?.tradingsymbol ?? ''} fallback="—"/></td><td data-label="Type">{g.type}</td><td data-label="Status"><span className="st-product-badge" style={gttStatusStyle(g.status)}>{g.status}</span></td><td data-label="Actions" data-field="actions">{!isLive && <button type="button" className="st-text-action" onClick={() => setOptionsGtt(g)}>Options</button>}</td></tr>)}</tbody></table></div> : !error && <StellarEmpty icon="bell" title="No GTT triggers" detail="Broker-reported triggers will appear here. Live-account changes are managed in Kite."/>)}
    {createOpen && !isLive && <CreateGttModal onClose={() => setCreateOpen(false)}/>}{optionsGtt && !isLive && <GttOptionsModal gtt={optionsGtt} onClose={() => setOptionsGtt(null)}/>}
  </section>;

  return (
    <>
      {isLive && <div role="note" style={{ margin: '12px 16px', fontSize: 12, color: 'var(--k-dim)' }}>{LIVE_ONLY_IN_KITE} <a href={KITE_WEB_URL} target="_blank" rel="noreferrer">Open in Kite</a></div>}
      {(!gtts || gtts.length === 0) ? (
        <div style={S.emptyContainer}>
          <div style={{ marginBottom: 24 }}>
            <svg width="120" height="84" viewBox="0 0 120 70" fill="none">
              <circle cx="30" cy="30" r="20" fill="#f8f8f8" />
              <circle cx="30" cy="30" r="15" fill="var(--k-bg)" stroke="var(--k-border-strong)" strokeWidth="2" />
              <path d="M30 20v10l5 5" stroke="var(--k-border-strong)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
              <rect x="50" y="25" width="40" height="6" rx="2" fill="#ffb74d" />
              <rect x="40" y="35" width="50" height="6" rx="2" fill="#bbdefb" />
              <text x="50" y="55" fill="var(--k-blue-kite)" fontSize="22" fontWeight="bold" fontStyle="italic" letterSpacing="1">gtt</text>
              <circle cx="15" cy="45" r="2" fill="var(--k-blue-kite)" />
              <circle cx="20" cy="50" r="1.5" fill="var(--k-blue-kite)" />
              <circle cx="10" cy="50" r="1" fill="var(--k-blue-kite)" />
            </svg>
          </div>
          <div style={S.emptyTitle}>
            You have not created any triggers. <a href="#" style={{ color: 'var(--k-blue-kite-fill)', textDecoration: 'none' }}>Learn more</a> about setting automatic stoploss and target orders for your holdings.
          </div>
          {!isLive && <button style={S.primaryBtn} onClick={() => setCreateOpen(true)}>Create new GTT</button>}
        </div>
      ) : (
        <div style={{ padding: '0 16px' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead><tr>
              <th style={S.th}>ID</th><th style={S.th}>Symbol</th><th style={S.th}>Type</th><th style={S.th}>Status</th><th style={S.th} />
            </tr></thead>
            <tbody>
              {gtts.map((g: any) => (
                <tr key={g.id}>
                  <td style={S.td}>{g.id}</td>
                  <td style={S.td}><InstrumentLabel symbol={g.condition?.tradingsymbol ?? ''} fallback="—" /></td>
                  <td style={S.td}>{g.type}</td>
                  <td style={S.td}><span style={gttStatusStyle(g.status)}>{g.status}</span></td>
                  <td style={{ ...S.td, textAlign: 'right' }}>
                    {!isLive && <span style={{ cursor: 'pointer', color: 'var(--k-blue-kite-fill)', marginRight: 12 }} onClick={() => setOptionsGtt(g)}>Options</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {createOpen && !isLive && <CreateGttModal onClose={() => setCreateOpen(false)} />}
      {optionsGtt && !isLive && <GttOptionsModal gtt={optionsGtt} onClose={() => setOptionsGtt(null)} />}
    </>
  );
}
