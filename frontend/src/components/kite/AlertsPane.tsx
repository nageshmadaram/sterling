import {useEditionStore} from '../../studio/editionStore';
import {useStellarTheme} from '../stellar/useStellarTheme';
import {StellarSummary, StellarToolbar, StellarQueryState} from '../stellar/StellarWorkspaceUI';
import {StellarEmpty, StellarSegmented} from '../stellar/StellarUI';
import React, { useState, useEffect } from 'react';
import { useKiteAlerts, useKiteAlertHistory } from '../../hooks/useKite';
import type { KiteAlert } from '../../types/kite';
import { CreateAlertModal } from './CreateAlertModal';
import { EditAlertModal } from './EditAlertModal';
import { Glyph } from '../../art/glyphs/Glyph';

const S: Record<string, React.CSSProperties> = {
  header: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '16px 16px', borderBottom: '1px solid var(--k-surface-hover)' },
  title: { fontSize: 16, color: 'var(--k-text)', fontWeight: 400 },
  actions: { display: 'flex', gap: 12, alignItems: 'center' },
  primaryBtn: { background: 'var(--k-blue-kite-fill)', color: 'var(--k-on-accent)', padding: '8px 16px', borderRadius: 3, border: 'none', cursor: 'pointer', fontSize: 13, fontWeight: 500, display: 'flex', alignItems: 'center', gap: 6 },
  searchInputWrapper: { position: 'relative', display: 'flex', alignItems: 'center' },
  searchInput: { border: '1px solid var(--k-border)', borderRadius: 3, padding: '8px 12px 8px 30px', fontSize: 13, color: 'var(--k-text)', outline: 'none', width: 200 },
  searchIcon: { position: 'absolute', left: 10, color: 'var(--k-dim)' },
  th: { textAlign: 'left', color: 'var(--k-dim)', fontSize: 12, fontWeight: 400, padding: '12px 16px', borderBottom: '1px solid var(--k-surface-hover)' },
  td: { padding: '12px 16px', fontSize: 13, color: 'var(--k-text)', borderBottom: '1px solid var(--k-surface-hover)', verticalAlign: 'top' },
  pill: { padding: '2px 6px', borderRadius: 3, fontSize: 10, fontWeight: 500, display: 'inline-block' },
};

function Pill({ type, children }: { type: 'disabled' | 'enabled' | 'simple' | 'ato'; children: React.ReactNode }) {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const label=studio&&typeof children==='string'&&['SIMPLE','ENABLED','DISABLED','UNKNOWN'].includes(children)?children[0]+children.slice(1).toLowerCase():children;
  const styles = {
    disabled: { color: 'var(--k-red-strong)', background: 'rgba(229, 57, 53, 0.1)' },
    enabled: { color: 'var(--k-green)', background: 'rgba(76, 175, 80, 0.1)' },
    simple: { color: 'var(--k-purple)', background: 'rgba(156, 39, 176, 0.1)' },
    ato: { color: 'var(--k-amber-2)', background: 'rgba(255, 152, 0, 0.1)' },
  };
  return <span data-alert-chip style={{ ...S.pill, ...styles[type] }}>{label}</span>;
}

function TriggeredCount({ uuid }: { uuid: string }) {
  const { data: history } = useKiteAlertHistory(uuid);
  return <>{history?.length ?? 0}</>;
}

