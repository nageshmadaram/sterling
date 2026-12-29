import {useArcPageTitle} from '../../studio/arc/pageTitles';
import {useEditionStore} from '../../studio/editionStore';
import {BrokerRecordsState,brokerRecords} from '../../studio/arc/BrokerRecordsState';
import {useStellarTheme} from '../stellar/useStellarTheme';
import {StellarSectionTabs, StellarSummary, StellarSnapshot, StellarToolbar} from '../stellar/StellarWorkspaceUI';
import {StellarEmpty, StellarSegmented} from '../stellar/StellarUI';
import {BrokerReadStatus} from './BrokerReadStatus';
import {useSavedSelection} from '../../hooks/useSavedSelection';
import { formatInstrument } from '../../lib/instrument';
import React, { useState, useEffect } from 'react';
import {
  useKiteOrders,
  useCancelKiteOrder,
  useKiteMfSips,
  useCancelKiteMfSip,
} from '../../hooks/useKite';
import { fmtMoney, fmtPx } from '../../lib/format';
import { useKiteBasketStore } from '../../store/useKiteBasketStore';
import { GttPane } from './GttPane';
import { AlertsPane } from './AlertsPane';
import { InstrumentLabel } from './InstrumentLabel';
import { ModifyOrderModal } from './ModifyOrderModal';
import { OrderHistoryRow } from './OrderHistoryRow';
import {ConfirmDialog} from './ConfirmDialog';
import { Icons8Illustration } from '../icons8/Icons8Illustration';
import { useIcons8Experience } from '../../store/useIcons8Experience';

const S: Record<string, React.CSSProperties> = {
  emptyContainer: { display: 'flex', flexDirection: 'column', alignItems: 'center', marginTop: 100 },
  emptyTitle: { fontSize: 'var(--sdl-type-title-size)', color: 'var(--k-dim)', marginBottom: 20 },
  emptySubtitle: { fontSize: 'var(--sdl-type-callout-size)', color: 'var(--k-dim)', marginBottom: 24, textAlign: 'center', lineHeight: '20px', maxWidth: 400 },
  primaryBtn: { background: 'var(--k-blue-kite-fill)', color: 'var(--k-on-accent)', padding: '10px 20px', borderRadius: 'var(--sdl-radius-sm)', border: 'none', cursor: 'pointer', fontSize: 'var(--sdl-type-callout-size)', fontWeight: 500 },
  linkBlue: { color: 'var(--k-blue-kite-fill)', textDecoration: 'none', fontSize: 'var(--sdl-type-body-size)', display: 'flex', alignItems: 'center', gap: 6 },
  th: { textAlign: 'left', color: 'var(--k-dim)', fontSize: 'var(--sdl-type-footnote-size)', fontWeight: 400, padding: '12px 16px', borderBottom: '1px solid var(--k-surface-hover)' },
  td: { padding: '12px 16px', fontSize: 'var(--sdl-type-body-size)', color: 'var(--k-text)', borderBottom: '1px solid var(--k-surface-hover)' },
};

const STATUS_COLOR: Record<string, { fg: string; bg: string }> = {
  COMPLETE: { fg: 'var(--kite-europe-success, var(--k-green))', bg: 'var(--kite-europe-success-bg, rgba(76, 175, 80, 0.1))' },
  OPEN: { fg: 'var(--kite-europe-warning, var(--k-amber-2))', bg: 'var(--kite-europe-warning-bg, rgba(255, 152, 0, 0.1))' },
  'TRIGGER PENDING': { fg: 'var(--kite-europe-warning, var(--k-amber-2))', bg: 'var(--kite-europe-warning-bg, rgba(255, 152, 0, 0.1))' },
  CANCELLED: { fg: 'var(--kite-europe-danger, var(--k-red))', bg: 'var(--kite-europe-danger-bg, rgba(223, 81, 76, 0.1))' },
  REJECTED: { fg: 'var(--kite-europe-danger, var(--k-red))', bg: 'var(--kite-europe-danger-bg, rgba(223, 81, 76, 0.1))' },
};

