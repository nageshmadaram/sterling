import React from 'react';
import { useKiteOrderHistory, useKiteOrderTrades } from '../../hooks/useKite';
import {useEditionStore} from '../../studio/editionStore';
import {BrokerRecordsState,brokerRecords} from '../../studio/arc/BrokerRecordsState';

const num = (v: any) => Number(v ?? 0);

export function OrderHistoryRow({ orderId, colSpan }: { orderId: string; colSpan: number }) {
  const historyRead = useKiteOrderHistory(orderId);
  const tradesRead = useKiteOrderTrades(orderId);
  const {data:history}=historyRead, {data:trades}=tradesRead;
  const studio=useEditionStore(state=>state.pref.edition==='studio');

  const historyRecords=brokerRecords(historyRead).records,tradesRecords=brokerRecords(tradesRead).records;

  if(studio)return <tr className="su-order-history-row" role="row"><td role="cell" colSpan={colSpan}>
    <section className="su-order-history" aria-label={`Order history ${orderId}`}>
      <div className="su-broker-record-head"><h3>Order history</h3><span>{orderId}</span></div>
      <div className="su-order-history-columns">
        <section aria-label="Status history"><h4>Status history</h4>
          <BrokerRecordsState read={historyRead} label="Status history" emptyText="No status history."/>
          {!!historyRecords?.length&&<ol className="su-order-timeline">{historyRecords!.map((h:any,i:number)=><li key={i}><span>{h.status||'—'}</span><time>{h.order_timestamp||'—'}</time></li>)}</ol>}
        </section>
        <section aria-label="Order fills"><h4>Fills</h4>
          <BrokerRecordsState read={tradesRead} label="Fills" emptyText="No fills."/>
          {!!tradesRecords?.length&&<ul className="su-order-fills">{tradesRecords!.map((t:any,i:number)=><li key={i}><span>{t.quantity==null?'—':num(t.quantity)} @ {t.average_price==null?'—':num(t.average_price).toFixed(2)}</span><time>{t.fill_timestamp||'—'}</time></li>)}</ul>}
        </section>
      </div>
    </section>
  </td></tr>;

  return (
    <tr>
      <td colSpan={colSpan} style={{ padding: '10px 24px', background: 'var(--k-surface-2)', borderBottom: '1px solid var(--k-surface-hover)' }}>
        <div style={{ display: 'flex', gap: 32, fontSize: 12 }}>
          <div style={{ flex: 1 }}>
            <div style={{ color: 'var(--k-dim)', marginBottom: 6, fontSize: 11 }}>Status history</div>
            {(!history || history.length === 0) && <div style={{ color: 'var(--k-dim)' }}>No history yet.</div>}
            {history?.map((h: any, i: number) => (
              <div key={i} style={{ display: 'flex', justifyContent: 'space-between', padding: '2px 0', color: 'var(--k-text)' }}>
                <span>{h.status}</span>
                <span style={{ color: 'var(--k-dim)' }}>{h.order_timestamp}</span>
              </div>
            ))}
          </div>
          <div style={{ flex: 1 }}>
            <div style={{ color: 'var(--k-dim)', marginBottom: 6, fontSize: 11 }}>Fills</div>
            {(!trades || trades.length === 0) && <div style={{ color: 'var(--k-dim)' }}>No fills yet.</div>}
            {trades?.map((t: any, i: number) => (
              <div key={i} style={{ display: 'flex', justifyContent: 'space-between', padding: '2px 0', color: 'var(--k-text)' }}>
                <span>{num(t.quantity)} @ {num(t.average_price).toFixed(2)}</span>
                <span style={{ color: 'var(--k-dim)' }}>{t.fill_timestamp}</span>
              </div>
            ))}
          </div>
        </div>
      </td>
    </tr>
  );
}