export function AlertsPane() {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const stellar = useStellarTheme();
  const { data: allAlerts, error, refetch, isFetching } = useKiteAlerts(true);
  const [status, setStatus] = useState('all');
  const [query, setQuery] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [editingAlert, setEditingAlert] = useState<KiteAlert | null>(null);

  useEffect(() => {
    if (!editingAlert || !allAlerts) return;
    const current = allAlerts.find((a) => a.uuid === editingAlert.uuid);
    if (!current) {
      setEditingAlert(null);
    }
  }, [allAlerts, editingAlert]);

  const alerts = query.trim()
    ? allAlerts?.filter((a) => a.name?.toLowerCase().includes(query.trim().toLowerCase()))
    : allAlerts;

  if (stellar) {
    const shown = (alerts || []).filter(alert => status === 'all' || (alert.status || '').toLowerCase() === status);
    const enabledCount = allAlerts?.filter(alert => (alert.status || '').toLowerCase() === 'enabled').length;
    return <section className="st-alerts-ledger st-trading-ledger" aria-label="Price alerts">
      <StellarSummary label="Alert summary" items={[
        {label:'Price alerts',value:allAlerts == null || error ? '—' : allAlerts.length,detail:'Connected account'},
        {label:'Enabled',value:allAlerts == null || error ? '—' : enabledCount,detail:'Broker-reported status',tone:'positive'},
      ]}/>
      <StellarToolbar title="Alert rules" count={allAlerts == null || error ? '—' : allAlerts.length}>
        <input name="alert-search" type="search" className="st-search-field" aria-label="Search alerts" placeholder="Search alert names" value={query} onChange={event => setQuery(event.target.value)}/>
        <button type="button" className="st-button st-button-primary" onClick={() => setCreateOpen(true)}><Glyph name="plus" size={14}/>New alert</button>
      </StellarToolbar>
      <div className="st-ledger-filters"><StellarSegmented label="Alert status" value={status} onChange={setStatus} options={[{id:'all',label:'All'},{id:'enabled',label:'Enabled'},{id:'disabled',label:'Disabled'}]}/>{(!studio||query.trim()||status!=='all')&&<span>{shown.length} shown</span>}</div>
      <StellarQueryState label="Alerts" hasData={allAlerts != null} error={error} fetching={isFetching} retry={refetch}/>
      {allAlerts != null && (!error || allAlerts.length > 0) && <div className="st-ledger-scroll"><table className="st-ledger-table su-alert-table"><thead><tr><th scope="col">Name / condition</th><th scope="col">Status</th><th scope="col">Type</th><th scope="col">Triggered</th><th scope="col">Created</th></tr></thead><tbody>
        {!shown.length && <tr><td colSpan={5}><StellarEmpty icon="bell" title={query.trim() || status !== 'all' ? 'No matching alerts' : 'No price alerts'} detail={query.trim() || status !== 'all' ? 'Adjust the search or status filter to see other rules.' : 'Create a rule to track a price condition on an instrument.'} action={query.trim() || status !== 'all' ? <button type="button" className="st-button" onClick={() => {setQuery('');setStatus('all');}}>Clear filters</button> : undefined}/></td></tr>}
        {shown.map(alert => {
          const date = alert.created_at ? new Date(alert.created_at as string) : null;
          return <tr key={alert.uuid}><td data-label="Condition" data-field="name"><button type="button" className="st-text-action" onClick={() => setEditingAlert(alert)}>{alert.name}</button><small className="st-cell-detail">{[alert.lhs_tradingsymbol,studio&&alert.lhs_attribute==='LastTradedPrice'?'last price':alert.lhs_attribute,alert.operator,alert.rhs_constant].join(' ')}</small></td>
            <td data-label="Status"><Pill type={(alert.status || '').toLowerCase() === 'enabled' ? 'enabled' : 'disabled'}>{alert.status?.toUpperCase() || 'UNKNOWN'}</Pill></td>
            <td data-label="Type"><Pill type={(alert as any).alert_type === 'ato' ? 'ato' : 'simple'}>{(alert as any).alert_type === 'ato' ? 'ATO' : 'SIMPLE'}</Pill></td>
            <td data-label="Triggered">{expandedId === alert.uuid ? <TriggeredCount uuid={alert.uuid}/> : <button type="button" className="st-text-action" onClick={() => setExpandedId(alert.uuid)}>Show</button>}</td>
            <td data-label="Created">{date && Number.isFinite(date.getTime()) ? date.toISOString().split('T')[0] : '—'}</td></tr>;
        })}
      </tbody></table></div>}
      {createOpen && <CreateAlertModal onClose={() => setCreateOpen(false)}/>}{editingAlert && <EditAlertModal alert={editingAlert} onClose={() => setEditingAlert(null)}/>}
    </section>;
  }

  return (
    <div style={{ background: 'var(--k-bg)', height: '100%', padding: '24px 32px' }}>
      <div style={S.header}>
        <div style={S.title}>Alerts ({alerts?.length || 0})</div>
        <div style={S.actions}>
          <button style={S.primaryBtn} onClick={() => setCreateOpen(true)}>
            <Glyph name="plus" size={14} weight={2} />
            New alert
          </button>
          <div style={S.searchInputWrapper}>
            <Glyph name="search" style={S.searchIcon} size={14} weight={2} />
            <input style={S.searchInput} placeholder="Search" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
        </div>
      </div>
      
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead><tr>
          <th style={{ ...S.th, width: 40 }}><input type="checkbox" style={{ cursor: 'pointer' }} /></th>
          <th style={S.th}>Name</th>
          <th style={S.th}>Status</th>
          <th style={S.th}>Type</th>
          <th style={S.th}>Triggered</th>
          <th style={S.th}>Created on</th>
        </tr></thead>
        <tbody>
          {(!alerts || alerts.length === 0) && (
            <tr>
              <td colSpan={6} style={{ textAlign: 'center', padding: '60px 20px', color: 'var(--k-dim)', fontSize: 14 }}>
                No alerts found.
              </td>
            </tr>
          )}
          {alerts && alerts.map((a: KiteAlert) => {
            const enabled = (a.status || '').toLowerCase() === 'enabled';
            const cond = `${a.lhs_tradingsymbol ?? ''} ${a.lhs_attribute ?? ''} ${a.operator ?? ''} ${a.rhs_constant ?? ''}`.trim();
            const isAto = (a as any).alert_type === 'ato';
            
            return (
              <tr key={a.uuid} onClick={() => setEditingAlert(a)} style={{ transition: 'background 0.2s', cursor: 'pointer' }}>
                <td style={{ ...S.td, width: 40 }}><input type="checkbox" onClick={(e) => e.stopPropagation()} style={{ cursor: 'pointer' }} /></td>
                <td style={S.td}>
                  <div style={{ color: 'var(--k-text)', fontWeight: 400, marginBottom: 4 }}>{a.name}</div>
                  <div style={{ color: 'var(--k-dim)', fontSize: 11 }}>Last price of {cond}</div>
                </td>
                <td style={S.td}>
                  <Pill type={enabled ? 'enabled' : 'disabled'}>{a.status?.toUpperCase() || 'UNKNOWN'}</Pill>
                </td>
                <td style={S.td}>
                  <Pill type={isAto ? 'ato' : 'simple'}>{isAto ? 'ATO' : 'SIMPLE'}</Pill>
                </td>
                <td style={{ ...S.td, color: 'var(--k-blue-kite-fill)' }}>
                  {expandedId === a.uuid ? (
                    <TriggeredCount uuid={a.uuid} />
                  ) : (
                    <span onClick={(e) => { e.stopPropagation(); setExpandedId(a.uuid); }} style={{ cursor: 'pointer', textDecoration: 'underline' }}>Show</span>
                  )}
                </td>
                <td style={S.td}>{a.created_at ? new Date(a.created_at as string).toISOString().split('T')[0] : '—'}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {createOpen && <CreateAlertModal onClose={() => setCreateOpen(false)} />}
      {editingAlert && <EditAlertModal alert={editingAlert} onClose={() => setEditingAlert(null)} />}
    </div>
  );
}