function statusStyle(status: string): React.CSSProperties {
  const c = STATUS_COLOR[status] ?? { fg: 'var(--k-dim)', bg: 'var(--kite-europe-neutral-bg, rgba(155, 155, 155, 0.1))' };
  return { padding: '2px 6px', background: c.bg, color: c.fg, borderRadius: 'var(--sdl-radius-sm)', fontSize: 'var(--sdl-type-caption-size)' };
}

const MODIFIABLE_STATUSES = new Set(['OPEN', 'TRIGGER PENDING']);

function OrdersSubPane({ onOpenBasket }: { onOpenBasket: () => void }) {
  const stellar = useStellarTheme();
  const studio=useEditionStore(state=>state.pref.edition==='studio');
  const { options: icons8 } = useIcons8Experience();
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const { data: orders, error, refetch, isFetching, dataUpdatedAt = 0 } = useKiteOrders(true);
  const cancelOrder = useCancelKiteOrder();
  const [modifyOrder, setModifyOrder] = useState<any | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [cancelTarget,setCancelTarget]=useState<string|null>(null);
  const cancelRecord=studio&&!error?orders?.find((o:any)=>o.order_id===cancelTarget&&MODIFIABLE_STATUSES.has(o.status)):null;
  useEffect(()=>{if(cancelTarget&&!cancelRecord)setCancelTarget(null);},[cancelTarget,cancelRecord]);

  useEffect(() => {
    if (!modifyOrder || !orders) return;
    const current = orders.find((o: any) => o.order_id === modifyOrder.order_id);
    if (!current || !MODIFIABLE_STATUSES.has(current.status)) {
      setModifyOrder(null);
    }
  }, [orders, modifyOrder]);

  const modifyTarget = stellar && modifyOrder ? orders?.find((order: any) => order.order_id === modifyOrder.order_id && MODIFIABLE_STATUSES.has(order.status)) : modifyOrder;

  const working = (orders || []).filter((order: any) => MODIFIABLE_STATUSES.has(order.status)).length;
  const completed = (orders || []).filter((order: any) => order.status === 'COMPLETE').length;
  const issues = (orders || []).filter((order: any) => ['CANCELLED','REJECTED'].includes(order.status)).length;
  const visibleOrders = !stellar ? orders || [] : (orders || []).filter((order: any) => {
    const matchesStatus = filter === 'all' || (filter === 'working' ? MODIFIABLE_STATUSES.has(order.status) : filter === 'complete' ? order.status === 'COMPLETE' : ['CANCELLED','REJECTED'].includes(order.status));
    const matchesQuery = [order.tradingsymbol,order.order_id,order.product,order.status,order.transaction_type].some(value => String(value || '').toLowerCase().includes(query.trim().toLowerCase()));
    return matchesStatus && matchesQuery;
  });
  const readStatus = <BrokerReadStatus label="orders" error={error} hasData={orders != null} retry={refetch} isFetching={isFetching} />;
  if ((!orders || !orders.length) && (error || orders == null)) return readStatus;

  if (!orders || orders.length === 0) {
    if (stellar) return <StellarEmpty icon="list" title="No orders in this book" detail="Add an instrument from Marketwatch, or stage multiple orders in the basket." action={<button type="button" className="st-button" onClick={onOpenBasket}>Open basket</button>}/>;
    if (icons8.enabled && icons8.illustrations) {
      return (
        <div style={{ marginTop: 60 }}>
          <Icons8Illustration
            motif="empty-orders"
            title="You haven't placed any orders today"
            subtitle="Add an instrument from Marketwatch, or stage multiple orders in the basket."
            action={<button style={S.primaryBtn} onClick={onOpenBasket}>Open basket</button>}
          />
        </div>
      );
    }
    return (
      <div style={S.emptyContainer}>
        <div style={{ marginBottom: 24, color: 'var(--k-border-strong)' }}>
          <svg width="84" height="84" viewBox="0 0 24 24" fill="none">
            <rect x="5" y="3" width="14" height="18" rx="1" fill="var(--k-surface-hover)" stroke="var(--k-border-strong)" strokeWidth="1" />
            <path d="M5 6h2M5 10h2M5 14h2M5 18h2" stroke="var(--k-border-strong)" strokeWidth="1" />
            <rect x="9" y="7" width="6" height="1" fill="var(--k-border-strong)" />
            <rect x="9" y="11" width="8" height="1" fill="var(--k-border-strong)" />
            <rect x="9" y="15" width="7" height="1" fill="var(--k-border-strong)" />
          </svg>
        </div>
        <div style={S.emptyTitle}>You haven't placed any orders today</div>
        <div style={{ ...S.emptySubtitle, marginBottom: 18 }}>
          Add an instrument from Marketwatch, or stage multiple orders in the basket.
        </div>
        <button style={S.primaryBtn} onClick={onOpenBasket}>Open basket</button>
      </div>
    );
  }

  // Fallback to table if there are orders
  return (
    <div className="st-order-ledger" style={{ padding: '0 16px' }}>
      {stellar && <>
        <StellarSummary label="Order summary" items={[
          {label:'Working',value:error ? '—' : working,detail:'Open or trigger pending',tone:working ? 'warning' : 'neutral'},
          {label:'Completed',value:error ? '—' : completed,detail:'Reported complete',tone:completed ? 'positive' : 'neutral'},
          {label:'Cancelled / rejected',value:error ? '—' : issues,detail:'Check individual order status'},
        ]}/>
        <div className="st-ledger-context"><StellarSnapshot hasData={orders != null} updatedAt={dataUpdatedAt} error={error} fetching={isFetching}/></div>
        <StellarToolbar title="Order ledger" count={error ? '—' : visibleOrders.length}><input name="order-search" type="search" className="st-search-field" aria-label="Search orders" placeholder="Symbol, order ID or product" value={query} onChange={event => setQuery(event.target.value)}/></StellarToolbar>
        <div className="st-ledger-filters"><StellarSegmented label="Order status" value={filter} onChange={setFilter} options={[{id:'all',label:'All'},{id:'working',label:'Working'},{id:'complete',label:'Complete'},{id:'issues',label:'Cancelled / rejected'}]}/></div>
      </>}
      {readStatus}
      <div className="st-ledger-scroll" tabIndex={0} role="region" aria-label="Order ledger table"><table className="st-ledger-table" style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead><tr>
          <th data-col="time" style={S.th}>Time</th><th data-col="type" style={S.th}>Type</th><th data-col="inst" style={S.th}>Instrument</th>
          <th data-col="product" style={S.th}>Product</th><th data-col="qty" style={S.th}>Qty</th><th data-col="price" style={S.th}>Price</th>
          <th data-col="status" style={S.th}>Status</th><th data-col="more" style={S.th} />
        </tr></thead>
        <tbody>
          {stellar && !visibleOrders.length && <tr><td colSpan={8}><StellarEmpty title="No matching orders" detail="Change the status filter or search to see other orders." action={<button type="button" className="st-button" onClick={() => {setQuery('');setFilter('all');}}>Clear filters</button>}/></td></tr>}
          {visibleOrders.map((o: any) => (
            <React.Fragment key={o.order_id}>
            <tr className="su-order-row" onClick={() => setExpandedId(expandedId === o.order_id ? null : o.order_id)} style={{ cursor: 'pointer' }}>
              <td data-label="Time" data-col="time" style={S.td}>{o.order_timestamp}</td>
              <td data-label="Side" data-col="type" style={{ ...S.td, color: o.transaction_type === 'BUY' ? 'var(--k-green)' : 'var(--k-red-strong)' }}>
                <span style={{ padding: '2px 6px', background: o.transaction_type === 'BUY' ? 'var(--kite-europe-success-bg, rgba(76, 175, 80, 0.1))' : 'var(--kite-europe-danger-bg, rgba(229, 57, 53, 0.1))', borderRadius: 'var(--sdl-radius-sm)', fontSize: 'var(--sdl-type-caption-size)' }}>{o.transaction_type}</span>
              </td>
              <td data-label="Instrument" data-col="inst" style={{...S.td, whiteSpace: 'nowrap'}}>
                {stellar ? <button type="button" className="st-text-action" aria-label={`Order history for ${formatInstrument(o.tradingsymbol)} ${o.order_id}`} aria-expanded={expandedId === o.order_id} onClick={event => {event.stopPropagation();setExpandedId(expandedId === o.order_id ? null : o.order_id);}}><InstrumentLabel symbol={o.tradingsymbol} /></button> : <span style={{ color: 'var(--k-text)', marginRight: 8 }}><InstrumentLabel symbol={o.tradingsymbol} /></span>}
                <span style={{ fontSize: 'var(--sdl-type-caption-size)', color: 'var(--k-dim)', background: 'var(--k-surface-hover)', padding: '1px 4px', borderRadius: 'var(--sdl-radius-sm)' }}>{o.exchange || 'NSE'}</span>
              </td>
              <td data-label="Product" data-col="product" style={S.td}>{o.product}</td>
              <td data-label="Filled / quantity" data-col="qty" style={S.td}>{o.filled_quantity ?? 0}/{o.quantity}</td>
              <td data-label="Average price" data-col="price" style={S.td}>{fmtPx(o.average_price ?? 0)}</td>
              <td data-label="Status" data-col="status" style={S.td}>
                <span style={statusStyle(o.status)}>{o.status}</span>
                {o.variety && o.variety !== 'regular' && (
                  <span style={{ marginLeft: 6, padding: '1px 5px', background: 'var(--k-surface-hover)', color: 'var(--k-dim)', borderRadius: 'var(--sdl-radius-sm)', fontSize: 'var(--sdl-type-caption-size)', fontWeight: 600, textTransform: 'uppercase' }}>{o.variety}</span>
                )}
              </td>
              <td data-label="Actions" data-col="more" style={{ ...S.td, textAlign: 'right' }}>
                {MODIFIABLE_STATUSES.has(o.status) && (
                  <>
                    <button type="button" className="st-text-action" onClick={(e) => { e.stopPropagation(); setModifyOrder(o); }} style={{ border:0, background:'transparent', padding:0, cursor: 'pointer', color: 'var(--k-blue-kite-fill)', fontSize: 'var(--sdl-type-footnote-size)', marginRight: 12 }}>Modify</button>
                    <button type="button" className="st-text-action" disabled={cancelOrder.isPending}
                      onClick={(e) => {
                        e.stopPropagation();
                        if (cancelOrder.isPending) return;
                        if(studio){setCancelTarget(o.order_id);return;}
                        if (window.confirm(`Cancel this ${o.transaction_type} ${o.quantity} ${formatInstrument(o.tradingsymbol)} order?`)) {
                          cancelOrder.mutate({ id: o.order_id, variety: o.variety });
                        }
                      }}
                      style={{ border:0, background:'transparent', padding:0, cursor: cancelOrder.isPending ? 'not-allowed' : 'pointer', color: 'var(--k-red)', fontSize: 'var(--sdl-type-footnote-size)', opacity: cancelOrder.isPending ? 0.6 : 1 }}
                    >
                      Cancel
                    </button>
                  </>
                )}
              </td>
            </tr>
            {expandedId === o.order_id && <OrderHistoryRow orderId={o.order_id} colSpan={8} />}
            </React.Fragment>
          ))}
        </tbody>
      </table></div>
      {modifyTarget && <ModifyOrderModal order={modifyTarget} onClose={() => setModifyOrder(null)} />}
      <ConfirmDialog open={!!cancelRecord} title="Cancel order?" body={cancelRecord?`${cancelRecord.transaction_type} ${cancelRecord.quantity} ${formatInstrument(cancelRecord.tradingsymbol)}\n${cancelRecord.order_id}`:undefined} confirmLabel="Cancel order" cancelLabel="Keep order" danger onCancel={()=>setCancelTarget(null)} onConfirm={()=>{if(cancelRecord&&!cancelOrder.isPending){cancelOrder.mutate({id:cancelRecord.order_id,variety:cancelRecord.variety});setCancelTarget(null);}}}/>
    </div>
  );
}

