import {StudioOverflow} from '../../studio/StudioOverflow';
import {BrokerRecordsState,brokerRecords} from '../../studio/arc/BrokerRecordsState';
import {observedNumber,financialFigure} from '../../control/format';
import {useEditionStore} from '../../studio/editionStore';
import {useStellarTheme} from '../stellar/useStellarTheme';
import {StellarSummary} from '../stellar/StellarWorkspaceUI';
import {StellarEmpty} from '../stellar/StellarUI';
import {BrokerReadStatus} from './BrokerReadStatus';
import { fmtMoney, fmtPnl } from '../../lib/format';
import React, { useEffect, useMemo, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import {
  useConvertKitePosition,
  useInitiateHoldingsAuth,
  useKiteAuctions,
  useKiteHoldings,
  useKiteLtp,
  useKitePositions,
  usePlaceKiteOrder,
} from '../../hooks/useKite';
import { useOrderWindowStore } from '../../store/useOrderWindowStore';
import { useKiteBasketStore } from '../../store/useKiteBasketStore';
import { notifyOrder } from '../../store/useKiteNotifications';
import { downloadCsv, toCsv } from '../../utils/csvExport';
import { InstrumentLabel } from './InstrumentLabel';
import { KiteActionButtons } from './KiteActionButtons';
import { EnginePositionsPane } from './EnginePositionsPane';
import { KitePortfolioAnalyticsModal } from './KitePortfolioAnalyticsModal';
import { KiteSettingsPopover } from './KiteSettingsPopover';
import { Glyph } from '../../art/glyphs/Glyph';

const COLORS = {
  text: 'var(--k-text)',
  muted: 'var(--k-dim)',
  border: 'var(--kite-europe-border, #ededed)',
  rowHover: 'var(--k-surface-2)',
  pnlBg: 'var(--k-surface-5)',
  blue: 'var(--k-blue-kite)',
  green: 'var(--k-green)',
  red: 'var(--k-red)',
};

const S: Record<string, React.CSSProperties> = {
  th: {
    textAlign: 'left', color: COLORS.muted, fontSize: 'var(--sdl-type-footnote-size)', fontWeight: 400,
    padding: '11px 12px', borderBottom: `1px solid ${COLORS.border}`,
    whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums',
  },
  td: {
    padding: '10px 12px', fontSize: 'var(--sdl-type-body-size)', color: COLORS.text,
    borderBottom: `1px solid ${COLORS.border}`, verticalAlign: 'middle',
    fontVariantNumeric: 'tabular-nums',
  },
  hint: { color: COLORS.muted, fontSize: 'var(--sdl-type-body-size)', padding: '14px 0' },
  inSm: {
    background: 'var(--k-bg)', color: COLORS.text, border: `1px solid var(--k-border-strong-4)`, borderRadius: 'var(--sdl-radius-sm)',
    padding: '4px 6px', fontFamily: 'inherit', fontSize: 'var(--sdl-type-caption-size)', outline: 'none',
  },
  pill: {
    padding: '2px 7px', borderRadius: 'var(--sdl-radius-sm)', fontSize: 'var(--sdl-type-caption-size)', fontWeight: 500,
    background: 'var(--k-surface-hover)', color: COLORS.muted, letterSpacing: 0.2,
  },
};

const num = (value: unknown) => Number(value ?? 0);
const pnlColor = (value: number) => value > 0 ? COLORS.green : value < 0 ? COLORS.red : COLORS.muted;
const positionKey = (p: any) => `${p.exchange}:${p.tradingsymbol}:${p.product || ''}`;
const formatMoney = (value: number, withPlus = true) => (withPlus ? fmtPnl(value) : fmtMoney(value));

function SearchIcon() {
  return (
    <Glyph name="search" size={12} weight={2} />
  );
}

function ToolbarLink({ children, onClick, muted = false, disabled = false }: { children: React.ReactNode; onClick: () => void; muted?: boolean; disabled?: boolean }) {
  return (
    <button
      type="button"
      disabled={disabled}
      title={disabled ? 'Broker data is unavailable or still loading. Retry the broker read first.' : undefined}
      onClick={onClick}
      style={{
        border: 0, background: 'transparent', padding: 0, color: muted || disabled ? COLORS.muted : COLORS.blue,
        cursor: disabled ? 'not-allowed' : 'pointer', font: 'inherit', fontSize: 'var(--sdl-type-footnote-size)', display: 'inline-flex', alignItems: 'center', gap: 4,
      }}
    >
      {children}
    </button>
  );
}

export function ConvertControl({ p }: { p: any }) {
  const convert = useConvertKitePosition();
  const products = ['MIS', 'CNC', 'NRML'].filter((product) => product !== p.product);
  const [target, setTarget] = useState(products[0] || 'NRML');
  const fullQty = Math.abs(num(p.quantity));
  const [qty, setQty] = useState(fullQty);

  useEffect(() => {
    setQty(fullQty);
  }, [fullQty]);

  if (!num(p.quantity) || products.length === 0) return null;
  const invalidQty = !Number.isFinite(qty) || qty < 1 || qty > fullQty;

  return (
    <div style={{ display: 'flex', gap: 5, alignItems: 'center', justifyContent: 'flex-end' }}>
      <input
        aria-label="Convert quantity"
        type="number"
        min={1}
        max={fullQty}
        value={Number.isFinite(qty) ? qty : ''}
        onChange={(event) => setQty(Number(event.target.value))}
        style={{ ...S.inSm, width: 52, textAlign: 'right' }}
        title={`Max: ${fullQty}`}
      />
      <select aria-label="Convert target product" style={S.inSm} value={target} onChange={(event) => setTarget(event.target.value)}>
        {products.map((product) => <option key={product} value={product}>{product}</option>)}
      </select>
      <button
        type="button"
        disabled={invalidQty || convert.isPending}
        title={invalidQty ? `Enter a quantity between 1 and ${fullQty}` : convert.isError ? (convert.error as Error).message : `Convert ${qty} of ${fullQty} ${p.product} to ${target}`}
        onClick={() => {
          if (invalidQty) return;
          convert.mutate({
            tradingsymbol: p.tradingsymbol,
            exchange: p.exchange,
            transaction_type: num(p.quantity) >= 0 ? 'BUY' : 'SELL',
            position_type: 'day',
            quantity: qty,
            old_product: p.product,
            new_product: target,
          });
        }}
        style={{ border: 0, background: 'transparent', padding: 0, font: 'inherit', fontSize: 'var(--sdl-type-caption-size)', color: invalidQty ? 'var(--k-faint-3)' : convert.isError ? COLORS.red : COLORS.blue, cursor: invalidQty ? 'not-allowed' : 'pointer' }}
      >
        {convert.isPending ? '…' : convert.isSuccess ? '✓' : 'convert'}
      </button>
    </div>
  );
}

function AuthoriseHoldingsButton() {
  const authorise = useInitiateHoldingsAuth();
  return (
    <button
      type="button"
      disabled={authorise.isPending}
      data-stellar-variant="primary"
      onClick={() => authorise.mutate({}, { onSuccess: (result) => { if (result.authorise_url) window.open(result.authorise_url, '_blank', 'noopener'); } })}
      title="Authorise holdings via CDSL TPIN (eDIS)"
      style={{ background: COLORS.blue, color: 'var(--k-bg)', border: `1px solid ${COLORS.blue}`, borderRadius: 'var(--sdl-radius-sm)', padding: '5px 11px', fontSize: 'var(--sdl-type-caption-size)', fontWeight: 500, cursor: authorise.isPending ? 'wait' : 'pointer', fontFamily: 'inherit' }}
    >
      {authorise.isPending ? 'Authorising…' : 'Authorise holdings'}
    </button>
  );
}

export function AuctionsSection() {
  const read = useKiteAuctions(true);
  const {data:auctions}=read;
  const studio=useEditionStore(state=>state.pref.edition==='studio');
  const {records}=brokerRecords(read);
  if(studio)return <section className="su-broker-records su-auctions" aria-label="Auctions">
    <div className="su-broker-record-head"><h2>Auctions</h2>{records&&<span>{records.length}</span>}</div>
    <BrokerRecordsState read={read} label="Auctions" emptyText="No auctions."/>
    {!!records?.length&&<div className="su-broker-record-scroll" tabIndex={0} role="region" aria-label="Auction records">
      <table role="table"><thead role="rowgroup"><tr role="row"><th scope="col" role="columnheader">Instrument</th><th scope="col" role="columnheader">Auction</th><th scope="col" role="columnheader">Quantity</th><th scope="col" role="columnheader">Last price</th></tr></thead>
        <tbody role="rowgroup">{records.map((auction:any,index:number)=><tr role="row" key={`${auction.tradingsymbol}-${index}`}>
          <td role="cell" data-label="Instrument" data-field="instrument">{auction.tradingsymbol||'—'} <span className="su-record-meta">{auction.exchange}</span></td>
          <td role="cell" data-label="Auction">{auction.auction_number??'—'}</td>
          <td role="cell" data-label="Quantity">{observedNumber(auction.quantity)?.toLocaleString('en-IN',{maximumFractionDigits:20})??'—'}</td>
          <td role="cell" data-label="Last price">{financialFigure(auction.last_price)}</td>
        </tr>)}</tbody>
      </table>
    </div>}
  </section>;
  if (!auctions?.length) return null;
  return (
    <section style={{ marginTop: 36 }}>
      <h2 style={{ fontSize: 'var(--sdl-type-title-size)', fontWeight: 400, color: COLORS.text, margin: '0 0 16px' }}>
        Auctions <span style={{ color: COLORS.muted }}>({auctions.length})</span>
      </h2>
      <div className="portfolio-table-scroll">
        <table className="portfolio-table st-ledger-table" style={{ minWidth: 620 }}>
          <thead><tr><th style={S.th}>Instrument</th><th style={S.th}>Auction #</th><th style={{ ...S.th, textAlign: 'right' }}>Qty</th><th style={{ ...S.th, textAlign: 'right' }}>Last price</th></tr></thead>
          <tbody>{auctions.map((auction: any, index: number) => (
            <tr key={`${auction.tradingsymbol}-${index}`}>
              <td style={S.td}>{auction.tradingsymbol} <span className="exchange-tag">{auction.exchange}</span></td>
              <td style={S.td}>{auction.auction_number}</td>
              <td style={{ ...S.td, textAlign: 'right' }}>{num(auction.quantity)}</td>
              <td style={{ ...S.td, textAlign: 'right' }}>{num(auction.last_price).toFixed(2)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </section>
  );
}

function ProductPill({ product }: { product: string }) {
  const style = product === 'NRML'
    ? { background: 'var(--kite-europe-product-nrml-bg, rgba(200,86,162,.10))', color: 'var(--kite-europe-product-nrml-ink, #c856a2)' }
    : product === 'MIS'
      ? { background: 'var(--kite-europe-product-mis-bg, rgba(56,126,209,.10))', color: COLORS.blue }
      : {};
  return <span style={{ ...S.pill, ...style }}>{product}</span>;
}

function SortHeader({ label, sortKey, currentSort, onSort, style }: any) {
  const active = currentSort.key === sortKey && currentSort.dir;
  return (
    <th style={{ ...style, userSelect: 'none' }} aria-sort={sortKey ? active ? currentSort.dir === 'asc' ? 'ascending' : 'descending' : 'none' : undefined} className={sortKey ? 'sort-header' : undefined}>
      {sortKey ? <button type="button" className="st-table-sort" onClick={() => onSort(sortKey)} style={{border:0,background:'transparent',color:'inherit',font:'inherit',padding:0,cursor:'pointer',display:'inline-flex',alignItems:'center',gap:4}}>{label}<span className={`sort-icon ${active ? 'active' : ''}`} aria-hidden>{active ? (currentSort.dir === 'asc' ? '▲' : '▼') : '↕'}</span></button> : label}
    </th>
  );
}

function PositionBreakdown({ positions }: { positions: any[] }) {
  const rows = useMemo(
    () => positions.filter((p) => num(p.pnl) !== 0).slice().sort((a, b) => num(a.pnl) - num(b.pnl)),
    [positions],
  );
  if (!rows.length) return null;
  const maxAbs = Math.max(...rows.map((row) => Math.abs(num(row.pnl))), 1);

  return (
    <section className="breakdown-section">
      <h3>Breakdown</h3>
      <div className="breakdown-list">
        {rows.map((p) => {
          const pnl = num(p.pnl);
          const width = `${Math.max(1.5, Math.abs(pnl) / maxAbs * 100)}%`;
          return (
            <div key={`breakdown:${positionKey(p)}`} className="breakdown-row" title={`${p.tradingsymbol}: ${formatMoney(pnl)}`}>
              <div className="breakdown-label"><InstrumentLabel symbol={p.tradingsymbol} /> ({p.product})</div>
              <div className="breakdown-axis">
                <div className="breakdown-half negative">{pnl < 0 && <div className="breakdown-bar negative" style={{ width }} />}</div>
                <div className="breakdown-zero" />
                <div className="breakdown-half positive">{pnl > 0 && <div className="breakdown-bar positive" style={{ width }} />}</div>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function PortfolioPane({ view }: { view?: 'holdings' | 'positions' }) {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const stellar = useStellarTheme();
  const { data: holdings, error: holdingsError, refetch: retryHoldings, isFetching: fetchingHoldings } = useKiteHoldings(true);
  const { data: positionResponse, error: positionsError, refetch: retryPositions, isFetching: fetchingPositions } = useKitePositions(true);
  const rawPositions = (positionResponse?.net ?? []).filter((p: any) => num(p.quantity) !== 0 || num(p.pnl) !== 0);
  const posSymbols = useMemo(() => Array.from(new Set(rawPositions.map((p: any) => `${p.exchange}:${p.tradingsymbol}`))), [rawPositions]);
  const { data: liveLtp } = useKiteLtp(posSymbols, posSymbols.length > 0);

  const positions = useMemo(() => rawPositions.map((p: any) => {
    const live = num(liveLtp?.[`${p.exchange}:${p.tradingsymbol}`]?.last_price);
    if (live <= 0) return p;
    const snapshotLtp = num(p.last_price);
    const multiplier = num(p.multiplier) || 1;
    return { ...p, last_price: live, pnl: num(p.pnl) + (live - snapshotLtp) * num(p.quantity) * multiplier };
  }), [rawPositions, liveLtp]);

  const { openOrderWindow } = useOrderWindowStore();
  const addToBasket = useKiteBasketStore((state) => state.add);
  const queryClient = useQueryClient();
  const placeOrder = usePlaceKiteOrder();

  const [selectedPos, setSelectedPos] = useState<Set<string>>(new Set());
  const [expandedConvertId, setExpandedConvertId] = useState<string | null>(null);
  const [posQuery, setPosQuery] = useState('');
  const [holdQuery, setHoldQuery] = useState('');
  const [posSort, setPosSort] = useState<{ key: string; dir: 'asc' | 'desc' | '' }>({ key: '', dir: '' });
  const [holdSort, setHoldSort] = useState<{ key: string; dir: 'asc' | 'desc' | '' }>({ key: '', dir: '' });
  const [analyticsView, setAnalyticsView] = useState<'positions' | 'holdings' | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [engineOpen, setEngineOpen] = useState(false);
  const [exitingSelected, setExitingSelected] = useState(false);

  const showHoldings = view === 'holdings' || !view;
  const showPositions = view === 'positions' || !view;

  useEffect(() => {
    const liveKeys = new Set(positions.filter((p: any) => num(p.quantity) !== 0).map(positionKey));
    setSelectedPos((current) => {
      const next = new Set([...current].filter((key) => liveKeys.has(key)));
      return next.size === current.size ? current : next;
    });
    if (expandedConvertId && !liveKeys.has(expandedConvertId)) setExpandedConvertId(null);
  }, [positions, expandedConvertId]);

  const handleOpenOrder = (p: any, initialSide: 'BUY' | 'SELL', initialQty: number) => {
    openOrderWindow({
      symbol: p.tradingsymbol,
      exchange: p.exchange || 'NSE',
      initialSide,
      initialQty,
      lastPrice: num(p.last_price),
      product: (p.product || 'MIS') as 'MIS' | 'CNC' | 'NRML',
    });
  };

  const filteredPositions = useMemo(() => {
    const query = posQuery.trim().toLowerCase();
    return query ? positions.filter((p: any) => `${p.tradingsymbol} ${p.exchange} ${p.product}`.toLowerCase().includes(query)) : positions;
  }, [positions, posQuery]);

  const sortedPositions = useMemo(() => {
    const rows = [...filteredPositions];
    if (!posSort.key || !posSort.dir) return rows;
    return rows.sort((a: any, b: any) => {
      const value = (p: any) => {
        if (posSort.key === 'chg') return num(p.quantity) === 0 || num(p.average_price) <= 0 ? 0 : (num(p.last_price) - num(p.average_price)) / num(p.average_price) * 100;
        return p[posSort.key];
      };
      const av = value(a); const bv = value(b);
      const result = typeof av === 'string' && typeof bv === 'string' ? av.localeCompare(bv) : num(av) - num(bv);
      return posSort.dir === 'asc' ? result : -result;
    });
  }, [filteredPositions, posSort]);

  const filteredHoldings = useMemo(() => {
    const query = holdQuery.trim().toLowerCase();
    const rows = holdings || [];
    return query ? rows.filter((h: any) => `${h.tradingsymbol} ${h.exchange}`.toLowerCase().includes(query)) : rows;
  }, [holdings, holdQuery]);

  const sortedHoldings = useMemo(() => {
    const rows = [...filteredHoldings];
    if (!holdSort.key || !holdSort.dir) return rows;
    return rows.sort((a: any, b: any) => {
      const value = (h: any) => {
        if (holdSort.key === 'curVal') return num(h.quantity) * num(h.last_price);
        if (holdSort.key === 'netChg') return num(h.average_price) ? (num(h.last_price) - num(h.average_price)) / num(h.average_price) * 100 : 0;
        if (holdSort.key === 'dayChg') return num(h.day_change_percentage);
        return h[holdSort.key];
      };
      const av = value(a); const bv = value(b);
      const result = typeof av === 'string' && typeof bv === 'string' ? av.localeCompare(bv) : num(av) - num(bv);
      return holdSort.dir === 'asc' ? result : -result;
    });
  }, [filteredHoldings, holdSort]);

  const toggleSort = (setter: React.Dispatch<React.SetStateAction<{ key: string; dir: 'asc' | 'desc' | '' }>>, key: string) => {
    setter((previous) => previous.key === key
      ? { key, dir: previous.dir === 'asc' ? 'desc' : previous.dir === 'desc' ? '' : 'asc' }
      : { key, dir: 'asc' });
  };

  const selectablePosIds = sortedPositions.filter((p: any) => num(p.quantity) !== 0).map(positionKey);
  const allVisibleSelected = selectablePosIds.length > 0 && selectablePosIds.every((key) => selectedPos.has(key));
  const togglePos = (key: string) => setSelectedPos((current) => {
    const next = new Set(current);
    next.has(key) ? next.delete(key) : next.add(key);
    return next;
  });
  const toggleAllPos = () => setSelectedPos((current) => {
    const next = new Set(current);
    if (allVisibleSelected) selectablePosIds.forEach((key) => next.delete(key));
    else selectablePosIds.forEach((key) => next.add(key));
    return next;
  });

  const exitSelected = async () => {
    const targets = positions.filter((p: any) => selectedPos.has(positionKey(p)) && num(p.quantity) !== 0);
    if (!targets.length) return;
    const preview = targets.length <= 3 ? targets.map((p: any) => p.tradingsymbol).join(', ') : `${targets.slice(0, 3).map((p: any) => p.tradingsymbol).join(', ')} +${targets.length - 3} more`;
    if (!window.confirm(`Exit ${targets.length} selected position${targets.length === 1 ? '' : 's'} (${preview}) at market price?`)) return;

    setExitingSelected(true);
    let skipped = 0;
    try {
      for (const target of targets) {
        const liveNet = queryClient.getQueryData<{ net: any[] }>(['kite-positions'])?.net ?? [];
        const live = liveNet.find((p: any) => positionKey(p) === positionKey(target));
        const liveQty = live ? num(live.quantity) : 0;
        if (!liveQty) { skipped += 1; continue; }
        try {
          await placeOrder.mutateAsync({
            tradingsymbol: target.tradingsymbol,
            exchange: target.exchange,
            transaction_type: liveQty > 0 ? 'SELL' : 'BUY',
            quantity: Math.abs(liveQty),
            order_type: 'MARKET',
            product: target.product,
            variety: 'regular',
            validity: 'DAY',
          });
        } catch {
          // usePlaceKiteOrder already reports the per-leg failure.
        }
      }
    } finally {
      setExitingSelected(false);
      setSelectedPos(new Set());
    }

    if (skipped) {
      notifyOrder({
        kind: 'info',
        title: 'Some positions were skipped',
        message: `Exited ${targets.length - skipped} of ${targets.length} selected position${targets.length === 1 ? '' : 's'} — ${skipped} ${skipped === 1 ? 'was' : 'were'} already closed or changed.`,
      });
    }
  };

  const totalPosPnl = positions.reduce((total: number, p: any) => total + num(p.pnl), 0);
  const totalHoldingsPnl = (holdings || []).reduce((total: number, h: any) => total + num(h.pnl), 0);
  const totalHoldingsDayPnl = (holdings || []).reduce((total: number, h: any) => total + num(h.day_change) * num(h.quantity), 0);
  const totalHoldingsVal = (holdings || []).reduce((total: number, h: any) => total + num(h.quantity) * num(h.last_price), 0);
  const totalHoldingsInvestment = (holdings || []).reduce((total: number, h: any) => total + num(h.quantity) * num(h.average_price), 0);

  const holdingsMoney=(value:number,fields:string[],plus=true)=>studio&&!(holdings||[]).every((row:any)=>fields.every(field=>observedNumber(row[field])!==null))?'—':formatMoney(value,plus);

  const downloadPositions = () => downloadCsv('positions.csv', toCsv(sortedPositions, [
    { header: 'Instrument', value: (p: any) => p.tradingsymbol },
    { header: 'Exchange', value: (p: any) => p.exchange },
    { header: 'Product', value: (p: any) => p.product },
    { header: 'Qty', value: (p: any) => num(p.quantity) },
    { header: 'Entry', value: (p: any) => num(p.average_price).toFixed(2) },
    { header: 'LTP', value: (p: any) => num(p.last_price).toFixed(2) },
    { header: 'P&L', value: (p: any) => num(p.pnl).toFixed(2) },
  ]));

  const downloadHoldings = () => downloadCsv('holdings.csv', toCsv(sortedHoldings, [
    { header: 'Instrument', value: (h: any) => h.tradingsymbol },
    { header: 'Exchange', value: (h: any) => h.exchange },
    { header: 'Qty', value: (h: any) => num(h.quantity) },
    { header: 'Avg Cost', value: (h: any) => num(h.average_price).toFixed(2) },
    { header: 'LTP', value: (h: any) => num(h.last_price).toFixed(2) },
    { header: 'Current Value', value: (h: any) => (num(h.quantity) * num(h.last_price)).toFixed(2) },
    { header: 'P&L', value: (h: any) => num(h.pnl).toFixed(2) },
  ]));

  return (
    <div className={`portfolio-pane${stellar ? ' st-trading-ledger' : ''}`}>
      <style>{`
        .portfolio-pane { width:100%; min-height:100%; box-sizing:border-box; padding:18px 24px 34px; color:${COLORS.text}; }
        .portfolio-pane * { box-sizing:border-box; }
        .portfolio-section { width:100%; max-width:1120px; margin:0 auto 34px; }
        .portfolio-toolbar { display:flex; justify-content:space-between; align-items:center; gap:18px; margin-bottom:14px; min-height:30px; }
        .portfolio-title { margin:0; font-size:17px; line-height:1.4; font-weight:400; color:${COLORS.text}; white-space:nowrap; }
        .portfolio-title span { color:${COLORS.muted}; }
        .portfolio-tools { display:flex; align-items:center; justify-content:flex-end; gap:13px; flex-wrap:wrap; }
        .portfolio-search { position:relative; }
        .portfolio-search svg { position:absolute; left:8px; top:50%; transform:translateY(-50%); color:${COLORS.muted}; pointer-events:none; }
        .portfolio-search input { width:128px; height:27px; padding:5px 8px 5px 27px; border:1px solid var(--k-border-strong-4); border-radius:3px; color:${COLORS.text}; background:var(--k-bg); outline:none; font:inherit; font-size:11px; }
        .portfolio-search input:focus { border-color:var(--k-faint-3); }
        .portfolio-table-scroll { width:100%; overflow-x:auto; scrollbar-gutter:stable; }
        .portfolio-table { width:100%; border-collapse:collapse; text-align:left; table-layout:fixed; }
        .portfolio-table tbody tr:hover { background:${COLORS.rowHover}; }
        .portfolio-table .pnl-column { background:${COLORS.pnlBg}; }
        .portfolio-row:hover .portfolio-content { visibility:hidden; }
        .portfolio-row:hover .portfolio-actions { display:flex !important; }
        .sort-header:hover { color:${COLORS.text} !important; }
        .sort-icon { opacity:0; color:${COLORS.muted}; font-size:9px; width:10px; text-align:center; }
        .sort-header:hover .sort-icon, .sort-icon.active { opacity:1; }
        .exchange-tag { margin-left:6px; font-size:9px; color:${COLORS.muted}; background:var(--k-surface-hover); padding:1px 4px; border-radius:2px; }
        .portfolio-total-row td { border-bottom:0 !important; border-top:1px solid ${COLORS.border}; padding-top:11px !important; padding-bottom:11px !important; }
        .day-history { border-top:1px solid ${COLORS.border}; margin-top:18px; }
        .day-history button { width:100%; border:0; background:transparent; padding:14px 0; color:${COLORS.text}; font:inherit; font-size:13px; text-align:left; cursor:pointer; display:flex; align-items:center; gap:6px; }
        .day-history-content { padding:0 0 14px; color:${COLORS.muted}; font-size:12px; }
        .breakdown-section { border-top:1px solid ${COLORS.border}; padding-top:18px; margin-top:0; }
        .breakdown-section h3 { margin:0 0 22px; font-size:13px; font-weight:400; color:${COLORS.text}; }
        .breakdown-list { display:flex; flex-direction:column; gap:10px; }
        .breakdown-row { display:grid; grid-template-columns:minmax(150px,230px) minmax(260px,1fr); align-items:center; min-height:12px; }
        .breakdown-label { padding-right:14px; text-align:right; color:var(--k-ink-5); font-size:9px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
        .breakdown-axis { position:relative; display:grid; grid-template-columns:1fr 1fr; height:8px; }
        .breakdown-zero { position:absolute; left:50%; top:-2px; bottom:-2px; width:1px; background:var(--kite-europe-border, #d8d8d8); transform:translateX(-.5px); }
        .breakdown-half { display:flex; align-items:center; }
        .breakdown-half.negative { justify-content:flex-end; }
        .breakdown-half.positive { justify-content:flex-start; }
        .breakdown-bar { height:6px; min-width:2px; }
        .breakdown-bar.negative { background:${COLORS.red}; }
        .breakdown-bar.positive { background:${COLORS.blue}; }
        .engine-details { max-width:1120px; margin:28px auto 0; border-top:1px solid ${COLORS.border}; padding-top:12px; }
        .engine-details summary { cursor:pointer; color:${COLORS.text}; font-size:13px; list-style:none; padding:6px 0; }
        .engine-details summary::-webkit-details-marker { display:none; }
        @media (max-width:900px) {
          .portfolio-pane { padding:14px 14px 28px; }
          .portfolio-toolbar { align-items:flex-start; }
          .portfolio-tools { gap:9px; }
          .breakdown-row { grid-template-columns:145px minmax(220px,1fr); }
        }
        @media (max-width:680px) {
          .portfolio-toolbar { flex-direction:column; align-items:stretch; }
          .portfolio-tools { justify-content:flex-start; }
          .portfolio-search input { width:150px; }
          .breakdown-row { grid-template-columns:110px minmax(190px,1fr); }
          .breakdown-label { font-size:8px; }
        }
      `}</style>

      {showPositions && (
        <section className="portfolio-section">
          <div className="portfolio-toolbar">
            <h2 className="portfolio-title">Positions <span>({positionResponse == null || positionsError ? '—' : positions.length})</span></h2>
            <div className="portfolio-tools">
              {selectedPos.size > 0 && (
                <button type="button" data-stellar-variant="danger" onClick={exitSelected} disabled={exitingSelected} style={{ background: COLORS.red, color: 'var(--k-bg)', border: 0, borderRadius: 'var(--sdl-radius-sm)', padding: '5px 11px', fontSize: 'var(--sdl-type-caption-size)', cursor: exitingSelected ? 'wait' : 'pointer', opacity: exitingSelected ? .65 : 1 }}>
                  {exitingSelected ? 'Exiting…' : `Exit Selected (${selectedPos.size})`}
                </button>
              )}
              <div className="portfolio-search"><SearchIcon /><input aria-label="Search positions" placeholder="Search" value={posQuery} onChange={(event) => setPosQuery(event.target.value)} /></div>
              <ToolbarLink disabled={positionResponse == null || !!positionsError} onClick={() => setAnalyticsView('positions')}>◉ Analyze</ToolbarLink>
              <ToolbarLink muted onClick={() => setSettingsOpen(true)}>⚙ Settings</ToolbarLink>
              <ToolbarLink disabled={positionResponse == null || !!positionsError} onClick={downloadPositions}>⇩ Download</ToolbarLink>
            </div>
          </div>

          <BrokerReadStatus label="positions" error={positionsError} hasData={positionResponse != null} retry={retryPositions} isFetching={fetchingPositions} />
          {!positions.length ? (!positionsError && positionResponse != null ? <div style={S.hint}>No open positions.</div> : null) : (
            <>
              <div className="portfolio-table-scroll">
                <table className="portfolio-table st-ledger-table" style={{ minWidth: 780 }}>
                  <colgroup><col style={{ width: 42 }} /><col style={{ width: 84 }} /><col style={{ width: '31%' }} /><col style={{ width: 82 }} /><col style={{ width: 94 }} /><col style={{ width: 94 }} /><col style={{ width: 118 }} /><col style={{ width: 88 }} /></colgroup>
                  <thead><tr>
                    <th style={{ ...S.th, textAlign: 'center', paddingLeft: 6, paddingRight: 6 }}><input aria-label="Select all visible positions" type="checkbox" checked={allVisibleSelected} onChange={toggleAllPos} disabled={!selectablePosIds.length} /></th>
                    <SortHeader label="Product" sortKey="product" currentSort={posSort} onSort={(key: string) => toggleSort(setPosSort, key)} style={S.th} />
                    <SortHeader label="Instrument" sortKey="tradingsymbol" currentSort={posSort} onSort={(key: string) => toggleSort(setPosSort, key)} style={S.th} />
                    <SortHeader label="Qty" sortKey="quantity" currentSort={posSort} onSort={(key: string) => toggleSort(setPosSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                    <SortHeader label="Entry" sortKey="average_price" currentSort={posSort} onSort={(key: string) => toggleSort(setPosSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                    <SortHeader label="LTP" sortKey="last_price" currentSort={posSort} onSort={(key: string) => toggleSort(setPosSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                    <SortHeader label="P&L" sortKey="pnl" currentSort={posSort} onSort={(key: string) => toggleSort(setPosSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                    <SortHeader label="Chg." sortKey="chg" currentSort={posSort} onSort={(key: string) => toggleSort(setPosSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                  </tr></thead>
                  <tbody>{sortedPositions.map((p: any) => {
                    const qty = num(p.quantity);
                    const key = positionKey(p);
                    const selected = selectedPos.has(key);
                    const chg = qty === 0 || num(p.average_price) <= 0 ? 0 : (num(p.last_price) - num(p.average_price)) / num(p.average_price) * 100;
                    return (
                      <tr key={key} className="portfolio-row" style={{ background: selected ? 'var(--kite-europe-selected-row, rgba(56,126,209,.05))' : undefined }}>
                        <td style={{ ...S.td, textAlign: 'center', paddingLeft: 6, paddingRight: 6 }}><input aria-label={`Select ${p.tradingsymbol} ${p.product}`} type="checkbox" checked={selected} disabled={!qty} onChange={() => togglePos(key)} title={!qty ? 'Already flat — nothing left to exit' : undefined} /></td>
                        <td style={S.td}><ProductPill product={p.product} /></td>
                        <td style={{ ...S.td, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}><InstrumentLabel symbol={p.tradingsymbol} /><span className="exchange-tag">{p.exchange}</span></td>
                        <td style={{ ...S.td, textAlign: 'right', color: qty > 0 ? COLORS.blue : qty < 0 ? COLORS.red : COLORS.muted }}>{qty}</td>
                        <td style={{ ...S.td, textAlign: 'right' }}>{num(p.average_price).toFixed(2)}</td>
                        <td style={{ ...S.td, textAlign: 'right' }}>{num(p.last_price).toFixed(2)}</td>
                        <td className="pnl-column" style={{ ...S.td, textAlign: 'right', color: pnlColor(num(p.pnl)) }}>{formatMoney(num(p.pnl))}</td>
                        <td style={{ ...S.td, textAlign: 'right', color: pnlColor(chg), position: 'relative' }}>
                          {expandedConvertId === key ? (
                            <div onClick={(event) => event.stopPropagation()} style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: 5 }}><ConvertControl p={p} /><button type="button" title="Close" onClick={() => setExpandedConvertId(null)} style={{ border: 0, background: 'transparent', padding: 0, color: COLORS.muted, cursor: 'pointer', fontSize: 'var(--sdl-type-callout-size)' }}>×</button></div>
                          ) : (
                            <><span className="portfolio-content">{chg.toFixed(2)}%</span><div className="portfolio-actions" style={{ position: 'absolute', right: 10, top: '50%', transform: 'translateY(-50%)', display: 'none', background: COLORS.rowHover, paddingLeft: 6, alignItems: 'center', whiteSpace: 'nowrap' }}>
                              <KiteActionButtons
                                onBuy={(event) => { event.stopPropagation(); handleOpenOrder(p, qty >= 0 ? 'BUY' : 'SELL', Math.abs(qty)); }} buyLabel="Add"
                                onSell={(event) => { event.stopPropagation(); handleOpenOrder(p, qty >= 0 ? 'SELL' : 'BUY', Math.abs(qty)); }} sellLabel="Exit"
                                onBasket={(event) => { event.stopPropagation(); if (!qty) return; addToBasket({ symbol: p.tradingsymbol, exchange: p.exchange, side: qty >= 0 ? 'SELL' : 'BUY', qty: Math.abs(qty), product: p.product, orderType: 'MARKET', price: 0, trigger: 0 }); }}
                              />
                              {!!qty && <button type="button" title={`Convert this ${p.product} position`} onClick={(event) => { event.stopPropagation(); setExpandedConvertId(key); }} style={{ border: 0, background: 'transparent', color: COLORS.muted, font: 'inherit', fontSize: 'var(--sdl-type-caption-size)', cursor: 'pointer', marginLeft: 5, padding: 0 }}>Convert</button>}
                            </div></>
                          )}
                        </td>
                      </tr>
                    );
                  })}</tbody>
                  <tfoot><tr className="portfolio-total-row"><td colSpan={5} /><td style={{ ...S.td, textAlign: 'right', fontSize: 'var(--sdl-type-footnote-size)' }}>Total P&amp;L</td><td className="pnl-column" style={{ ...S.td, textAlign: 'right', color: pnlColor(totalPosPnl), fontSize: 'var(--sdl-type-callout-size)' }}>{formatMoney(totalPosPnl)}</td><td /></tr></tfoot>
                </table>
              </div>

              <div className="day-history">
                <button type="button" onClick={() => setHistoryOpen((open) => !open)}>Day&apos;s history <span style={{ color: COLORS.muted, transform: historyOpen ? 'rotate(180deg)' : undefined }}>⌄</span></button>
                {historyOpen && <div className="day-history-content">The table already includes open and closed intraday legs returned by Kite, including realised P&amp;L rows with zero quantity.</div>}
              </div>
              <PositionBreakdown positions={positions} />
              <details className="engine-details su-engine-protection-disclosure" open={engineOpen} onToggle={(event) => setEngineOpen((event.currentTarget as HTMLDetailsElement).open)}><summary>Engine Positions <span style={{ color: COLORS.muted }}>{engineOpen ? '⌃' : '⌄'}</span></summary><EnginePositionsPane /></details>
            </>
          )}
        </section>
      )}

      {showHoldings && (
        <section className="portfolio-section">
          {stellar && <StellarSummary label="Holdings summary" items={[
            {label:'Invested',value:holdings == null || holdingsError ? '—' : holdingsMoney(totalHoldingsInvestment,['quantity','average_price'],false),detail:'Reported cost basis'},
            {label:'Current value',value:holdings == null || holdingsError ? '—' : holdingsMoney(totalHoldingsVal,['quantity','last_price'],false),detail:'Broker holding prices'},
            {label:"Day’s P&L",value:holdings == null || holdingsError ? '—' : holdingsMoney(totalHoldingsDayPnl,['quantity','day_change']),detail:'All holdings',tone:holdings == null || holdingsError ? 'neutral' : totalHoldingsDayPnl > 0 ? 'positive' : totalHoldingsDayPnl < 0 ? 'negative' : 'neutral'},
            {label:'Total P&L',value:holdings == null || holdingsError ? '—' : holdingsMoney(totalHoldingsPnl,['pnl']),detail:'Before charges',tone:holdings == null || holdingsError ? 'neutral' : totalHoldingsPnl > 0 ? 'positive' : totalHoldingsPnl < 0 ? 'negative' : 'neutral'},
          ]}/>}
          <div className="portfolio-toolbar st-ledger-toolbar">
            <h2 className="portfolio-title">Holdings <span>({holdings == null || holdingsError ? '—' : holdings.length})</span></h2>
            <div className="portfolio-tools">
              <div className="portfolio-search"><SearchIcon /><input aria-label="Search holdings" placeholder="Search" value={holdQuery} onChange={(event) => setHoldQuery(event.target.value)} /></div>
              {studio?<StudioOverflow label="Holdings actions">              <ToolbarLink disabled={holdings == null || !!holdingsError} onClick={() => setAnalyticsView('holdings')}>◉ Analyze</ToolbarLink>
              <ToolbarLink disabled={holdings == null || !!holdingsError} onClick={downloadHoldings}>⇩ Download</ToolbarLink>
              <AuthoriseHoldingsButton /><div className="su-holdings-sort"><label>Sort<select aria-label="Sort holdings" value={holdSort.key} onChange={event=>setHoldSort({key:event.target.value,dir:holdSort.dir||'asc'})}><option value="">Default</option>{[['tradingsymbol','Instrument'],['quantity','Quantity'],['average_price','Average cost'],['last_price','Last price'],['curVal','Value'],['pnl','P&L'],['netChg','Net change'],['dayChg','Day change']].map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label><button type="button" onClick={()=>setHoldSort(current=>({...current,dir:current.dir==='desc'?'asc':'desc'}))} disabled={!holdSort.key}>{holdSort.dir==='desc'?'Descending':'Ascending'}</button></div></StudioOverflow>:<>              <ToolbarLink disabled={holdings == null || !!holdingsError} onClick={() => setAnalyticsView('holdings')}>◉ Analyze</ToolbarLink>
              <ToolbarLink disabled={holdings == null || !!holdingsError} onClick={downloadHoldings}>⇩ Download</ToolbarLink>
              <AuthoriseHoldingsButton /></>}
            </div>
          </div>
          <BrokerReadStatus label="holdings" error={holdingsError} hasData={holdings != null} retry={retryHoldings} isFetching={fetchingHoldings} />
          {!holdings?.length ? (!holdingsError && holdings != null ? stellar ? <StellarEmpty icon="holdings" title="No equity holdings" detail="The connected broker has not reported equity holdings for this book."/> : <div style={S.hint}>No equity holdings.</div> : null) : (
            <div className="portfolio-table-scroll">
              <table className="portfolio-table st-ledger-table su-holdings-table" style={{ minWidth: 820 }}>
                <thead><tr>
                  <SortHeader label="Instrument" sortKey="tradingsymbol" currentSort={holdSort} onSort={(key: string) => toggleSort(setHoldSort, key)} style={S.th} />
                  <SortHeader label="Qty" sortKey="quantity" currentSort={holdSort} onSort={(key: string) => toggleSort(setHoldSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                  <SortHeader label="Avg. cost" sortKey="average_price" currentSort={holdSort} onSort={(key: string) => toggleSort(setHoldSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                  <SortHeader label="LTP" sortKey="last_price" currentSort={holdSort} onSort={(key: string) => toggleSort(setHoldSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                  <SortHeader label="Cur. val" sortKey="curVal" currentSort={holdSort} onSort={(key: string) => toggleSort(setHoldSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                  <SortHeader label="P&L" sortKey="pnl" currentSort={holdSort} onSort={(key: string) => toggleSort(setHoldSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                  <SortHeader label="Net chg." sortKey="netChg" currentSort={holdSort} onSort={(key: string) => toggleSort(setHoldSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                  <SortHeader label="Day chg." sortKey="dayChg" currentSort={holdSort} onSort={(key: string) => toggleSort(setHoldSort, key)} style={{ ...S.th, textAlign: 'right' }} />
                </tr></thead>
                <tbody>{stellar && !sortedHoldings.length && <tr><td colSpan={8}><StellarEmpty title="No matching holdings" detail="Try another symbol or clear your search." action={<button type="button" className="st-button" onClick={() => setHoldQuery('')}>Clear search</button>}/></td></tr>}{sortedHoldings.map((h: any, index: number) => {
                  const pnl = num(h.pnl);
                  const currentValue = num(h.quantity) * num(h.last_price);
                  const netChange = num(h.average_price) ? (num(h.last_price) - num(h.average_price)) / num(h.average_price) * 100 : 0;
                  const dayChangePct = num(h.day_change_percentage);
                  return (
                    <tr key={`${h.exchange}:${h.tradingsymbol}:${index}`} className="portfolio-row su-holdings-row">
                      <td data-label="Instrument" style={{ ...S.td, whiteSpace: 'nowrap' }}><InstrumentLabel symbol={h.tradingsymbol} /><span className="exchange-tag">{h.exchange}</span>{num(h.t1_quantity) > 0 && <span title={`${num(h.t1_quantity)} shares are not settled`} style={{ marginLeft: 6, fontSize: 'var(--sdl-type-caption-size)', color: 'var(--kite-europe-warning, #f57c00)', background: 'var(--kite-europe-warning-bg, rgba(245,124,0,.09))', padding: '1px 4px', borderRadius: 'var(--sdl-radius-sm)' }}>T1: {num(h.t1_quantity)}</span>}</td>
                      <td data-label="Quantity" style={{ ...S.td, textAlign: 'right' }}>{studio?financialFigure(h.quantity):num(h.quantity)}</td>
                      <td data-label="Average cost" style={{ ...S.td, textAlign: 'right' }}>{studio?financialFigure(h.average_price):num(h.average_price).toFixed(2)}</td>
                      <td data-label="LTP" style={{ ...S.td, textAlign: 'right' }}>{studio?financialFigure(h.last_price):num(h.last_price).toFixed(2)}</td>
                      <td data-label="Current value" style={{ ...S.td, textAlign: 'right' }}>{studio&&(observedNumber(h.quantity)===null||observedNumber(h.last_price)===null)?'—':currentValue.toFixed(2)}</td>
                      <td data-label="P&L" className="pnl-column" style={{ ...S.td, textAlign: 'right', color: pnlColor(pnl) }}>{studio&&observedNumber(h.pnl)===null?'—':formatMoney(pnl)}</td>
                      <td data-label="Net change" style={{ ...S.td, textAlign: 'right', color: pnlColor(netChange) }}>{studio&&(observedNumber(h.last_price)===null||observedNumber(h.average_price)===null||observedNumber(h.average_price)===0)?'—':`${netChange.toFixed(2)}%`}</td>
                      <td data-label="Day change" style={{ ...S.td, textAlign: 'right', color: pnlColor(dayChangePct), position: 'relative' }}><span className="portfolio-content">{studio&&observedNumber(h.day_change_percentage)===null?'—':`${dayChangePct.toFixed(2)}%`}</span><div className="portfolio-actions" style={{ position: 'absolute', right: 10, top: '50%', transform: 'translateY(-50%)', display: 'none', background: COLORS.rowHover, paddingLeft: 6 }}><KiteActionButtons onBuy={(event) => { event.stopPropagation(); handleOpenOrder(h, 'BUY', num(h.quantity)); }} buyLabel="Add" onSell={(event) => { event.stopPropagation(); handleOpenOrder(h, 'SELL', Math.max(0, num(h.quantity) - num(h.t1_quantity))); }} sellLabel="Exit" onBasket={(event) => { event.stopPropagation(); const qty = Math.max(0, num(h.quantity) - num(h.t1_quantity)); if (!qty) return; addToBasket({ symbol: h.tradingsymbol, exchange: h.exchange, side: 'SELL', qty, product: h.product || 'CNC', orderType: 'MARKET', price: 0, trigger: 0 }); }} /></div></td>
                    </tr>
                  );
                })}</tbody>
              </table>
              <div className="portfolio-totals" style={{ display: 'flex', justifyContent: 'flex-end', flexWrap: 'wrap', gap: 24, padding: '13px 12px', borderTop: `1px solid ${COLORS.border}`, fontSize: 'var(--sdl-type-footnote-size)' }}>
                <span><span style={{ color: COLORS.muted, marginRight: 7 }}>Total investment</span>{holdingsMoney(totalHoldingsInvestment,['quantity','average_price'],false)}</span>
                <span><span style={{ color: COLORS.muted, marginRight: 7 }}>Current value</span>{holdingsMoney(totalHoldingsVal,['quantity','last_price'],false)}</span>
                <span style={{ color: pnlColor(totalHoldingsDayPnl) }}><span style={{ color: COLORS.muted, marginRight: 7 }}>Day&apos;s P&amp;L</span>{holdingsMoney(totalHoldingsDayPnl,['quantity','day_change'])}</span>
                <span style={{ color: pnlColor(totalHoldingsPnl) }}><span style={{ color: COLORS.muted, marginRight: 7 }}>Total P&amp;L</span>{holdingsMoney(totalHoldingsPnl,['pnl'])}</span>
              </div>
            </div>
          )}
          <AuctionsSection />
        </section>
      )}

      {analyticsView && <KitePortfolioAnalyticsModal view={analyticsView} positions={sortedPositions} holdings={sortedHoldings} onClose={() => setAnalyticsView(null)} />}
      {settingsOpen && <KiteSettingsPopover onClose={() => setSettingsOpen(false)} />}
    </div>
  );
}
