import { formatInstrument } from '../../../lib/instrument';
import { priceRulesEntryReason, priceRulesNeedsLogin } from '../priceRulesStatus';
import { useSavedSelection } from '../../../hooks/useSavedSelection';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../../utils/api';
import { useIsSimulation } from '../../../store/useViewStore';
import { openSettingsSection } from '../config/registry';
import type { Snapshot } from '../PriceRulesPanel';

/** Unified edge-to-edge Price Rules feed matching Sterling's compact signal row layout. */
export function PriceRulesBoard() {
  const simulation = useIsSimulation();
  const [search, setSearch] = useSavedSelection<string>('price_rules.search', '');
  const [history, setHistory] = useSavedSelection<boolean>('price_rules.history', false);
  const query = useQuery({
    queryKey: ['price-rules'],
    queryFn: () => api.get<Snapshot>('/api/v1/price-rules'),
    refetchInterval: 3000,
    enabled: !simulation,
  });
  const terminal = new Set(['CLOSED', 'CANCELLED', 'REFUSED', 'EXPIRED']);
  const rows = (query.data?.rules || []).filter(
    (r) => (history || !terminal.has(r.state)) && `${r.symbol} ${r.watch} ${r.state}`.toLowerCase().includes(search.toLowerCase()),
  );

  return (
    <section
      className="price-rules-board"
      aria-label="Price Rules signals"
      style={{ padding: '6px 4px 16px', display: 'flex', flexDirection: 'column', gap: 10, boxSizing: 'border-box' }}
    >
      <div className="price-rules-board-toolbar" style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
        <input
          aria-label="Search Price Rules signals"
          placeholder="Search contract or state"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          style={{ flex: '1 1 160px', minWidth: 0, height: 32, borderRadius: 999, padding: '0 12px' }}
        />
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 11.5, whiteSpace: 'nowrap' }}>
          <input type="checkbox" checked={history} onChange={(e) => setHistory(e.target.checked)} /> History
        </label>
        <button type="button" onClick={() => openSettingsSection('priceRules')} style={{ height: 32, borderRadius: 999, padding: '0 12px', fontSize: 11.5 }}>
          Manage rules ↗
        </button>
      </div>

      {simulation ? (
        <div style={{ padding: '20px 14px', textAlign: 'center', border: '1px solid var(--k-border, rgba(15,23,42,.1))', borderRadius: 12 }}>
          <p role="status" style={{ margin: 0, fontSize: 12 }}>Price Rules signals use the Live broker account. Switch to Live to view them.</p>
        </div>
      ) : query.isLoading ? (
        <p role="status" style={{ margin: 0, fontSize: 12, opacity: 0.7 }}>Loading Price Rules signals…</p>
      ) : query.isError ? (
        <div role="alert" style={{ padding: '14px', border: '1px solid rgba(185,28,28,0.22)', borderRadius: 12, fontSize: 12 }}>
          Could not load signals: {(query.error as Error).message}{' '}
          <button type="button" className="sterling-retry-button" onClick={() => query.refetch()}>Retry</button>
        </div>
      ) : (
        <>
          {query.data && !query.data.entry_allowed && (
            <p role="status" style={{ margin: 0, padding: '8px 12px', borderRadius: 10, background: 'rgba(245,158,11,0.1)', color: '#92400e', fontSize: 11.5 }}>
              New entries: {priceRulesEntryReason(query.data.entry_blocker).replace(/\.+$/, '')}. Existing plans and protection remain visible.{' '}
              <button type="button" onClick={() => openSettingsSection(priceRulesNeedsLogin(query.data?.entry_blocker) ? 'account' : 'mode')}>
                {priceRulesNeedsLogin(query.data?.entry_blocker) ? 'Reconnect Kite ↗' : 'Trading Config ↗'}
              </button>
            </p>
          )}

          {!rows.length ? (
            <div className="price-rules-empty" style={{ padding: '22px 14px', textAlign: 'center', border: '1px solid var(--k-border, rgba(15,23,42,.1))', borderRadius: 12 }}>
              <h3 style={{ margin: '0 0 4px', fontSize: 13.5 }}>
                {search ? 'No matching signals' : 'No Price Rules signals yet'}
              </h3>
              <p style={{ margin: '0 0 10px', fontSize: 11.5, opacity: 0.72 }}>
                {search
                  ? 'Try another contract or include history.'
                  : 'Create an exact option plan, then arm it. Its trigger, entry, stop, target and state will appear here.'}
              </p>
              {!search && (
                <button type="button" onClick={() => openSettingsSection('priceRules')}>
                  Create entry plan
                </button>
              )}
            </div>
          ) : (
            <div
              className="price-rule-signal-list"
              style={{ borderTop: '1px solid var(--k-border, rgba(15,23,42,.1))', borderBottom: '1px solid var(--k-border, rgba(15,23,42,.1))', background: 'var(--k-bg, #fff)' }}
            >
              {rows.map((r, idx) => {
                const remaining = r.filled - Object.values(r.exits || {}).reduce((n, e) => n + e.filled, 0);
                const isActive = !terminal.has(r.state);
                return (
                  <details
                    key={r.id}
                    open={isActive}
                    className="price-rule-signal"
                    data-state={r.state}
                    style={{
                      borderTop: idx === 0 ? 0 : '1px solid var(--k-border, rgba(15,23,42,.08))',
                      padding: '10px 12px',
                    }}
                  >
                    <summary data-pull-surface="true" style={{ cursor: 'pointer', listStyle: 'none', display: 'flex', flexDirection: 'column', gap: 4 }}>
                      <header style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 10 }}>
                        <strong style={{ fontSize: 13.5, letterSpacing: '-0.015em' }}>{formatInstrument(r.symbol)}</strong>
                        <span style={{ fontSize: 9.5, fontWeight: 700, letterSpacing: '0.04em', textTransform: 'uppercase', color: isActive ? '#0369a1' : 'var(--k-dim, #64748b)' }}>
                          {r.state.replaceAll('_', ' ')}
                        </span>
                      </header>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, fontSize: 11, color: 'var(--k-dim, #64748b)' }}>
                        <span>{r.comparison === 'MANUAL' ? 'Manual entry after arming' : `${r.watch} ${r.comparison} ${r.level}`}</span>
                        <span style={{ fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>
                          In {r.entry_price ?? '—'}
                        </span>
                      </div>
                    </summary>

                    {/* Strategy-specific rule/protection details inside drawer */}
                    <div style={{ marginTop: 8, paddingTop: 8, borderTop: '1px dashed var(--k-border, rgba(15,23,42,.12))', display: 'flex', flexDirection: 'column', gap: 8 }}>
                      <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: '6px 10px', fontSize: 11.5, fontVariantNumeric: 'tabular-nums' }}>
                        <div><dt style={{ fontSize: 9.5, textTransform: 'uppercase', opacity: 0.65 }}>Entry</dt><dd style={{ margin: '1px 0 0', fontWeight: 600 }}>{r.entry_price ?? '—'}</dd></div>
                        <div><dt style={{ fontSize: 9.5, textTransform: 'uppercase', opacity: 0.65 }}>Stop</dt><dd style={{ margin: '1px 0 0', fontWeight: 600 }}>{r.stop ?? 'Set from fill'}</dd></div>
                        <div><dt style={{ fontSize: 9.5, textTransform: 'uppercase', opacity: 0.65 }}>Target</dt><dd style={{ margin: '1px 0 0', fontWeight: 600 }}>{r.target || 'Off'}</dd></div>
                        <div><dt style={{ fontSize: 9.5, textTransform: 'uppercase', opacity: 0.65 }}>Req / Filled</dt><dd style={{ margin: '1px 0 0', fontWeight: 600 }}>{r.quantity} / {r.filled}</dd></div>
                        <div><dt style={{ fontSize: 9.5, textTransform: 'uppercase', opacity: 0.65 }}>Remaining</dt><dd style={{ margin: '1px 0 0', fontWeight: 600 }}>{remaining}</dd></div>
                        <div>
                          <dt style={{ fontSize: 9.5, textTransform: 'uppercase', opacity: 0.65 }}>Protection</dt>
                          <dd style={{ margin: '1px 0 0', fontWeight: 600 }}>
                            {r.protection_pending ? 'Pending verification' : r.gtt_id ? `GTT · ${r.gtt_qty} units` : remaining > 0 ? 'Not confirmed' : 'No open holding'}
                          </dd>
                        </div>
                      </dl>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                        <small style={{ fontSize: 10, opacity: 0.65 }}>{r.exchange} · Account {r.account_id} · Rev {r.revision}</small>
                        <button type="button" onClick={() => openSettingsSection('priceRules')} style={{ fontSize: 11, padding: '4px 10px', borderRadius: 999 }}>
                          Review / manage plan
                        </button>
                      </div>
                      {r.error && <p role="alert" style={{ margin: 0, fontSize: 11.5 }}>{r.error}</p>}
                    </div>
                  </details>
                );
              })}
            </div>
          )}
        </>
      )}
    </section>
  );
}