function BasketsPane({ onOpenBasket }: { onOpenBasket: () => void }) {
  const count = useKiteBasketStore((s) => s.entries.length);
  const stellar = useStellarTheme();
  if (stellar) return <StellarEmpty icon="layers" title={count ? `${count} order${count === 1 ? '' : 's'} staged` : 'Your basket is empty'} detail="Review and edit staged orders in the basket before submitting them." action={<button type="button" className="st-button" onClick={onOpenBasket}>Open basket</button>}/>;
  if (count === 0) {
    return (
      <div style={S.emptyContainer}>
        <div style={{ marginBottom: 24 }}>
          <svg width="84" height="84" viewBox="0 0 24 24" fill="none">
            <path d="M4 8l2 12h12l2-12H4z" fill="var(--kite-europe-orders-icon-bg, #f8f8f8)" stroke="var(--k-border-strong)" strokeWidth="1" strokeLinejoin="round" />
            <path d="M8 8V6a4 4 0 018 0v2" stroke="var(--k-border-strong)" strokeWidth="1" strokeLinecap="round" />
            <path d="M6 11h12M7 14h10M8 17h8" stroke="var(--k-border-strong)" strokeWidth="1" strokeLinecap="round" strokeDasharray="1 2" />
            <text x="12" y="15" fill="var(--k-border-strong)" fontSize="5" fontWeight="bold" textAnchor="middle" style={{ letterSpacing: 1 }}>000</text>
          </svg>
        </div>
        <div style={S.emptyTitle}>Basket is empty.</div>
        <button style={S.primaryBtn} onClick={onOpenBasket}>Open basket</button>
      </div>
    );
  }
  return (
    <div style={S.emptyContainer}>
      <div style={{ ...S.emptyTitle, marginBottom: 0 }}>{count} order{count !== 1 ? 's' : ''} staged in your basket.</div>
      <button style={{ ...S.primaryBtn, marginTop: 20 }} onClick={onOpenBasket}>Open basket</button>
    </div>
  );
}

export function SipPane() {
  const read=useKiteMfSips(true);
  const { data: sips = [], isLoading, error } = read;
  const cancelSip = useCancelKiteMfSip();
  const studio=useEditionStore(state=>state.pref.edition==='studio');
  const {records}=brokerRecords(read);
  const [cancelId,setCancelId]=useState<string|null>(null);
  const cancelRecord=studio&&!error?records?.find((sip:any)=>String(sip.sip_id||sip.id||'')===cancelId):null;
  useEffect(()=>{if(cancelId&&!cancelRecord)setCancelId(null);},[cancelId,cancelRecord]);

  if(studio)return <section className="su-broker-records su-sips" aria-label="SIP plans">
    <div className="su-broker-record-head"><h2>Mutual fund SIPs</h2>{records&&<span>{records.length}</span>}</div>
    <p className="su-record-meta">Create or pause SIPs in Kite.</p>
    {cancelSip.error&&<p role="alert">{cancelSip.error.message}</p>}
    <BrokerRecordsState read={read} label="SIPs" emptyText="No SIPs."/>
    {!!records?.length&&<div className="su-broker-record-scroll" tabIndex={0} role="region" aria-label="SIP records"><table role="table">
      <thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Fund</th><th role="columnheader" scope="col">Amount</th><th role="columnheader" scope="col">Frequency</th><th role="columnheader" scope="col">Instalments</th><th role="columnheader" scope="col">Status</th><th role="columnheader" scope="col">Actions</th></tr></thead>
      <tbody role="rowgroup">{records.map((sip:any)=>{const id=String(sip.sip_id||sip.id||'');const count=Number(sip.instalments??sip.installments??-1);return <tr role="row" key={id||String(sip.tradingsymbol||'')}>
        <td role="cell" data-label="Fund" data-field="instrument">{sip.fund||sip.name||sip.tradingsymbol||'—'}<span className="su-record-meta">{sip.tradingsymbol||id}</span></td>
        <td role="cell" data-label="Amount">{sip.amount==null?'—':fmtMoney(sip.amount,0)}</td>
        <td role="cell" data-label="Frequency">{sip.frequency||'—'}</td>
        <td role="cell" data-label="Instalments">{count===-1?'Until cancelled':count}</td>
        <td role="cell" data-label="Status">{sip.status||'unknown'}</td>
        <td role="cell" data-label="Actions" data-field="actions">{id&&<button type="button" disabled={cancelSip.isPending} onClick={()=>setCancelId(id)}>Cancel</button>}</td>
      </tr>;})}</tbody>
    </table></div>}
    <ConfirmDialog open={!!cancelRecord} title="Cancel SIP?" body={cancelRecord?`${cancelRecord.fund||cancelRecord.name||cancelRecord.tradingsymbol||'SIP'}\n${cancelId}`:undefined} confirmLabel="Cancel SIP" cancelLabel="Keep SIP" danger onCancel={()=>setCancelId(null)} onConfirm={()=>{if(cancelRecord&&!cancelSip.isPending&&cancelId){cancelSip.mutate(cancelId);setCancelId(null);}}}/>
  </section>;

  return (
    <div style={{ padding: '0 8px' }}>
      <div style={{ marginBottom: 18 }}>
        <div style={{ fontSize: 'var(--sdl-type-title-size)', fontWeight: 500 }}>Mutual fund SIPs</div>
        <div style={{ fontSize: 'var(--sdl-type-footnote-size)', color: 'var(--k-dim)', marginTop: 4 }}>
          View and cancel SIPs. Create or pause them in Kite.
        </div>
      </div>

      {cancelSip.error && <div style={{ color: 'var(--k-red)', fontSize: 'var(--sdl-type-footnote-size)', marginBottom: 12 }}>{cancelSip.error.message}</div>}
      {error && <div style={{ color: 'var(--k-red)', fontSize: 'var(--sdl-type-footnote-size)' }}>Could not load SIPs: {error.message}</div>}
      {isLoading && <div style={{ color: 'var(--k-dim)', fontSize: 'var(--sdl-type-footnote-size)' }}>Loading SIPs…</div>}

      {!isLoading && !error && sips.length === 0 && (
        <div style={S.emptyContainer}>
          <div style={S.emptyTitle}>No SIPs.</div>
        </div>
      )}

      {sips.length > 0 && (
        <table className="st-ledger-table" style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead><tr>
            <th style={S.th}>Fund</th><th style={S.th}>Amount</th><th style={S.th}>Frequency</th>
            <th style={S.th}>Instalments</th><th style={S.th}>Status</th><th style={S.th} />
          </tr></thead>
          <tbody>
            {sips.map((sip: any) => {
              const id = String(sip.sip_id || sip.id || '');
              const count = Number(sip.instalments ?? sip.installments ?? -1);
              return (
                <tr key={id || String(sip.tradingsymbol || '')}>
                  <td style={S.td}>
                    <div>{sip.fund || sip.name || sip.tradingsymbol || '—'}</div>
                    <div style={{ fontSize: 'var(--sdl-type-caption-size)', color: 'var(--k-dim)', marginTop: 2 }}>{sip.tradingsymbol || id}</div>
                  </td>
                  <td style={S.td}>{fmtMoney(sip.amount || 0, 0)}</td>
                  <td style={{ ...S.td, textTransform: 'capitalize' }}>{sip.frequency || '—'}</td>
                  <td style={S.td}>{count === -1 ? 'Until cancelled' : count}</td>
                  <td style={S.td}><span style={statusStyle(String(sip.status || 'UNKNOWN').toUpperCase())}>{sip.status || 'unknown'}</span></td>
                  <td style={{ ...S.td, textAlign: 'right', whiteSpace: 'nowrap' }}>
                    {id && (
                      <button type="button" disabled={cancelSip.isPending}
                        onClick={() => {
                          if (window.confirm('Cancel SIP ' + id + '?')) cancelSip.mutate(id);
                        }}
                        style={{
                          border: 0,
                          background: 'transparent',
                          color: 'var(--k-red)',
                          cursor: cancelSip.isPending ? 'not-allowed' : 'pointer',
                        }}>
                        Cancel
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}

export function OrdersPane({ onOpenBasket }: { onOpenBasket?: () => void }) {
  const stellar = useStellarTheme();
  const studio=useEditionStore(state=>state.pref.edition==='studio');
  const [savedTab, setTab] = useSavedSelection<string>('workspace.ordersTab','orders');
  const tabs = ['orders', 'gtt', 'baskets', 'sip', 'alerts'];
  const tab = tabs.includes(savedTab) ? savedTab : 'orders';

  const tabLabels: Record<string, string> = {
    orders: 'Orders', gtt: 'GTT', baskets: 'Baskets', sip: 'SIP', alerts: 'Alerts'
  };

  useArcPageTitle('orders',studio&&tab==='sip'?'Mutual fund SIPs':tabLabels[tab]);

  return (
    <div className={`orders-page${stellar ? ' st-section-page' : ''}`} style={{ display: 'flex', flexDirection: 'column', height: '100%', background: 'var(--k-bg)', color: 'var(--k-text)' }}>
      {stellar ? <StellarSectionTabs label="Order sections" value={tab} options={tabs.map(id => ({id,label:tabLabels[id]}))} onChange={setTab} panelId="order-section-panel"/> : <>
      <div style={{ padding: '0 32px', borderBottom: '1px solid var(--k-surface-hover)', marginTop: 12 }}>
        <h2 style={{ fontSize: 'var(--sdl-type-headline-size)', fontWeight: 400, color: 'var(--k-text)', margin: '0 0 24px 0' }}>Orders</h2>
        <div className="orders-page-tabs" role="tablist" aria-label="Order sections" style={{ display: 'flex', gap: 32, marginBottom: -1 }}>
          {tabs.map(tName => (
            <button
              type="button" role="tab" aria-selected={tab === tName}
              id={`order-tab-${tName}`} aria-controls="order-section-panel" tabIndex={tab === tName ? 0 : -1}
              onKeyDown={event => {
                if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
                event.preventDefault();
                const index = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (tabs.indexOf(tName) + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
                setTab(tabs[index]);
                document.getElementById(`order-tab-${tabs[index]}`)?.focus();
              }}
              key={tName}
              onClick={() => setTab(tName)}
              style={{
                background: 'transparent', border: 0, fontFamily: 'inherit',
                padding: '0 0 12px 0',
                cursor: 'pointer',
                color: tab === tName ? 'var(--k-orange)' : 'var(--k-text)',
                borderBottom: tab === tName ? '2px solid var(--k-orange)' : '2px solid transparent',
                fontSize: 'var(--sdl-type-callout-size)',
                fontWeight: 400,
                transition: 'color 0.2s',
              }}
            >
              {tabLabels[tName]}
            </button>
          ))}
        </div>
      </div>
      </>}

      <div id="order-section-panel" role="tabpanel" aria-label={stellar ? tabLabels[tab] : undefined} aria-labelledby={stellar ? undefined : `order-tab-${tab}`} className="st-section-content" style={{ flex: 1, overflow: 'auto', padding: '24px 32px' }}>
        {tab === 'orders' && <OrdersSubPane onOpenBasket={onOpenBasket ?? (() => {})} />}
        {tab === 'gtt' && <GttPane />}
        {tab === 'baskets' && <BasketsPane onOpenBasket={onOpenBasket ?? (() => {})} />}
        {tab === 'sip' && <SipPane />}
        {tab === 'alerts' && <AlertsPane />}
      </div>
    </div>
  );
}
