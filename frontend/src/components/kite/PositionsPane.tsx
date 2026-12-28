import {financialFigure,observedNumber} from '../../control/format';
import {StellarPositionDepth} from '../stellar/StellarPositionDepth';
import {StellarActionMenu, type StellarMenuAction} from '../stellar/StellarActionMenu';
import {useStellarTheme} from '../stellar/useStellarTheme';
import {StellarSummary, StellarSnapshot, StellarToolbar, StellarDialog} from '../stellar/StellarWorkspaceUI';
import {StellarEmpty} from '../stellar/StellarUI';
import {formatInstrument} from '../../lib/instrument';
import {BrokerReadStatus} from './BrokerReadStatus';
import { fmtPnl } from '../../lib/format';
import React, { useEffect, useMemo, useState, useRef, useId } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import {
  useConvertKitePosition,
  useKiteAccounts,
  useKiteLtp,
  useKitePositions,
  useKiteQuote,
  useKiteWatchlist,
  usePlaceKiteOrder,
} from '../../hooks/useKite';
import { useOrderWindowStore } from '../../store/useOrderWindowStore';
import { useKiteBasketStore } from '../../store/useKiteBasketStore';
import { notifyOrder } from '../../store/useKiteNotifications';
import { downloadCsv, toCsv } from '../../utils/csvExport';
import { InstrumentLabel } from './InstrumentLabel';
import { KitePortfolioAnalyticsModal } from './KitePortfolioAnalyticsModal';
import { KiteSettingsPopover } from './KiteSettingsPopover';
import { EnginePositionsPane } from './EnginePositionsPane';
import type { InstrumentTab } from './InstrumentPane';

const C = {
  text: 'var(--k-text)', muted: 'var(--k-dim)', border: 'var(--kite-europe-border, #ededed)', hover: 'var(--k-surface-2)',
  blue: 'var(--k-blue-kite)', green: 'var(--k-green)', red: 'var(--k-red)',
};

const EMPTY_POSITIONS: any[] = [];
const num = (v: unknown) => Number(v ?? 0);
const keyOf = (p: any) => `${p.exchange}:${p.tradingsymbol}:${p.product || ''}`;
const money = (v: number) => fmtPnl(v);
const color = (v: number) => v > 0 ? C.green : v < 0 ? C.red : C.muted;

function ProductPill({ product }: { product: string }) {
  if(!product)return null;
  const style = product === 'NRML'
    ? { background: 'var(--kite-europe-product-nrml-bg, rgba(200,86,162,.10))', color: 'var(--kite-europe-product-nrml-ink, #c856a2)' }
    : product === 'MIS'
      ? { background: 'var(--kite-europe-product-mis-bg, rgba(56,126,209,.10))', color: C.blue }
      : { background: 'var(--k-surface-hover)', color: C.muted };
  return <span className="st-product-badge" style={{ ...style, padding: '2px 7px', borderRadius: 'var(--sdl-radius-sm)', fontSize: 'var(--sdl-type-caption-size)', fontWeight: 500 }}>{product}</span>;
}

function ConvertInline({ position, onClose }: { position: any; onClose: () => void }) {
  const convert = useConvertKitePosition();
  const options = ['MIS', 'CNC', 'NRML'].filter((x) => x !== position.product);
  const max = Math.abs(num(position.quantity));
  const [qty, setQty] = useState(max);
  const [target, setTarget] = useState(options[0] || 'NRML');
  useEffect(() => setQty(max), [max]);
  const invalid = !Number.isFinite(qty) || qty < 1 || qty > max;
  return (
    <div style={{ display: 'flex', gap: 5, alignItems: 'center', justifyContent: 'flex-end' }} onClick={(e) => e.stopPropagation()}>
      <input aria-label="Convert quantity" type="number" min={1} max={max} value={qty} onChange={(e) => setQty(Number(e.target.value))} style={{ width: 48, padding: '3px 5px', border: `1px solid ${C.border}`, borderRadius: 'var(--sdl-radius-sm)', fontSize: 'var(--sdl-type-caption-size)' }} />
      <select aria-label="Convert target product" value={target} onChange={(e) => setTarget(e.target.value)} style={{ padding: '3px 5px', border: `1px solid ${C.border}`, borderRadius: 'var(--sdl-radius-sm)', fontSize: 'var(--sdl-type-caption-size)' }}>
        {options.map((x) => <option key={x}>{x}</option>)}
      </select>
      <button type="button" disabled={invalid || convert.isPending} onClick={() => convert.mutate({ tradingsymbol: position.tradingsymbol, exchange: position.exchange, transaction_type: num(position.quantity) > 0 ? 'BUY' : 'SELL', position_type: 'day', quantity: qty, old_product: position.product, new_product: target })} style={{ border: 0, background: 'transparent', color: invalid ? 'var(--k-faint-2)' : C.blue, fontSize: 'var(--sdl-type-caption-size)', cursor: invalid ? 'not-allowed' : 'pointer' }}>{convert.isPending ? '…' : 'convert'}</button>
      <button type="button" title="Close" onClick={onClose} style={{ border: 0, background: 'transparent', color: C.muted, fontSize: 'var(--sdl-type-callout-size)', cursor: 'pointer' }}>×</button>
    </div>
  );
}

function PositionInfo({ position, onClose, updatedAt = 0, error }: { position: any; onClose: () => void; updatedAt?: number; error?: unknown }) {
  const stellar = useStellarTheme();
  const sym = `${position.exchange}:${position.tradingsymbol}`;
  const { data, isLoading:quoteLoading, error:quoteError, isFetching:quoteFetching, dataUpdatedAt:quoteUpdatedAt = 0, refetch:retryQuote } = useKiteQuote([sym], true, 5_000, 'full');
  const q: any = data?.[sym];
  if (stellar) return <StellarDialog title={formatInstrument(position.tradingsymbol)} caption={`${position.exchange} · ${position.product}`} onClose={onClose}>
    <div className="st-detail-snapshot"><StellarSnapshot updatedAt={updatedAt} hasData error={error}/></div>
    <dl className="st-detail-facts">
      <div><dt>Quantity</dt><dd>{position.quantity}</dd></div><div><dt>Average entry</dt><dd>{financialFigure(position.average_price)}</dd></div>
      <div><dt>Last price</dt><dd>{financialFigure(position.last_price)}</dd></div><div><dt>Gross P&amp;L</dt><dd style={{color:color(num(position.pnl))}}>{money(num(position.pnl))}</dd></div>
      <div><dt>Position</dt><dd>{observedNumber(position.quantity)===null?'Unknown':num(position.quantity) !== 0 ? 'Open' : 'Closed'}</dd></div><div><dt>Day range</dt><dd>{q?.ohlc ? `${num(q.ohlc.low).toFixed(2)} – ${num(q.ohlc.high).toFixed(2)}` : 'Unavailable'}</dd></div>
    </dl><StellarPositionDepth quote={q} loading={quoteLoading} error={quoteError} fetching={quoteFetching} updatedAt={quoteUpdatedAt} retry={retryQuote}/><p className="st-ledger-note">P&amp;L is before charges. Quote availability follows the connected broker.</p>
  </StellarDialog>;
  return (
    <>
      <div onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'var(--kite-europe-backdrop-soft, rgba(0,0,0,.08))', zIndex: 1200 }} />
      <div style={{ position: 'fixed', top: 90, left: '50%', transform: 'translateX(-50%)', width: 430, maxWidth: '92vw', background: 'var(--k-bg)', boxShadow: 'var(--kite-europe-shadow-xl, 0 10px 35px rgba(0,0,0,.25))', zIndex: 1201, borderRadius: 'var(--sdl-radius-sm)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', padding: '14px 16px', borderBottom: `1px solid ${C.border}` }}><strong style={{ fontSize: 'var(--sdl-type-callout-size)' }}><InstrumentLabel symbol={position.tradingsymbol} /></strong><button onClick={onClose} style={{ border: 0, background: 'transparent', cursor: 'pointer' }}>✕</button></div>
        <div style={{ padding: 16, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, fontSize: 'var(--sdl-type-footnote-size)' }}>
          <span>Product</span><b>{position.product}</b><span>Qty</span><b>{position.quantity}</b><span>Entry</span><b>{financialFigure(position.average_price)}</b><span>LTP</span><b>{financialFigure(position.last_price)}</b><span>P&amp;L</span><b style={{ color: color(num(position.pnl)) }}>{money(num(position.pnl))}</b><span>Open</span><b>{num(position.quantity) !== 0 ? 'Yes' : 'No'}</b>
          {q?.ohlc && <><span>Day range</span><b>{num(q.ohlc.low).toFixed(2)} – {num(q.ohlc.high).toFixed(2)}</b></>}
        </div>
      </div>
    </>
  );
}

export function PositionsPane({ onOpenInstrument }: { onOpenInstrument?: (symbol: string, tab: InstrumentTab | 'chart' | 'option-chain') => void }) {
  const stellar = useStellarTheme();
  const { data: response, error, refetch, isFetching, dataUpdatedAt = 0 } = useKitePositions(true);
  const brokerRows = response?.net ?? EMPTY_POSITIONS;
  const symbols = useMemo(() => Array.from(new Set(brokerRows.map((p: any) => `${p.exchange}:${p.tradingsymbol}`))), [brokerRows]);
  const { data: ltp } = useKiteLtp(symbols, symbols.length > 0);
  const rows = useMemo(() => brokerRows.map((p: any) => {
    const live = num(ltp?.[`${p.exchange}:${p.tradingsymbol}`]?.last_price);
    if (live <= 0) return p;
    return { ...p, last_price: live, pnl: num(p.pnl) + (live - num(p.last_price)) * num(p.quantity) * (num(p.multiplier) || 1) };
  }), [brokerRows, ltp]);

  const openRows = useMemo(() => rows.filter((p: any) => num(p.quantity) !== 0), [rows]);
  const closedRows = useMemo(() => rows.filter((p: any) => num(p.quantity) === 0), [rows]);
  const { openOrderWindow } = useOrderWindowStore();
  const addToBasket = useKiteBasketStore((s) => s.add);
  const watch = useKiteWatchlist();
  const qc = useQueryClient();
  const place = usePlaceKiteOrder();

  const [query, setQuery] = useState('');
  const [menu, setMenu] = useState<{ key: string; top: number; left: number; focus?: 'first' | 'last' } | null>(null);
  const menuAnchor = useRef<HTMLButtonElement | null>(null);
  const menuId = useId();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [convertKey, setConvertKey] = useState<string | null>(null);
  // Product conversion is refused (423) for a live account — it can extend intraday exposure
  // outside canonical execution — so it is offered only to an account that says it is paper.
  const { data: accountList } = useKiteAccounts();
  const activeAccount = accountList?.accounts?.find((a) => a.id === accountList.active_id);
  const canConvert = activeAccount?.is_paper === true;
  const [info, setInfo] = useState<any | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [analyticsOpen, setAnalyticsOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [engineOpen, setEngineOpen] = useState(false);
  const [exiting, setExiting] = useState(false);

  useEffect(() => {
    if (stellar) return;
    const close = () => setMenu(null);
    window.addEventListener('click', close);
    return () => window.removeEventListener('click', close);
  }, [stellar]);

  useEffect(() => {
    const live = new Set(openRows.map(keyOf));
    setSelected((current) => new Set([...current].filter((x) => live.has(x))));
    if (convertKey && !live.has(convertKey)) setConvertKey(null);
  }, [openRows, convertKey]);

  const owner = useRef({client:qc, accountId:accountList?.active_id});
  useEffect(() => {
    const previous = owner.current;
    owner.current = {client:qc,accountId:accountList?.active_id};
    if (!stellar || (previous.client === qc && previous.accountId === accountList?.active_id)) return;
    setMenu(null);setInfo(null);setConvertKey(null);setSelected(new Set());setAnalyticsOpen(false);
  }, [stellar, qc, accountList?.active_id]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? rows.filter((p: any) => `${p.tradingsymbol} ${p.exchange} ${p.product}`.toLowerCase().includes(q)) : rows;
  }, [rows, query]);

  const openOrder = (p: any, side: 'BUY' | 'SELL', qty = Math.max(1, Math.abs(num(p.quantity)))) => openOrderWindow({ symbol: p.tradingsymbol, exchange: p.exchange, initialSide: side, initialQty: qty, lastPrice: num(p.last_price), product: p.product });
  const totalPnl = rows.reduce((sum: number, p: any) => sum + num(p.pnl), 0);
  const selectable = filtered.filter((p: any) => num(p.quantity) !== 0).map(keyOf);
  const allSelected = selectable.length > 0 && selectable.every((x) => selected.has(x));
  const toggleAll = () => setSelected((current) => {
    const next = new Set(current);
    if (allSelected) selectable.forEach((x) => next.delete(x)); else selectable.forEach((x) => next.add(x));
    return next;
  });

  const exitSelected = async () => {
    const targets = openRows.filter((p: any) => selected.has(keyOf(p)));
    if (!targets.length || !window.confirm(`Exit ${targets.length} selected position${targets.length === 1 ? '' : 's'} at market price?`)) return;
    setExiting(true);
    // Every selected exit is attempted: one refusal must not leave the rest open.
    const failed: string[] = [];
    try {
      for (const p of targets) {
        const live = (qc.getQueryData<{ net: any[] }>(['kite-positions'])?.net ?? []).find((x: any) => keyOf(x) === keyOf(p));
        const qty = num(live?.quantity);
        if (!qty) continue;
        try {
          await place.mutateAsync({ tradingsymbol: p.tradingsymbol, exchange: p.exchange, transaction_type: qty > 0 ? 'SELL' : 'BUY', quantity: Math.abs(qty), order_type: 'MARKET', product: p.product, variety: 'regular', validity: 'DAY' });
        } catch (error: any) {
          failed.push(`${p.tradingsymbol}: ${error?.message || 'refused'}`);
        }
      }
      if (failed.length) {
        notifyOrder({ kind: 'error', title: `${failed.length} of ${targets.length} exits failed`, message: failed.join('; ') });
      }
    } finally {
      setExiting(false);
      // Keep the failed rows selected so the retry is one click.
      setSelected(new Set(targets.filter((p: any) => failed.some((f) => f.startsWith(`${p.tradingsymbol}:`))).map(keyOf)));
    }
  };

  const menuPosition = menu ? rows.find((p: any) => keyOf(p) === menu.key) : null;
  const visibleMenuPosition = menuPosition && (!stellar || (num(menuPosition.quantity) !== 0 && filtered.some((p: any) => keyOf(p) === menu!.key))) ? menuPosition : null;
  const infoPosition = stellar && info ? rows.find((p: any) => keyOf(p) === keyOf(info)) : info;
  useEffect(() => {if (stellar && menu && !visibleMenuPosition) setMenu(null);}, [stellar, menu, visibleMenuPosition]);
  useEffect(() => {if (stellar && info && !infoPosition) setInfo(null);}, [stellar, info, infoPosition]);
  const addToWatch = (p: any) => watch.add({ symbol: `${p.exchange}:${p.tradingsymbol}`, token: num(p.instrument_token), name: p.tradingsymbol, sub: `${p.exchange} · ${p.product} position` });
  const download = () => downloadCsv('positions.csv', toCsv(rows, [
    { header: 'Status', value: (p: any) => num(p.quantity) !== 0 ? 'OPEN' : 'CLOSED' },
    { header: 'Instrument', value: (p: any) => p.tradingsymbol }, { header: 'Exchange', value: (p: any) => p.exchange },
    { header: 'Product', value: (p: any) => p.product }, { header: 'Qty', value: (p: any) => p.quantity },
    { header: 'Entry', value: (p: any) => num(p.average_price).toFixed(2) }, { header: 'LTP', value: (p: any) => num(p.last_price).toFixed(2) },
    { header: 'P&L', value: (p: any) => num(p.pnl).toFixed(2) },
  ]));

  const menuActions: StellarMenuAction[] = visibleMenuPosition ? [
    {id:'exit',label:'Exit',icon:'activity',onSelect:() => openOrder(visibleMenuPosition,num(visibleMenuPosition.quantity) > 0 ? 'SELL' : 'BUY')},
    {id:'add',label:'Add',icon:'plus',onSelect:() => openOrder(visibleMenuPosition,num(visibleMenuPosition.quantity) > 0 ? 'BUY' : 'SELL')},
    ...(canConvert ? [{id:'convert',label:'Convert',icon:'layers',onSelect:() => setConvertKey(keyOf(visibleMenuPosition))}] : []),
    {id:'info',label:'Info',icon:'info',onSelect:() => setInfo(visibleMenuPosition)},
    {id:'chart',label:'Chart',icon:'chart',separatorBefore:true,disabled:!onOpenInstrument,onSelect:() => onOpenInstrument?.(`${visibleMenuPosition.exchange}:${visibleMenuPosition.tradingsymbol}`,'chart')},
    {id:'chain',label:'Option chain',icon:'layers',disabled:!onOpenInstrument,onSelect:() => onOpenInstrument?.(`${visibleMenuPosition.exchange}:${visibleMenuPosition.tradingsymbol}`,'option-chain')},
    {id:'depth',label:'Market depth',icon:'list',onSelect:() => setInfo(visibleMenuPosition)},
    {id:'watch',label:'Add to marketwatch',icon:'eye',separatorBefore:true,onSelect:() => addToWatch(visibleMenuPosition)},
    {id:'basket',label:'Add to basket',icon:'layers',onSelect:() => addToBasket({symbol:visibleMenuPosition.tradingsymbol,exchange:visibleMenuPosition.exchange,side:num(visibleMenuPosition.quantity) > 0 ? 'SELL' : 'BUY',qty:Math.abs(num(visibleMenuPosition.quantity)),product:visibleMenuPosition.product,orderType:'MARKET',price:0,trigger:0})},
    {id:'technicals',label:'Technicals',icon:'activity',disabled:!onOpenInstrument,onSelect:() => onOpenInstrument?.(`${visibleMenuPosition.exchange}:${visibleMenuPosition.tradingsymbol}`,'chart')},
  ] : [];

  const th: React.CSSProperties = { padding: '10px 10px', borderBottom: `1px solid ${C.border}`, color: C.muted, fontSize: 'var(--sdl-type-caption-size)', fontWeight: 400, textAlign: 'left', whiteSpace: 'nowrap' };
  const td: React.CSSProperties = { padding: '9px 10px', borderBottom: `1px solid ${C.border}`, color: C.text, fontSize: 'var(--sdl-type-footnote-size)', verticalAlign: 'middle' };

  return (
    <div className={`positions-page${stellar ? ' st-trading-ledger' : ''}`} style={{ padding: '18px 24px 32px', width: '100%', boxSizing: 'border-box' }}>
      <style>{`
        .pos-row:hover{background:${C.hover}} .pos-more{opacity:0}.pos-row:hover .pos-more{opacity:1}
        .pos-menu-item{padding:8px 12px;font-size:12px;display:flex;align-items:center;gap:9px;cursor:pointer;color:${C.text}}
        .pos-menu-item:hover{background:var(--k-surface-4)}.pos-menu-item.disabled{color:var(--k-faint-2);cursor:not-allowed}.pos-menu-sep{height:1px;background:${C.border};margin:4px 0}
      `}</style>
      <div className="st-ledger-inner" style={{ maxWidth: 1120, margin: '0 auto' }}>
        {stellar ? <>
          <StellarSummary label="Position summary" items={[
            {label:'Gross P&L',value:response == null || error ? '—' : money(totalPnl),detail:'All positions · before charges',tone:response == null || error ? 'neutral' : totalPnl > 0 ? 'positive' : totalPnl < 0 ? 'negative' : 'neutral'},
            {label:'Open positions',value:response == null || error ? '—' : openRows.length,detail:'Non-zero quantity'},
            {label:'Closed positions',value:response == null || error ? '—' : closedRows.length,detail:'Included in this snapshot'},
          ]}/>
          <div className="st-ledger-context"><StellarSnapshot updatedAt={dataUpdatedAt} hasData={response != null} error={error} fetching={isFetching}/></div>
          <StellarToolbar title="Position ledger" count={response == null || error ? '—' : rows.length}>
            {selected.size > 0 && <button data-stellar-variant="danger" disabled={exiting} onClick={exitSelected} style={{ border: 0, borderRadius: 'var(--sdl-radius-sm)', background: C.red, color: 'var(--k-bg)', padding: '5px 10px', fontSize: 'var(--sdl-type-caption-size)', cursor: exiting ? 'wait' : 'pointer' }}>{exiting ? 'Exiting…' : `Exit Selected (${selected.size})`}</button>}
            <input name="position-search" aria-label="Search positions" placeholder="Search" value={query} onChange={(e) => setQuery(e.target.value)} style={{ width: 125, height: 27, border: `1px solid ${C.border}`, borderRadius: 'var(--sdl-radius-sm)', padding: '4px 8px', fontSize: 'var(--sdl-type-caption-size)' }} />
            <button disabled={response == null || !!error} onClick={() => setAnalyticsOpen(true)} style={{ border: 0, background: 'transparent', color: response == null || error ? C.muted : C.blue, fontSize: 'var(--sdl-type-caption-size)', cursor: response == null || error ? 'not-allowed' : 'pointer' }}>Analyze</button>
            <button onClick={() => setSettingsOpen(true)} style={{ border: 0, background: 'transparent', color: C.muted, fontSize: 'var(--sdl-type-caption-size)', cursor: 'pointer' }}>Settings</button>
            <button disabled={response == null || !!error} onClick={download} style={{ border: 0, background: 'transparent', color: response == null || error ? C.muted : C.blue, fontSize: 'var(--sdl-type-caption-size)', cursor: response == null || error ? 'not-allowed' : 'pointer' }}>Download</button>
          </StellarToolbar>
        </> : <>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, marginBottom: 14, flexWrap: 'wrap' }}>
          <h2 style={{ margin: 0, fontSize: 'var(--sdl-type-title-size)', fontWeight: 400 }}>Positions <span style={{ color: C.muted }}>({response == null || error ? '—' : rows.length})</span> <span style={{ color: response == null || error ? C.muted : C.green, fontSize: 'var(--sdl-type-caption-size)', marginLeft: 7 }}>{response == null || error ? 'Exposure unknown' : `${openRows.length} open`}</span></h2>
          <div style={{ display: 'flex', alignItems: 'center', gap: 11, flexWrap: 'wrap' }}>
            {selected.size > 0 && <button disabled={exiting} onClick={exitSelected} style={{ border: 0, borderRadius: 'var(--sdl-radius-sm)', background: C.red, color: 'var(--k-bg)', padding: '5px 10px', fontSize: 'var(--sdl-type-caption-size)', cursor: exiting ? 'wait' : 'pointer' }}>{exiting ? 'Exiting…' : `Exit Selected (${selected.size})`}</button>}
            <input name="position-search" aria-label="Search positions" placeholder="Search" value={query} onChange={(e) => setQuery(e.target.value)} style={{ width: 125, height: 27, border: `1px solid ${C.border}`, borderRadius: 'var(--sdl-radius-sm)', padding: '4px 8px', fontSize: 'var(--sdl-type-caption-size)' }} />
            <button disabled={response == null || !!error} onClick={() => setAnalyticsOpen(true)} style={{ border: 0, background: 'transparent', color: response == null || error ? C.muted : C.blue, fontSize: 'var(--sdl-type-caption-size)', cursor: response == null || error ? 'not-allowed' : 'pointer' }}>Analyze</button>
            <button onClick={() => setSettingsOpen(true)} style={{ border: 0, background: 'transparent', color: C.muted, fontSize: 'var(--sdl-type-caption-size)', cursor: 'pointer' }}>Settings</button>
            <button disabled={response == null || !!error} onClick={download} style={{ border: 0, background: 'transparent', color: response == null || error ? C.muted : C.blue, fontSize: 'var(--sdl-type-caption-size)', cursor: response == null || error ? 'not-allowed' : 'pointer' }}>Download</button>
          </div>
        </div>
        </>}


        <BrokerReadStatus label="positions" error={error} hasData={response != null} retry={refetch} isFetching={isFetching} />
        {response != null && (!stellar || !error || rows.length > 0) && <>
        <div className="st-ledger-scroll" tabIndex={0} role="region" aria-label="Positions table" style={{ overflowX: 'auto' }}>
          <table className="st-ledger-table" style={{ width: '100%', minWidth: 790, borderCollapse: 'collapse', tableLayout: 'fixed' }}>
            <colgroup><col data-col="sel" style={{ width: 38 }} /><col data-col="product" style={{ width: 76 }} /><col data-col="inst" style={{ width: '31%' }} /><col data-col="qty" style={{ width: 74 }} /><col data-col="entry" style={{ width: 88 }} /><col data-col="ltp" style={{ width: 88 }} /><col data-col="pnl" style={{ width: 110 }} /><col data-col="chg" style={{ width: 82 }} /><col data-col="more" style={{ width: 30 }} /></colgroup>
            <thead><tr><th data-col="sel" style={{ ...th, textAlign: 'center' }}><input type="checkbox" aria-label="Select all open positions" checked={allSelected} onChange={toggleAll} disabled={!selectable.length} /></th><th data-col="product" style={th}>Product</th><th data-col="inst" style={th}>Instrument</th><th data-col="qty" style={{ ...th, textAlign: 'right' }}>Qty</th><th data-col="entry" style={{ ...th, textAlign: 'right' }}>Entry</th><th data-col="ltp" style={{ ...th, textAlign: 'right' }}>LTP</th><th data-col="pnl" style={{ ...th, textAlign: 'right', background: 'var(--k-surface-5)' }}>P&amp;L</th><th data-col="chg" style={{ ...th, textAlign: 'right' }}>Chg.</th><th data-col="more" style={th}><span className="st-sr-only">Actions</span></th></tr></thead>
            <tbody>{stellar && !filtered.length && <tr><td colSpan={9}><StellarEmpty icon="activity" title={query.trim() ? 'No matching positions' : 'No positions in this book'} detail={query.trim() ? 'Try a different instrument or clear your search.' : 'Broker positions appear here when the connected account reports them.'} action={query.trim() ? <button type="button" className="st-button" onClick={() => setQuery('')}>Clear search</button> : undefined}/></td></tr>}{filtered.map((p: any) => {
              const qty = num(p.quantity); const open = qty !== 0; const k = keyOf(p); const selectedRow = selected.has(k);
              const chg = open && num(p.average_price) > 0 ? (num(p.last_price) - num(p.average_price)) / num(p.average_price) * 100 : 0;
              return <tr key={k} className="pos-row" style={{ background: selectedRow ? 'var(--kite-europe-selected-row, rgba(56,126,209,.05))' : undefined, opacity: open ? 1 : .82 }}>
                <td data-label="Selection" data-col="sel" style={{ ...td, textAlign: 'center' }}><input type="checkbox" aria-label={`Select ${p.tradingsymbol}${p.product?` ${p.product}`:''}`} checked={selectedRow} disabled={!open} onChange={() => setSelected((current) => { const next = new Set(current); next.has(k) ? next.delete(k) : next.add(k); return next; })} title={!open ? 'Closed position' : undefined} /></td>
                <td data-label="Product" data-col="product" style={td}><ProductPill product={p.product} /></td>
                <td data-label="Instrument" data-col="inst" title={`${p.tradingsymbol} ${p.exchange}${open ? '' : ' (closed)'}`} style={{ ...td, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}><InstrumentLabel symbol={p.tradingsymbol} /><span style={{ marginLeft: 6, fontSize: 'var(--sdl-type-caption-size)', color: C.muted, background: 'var(--k-surface-hover)', padding: '1px 4px', borderRadius: 'var(--sdl-radius-sm)' }}>{p.exchange}</span>{!open && <span style={{ marginLeft: 6, fontSize: 'var(--sdl-type-caption-size)', color: C.muted }}>CLOSED</span>}</td>
                <td data-label="Quantity" data-col="qty" style={{ ...td, textAlign: 'right', color: open ? C.blue : C.muted }}>{qty}</td><td data-label="Entry" data-col="entry" style={{ ...td, textAlign: 'right' }}>{financialFigure(p.average_price)}</td><td data-label="LTP" data-col="ltp" style={{ ...td, textAlign: 'right' }}>{financialFigure(p.last_price)}</td>
                <td data-label="P&L" data-col="pnl" style={{ ...td, textAlign: 'right', color: color(num(p.pnl)), background: 'var(--k-surface-5)' }}>{observedNumber(p.pnl)===null?'—':money(num(p.pnl))}</td>
                <td data-label="Change" data-col="chg" style={{ ...td, textAlign: 'right', color: color(chg) }}>{canConvert && convertKey === k ? <ConvertInline position={p} onClose={() => setConvertKey(null)} /> : `${chg.toFixed(2)}%`}</td>
                <td data-label="Actions" data-col="more" style={{ ...td, textAlign: 'center', paddingLeft: 0, paddingRight: 0 }}>{open && <button type="button" className="pos-more" aria-label={`More actions for ${p.tradingsymbol}`} aria-haspopup={stellar ? 'menu' : undefined} aria-expanded={stellar ? menu?.key === k : undefined} aria-controls={stellar && menu?.key === k ? menuId : undefined} title="More" onKeyDown={event => {
                  if (!stellar || !['ArrowDown','ArrowUp'].includes(event.key)) return;
                  event.preventDefault();menuAnchor.current=event.currentTarget;
                  setMenu({key:k,top:0,left:0,focus:event.key === 'ArrowUp' ? 'last' : 'first'});
                }} onClick={(e) => { e.stopPropagation();menuAnchor.current=e.currentTarget;const r = e.currentTarget.getBoundingClientRect(); setMenu(stellar && menu?.key === k ? null : { key: k, top: r.bottom + 3, left: Math.max(8, r.right - 190) }); }} style={{ border: 0, background: 'transparent', color: C.muted, cursor: 'pointer', fontSize: 'var(--sdl-type-title-size)', lineHeight: 1 }}>⋮</button>}</td>
              </tr>;
            })}</tbody>
            <tfoot><tr><td data-foot="wide" colSpan={6} style={{ ...td, borderTop: `1px solid ${C.border}`, borderBottom: 0, textAlign: 'right' }} title="Before charges, same basis as the footer">Gross P&amp;L</td>{/* Narrow panes hide three columns, so the label spans three instead of six (see meridian.css). Hidden by default. */}<td data-foot="narrow" colSpan={3} style={{ ...td, borderTop: `1px solid ${C.border}`, borderBottom: 0, textAlign: 'right', display: 'none' }} title="Before charges, same basis as the footer">Gross P&amp;L</td><td style={{ ...td, borderTop: `1px solid ${C.border}`, borderBottom: 0, textAlign: 'right', color: color(totalPnl), background: 'var(--k-surface-5)', fontSize: 'var(--sdl-type-callout-size)' }}>{money(totalPnl)}</td><td colSpan={2} /></tr></tfoot>
          </table>
        </div>

        <div style={{ marginTop: 18, borderTop: `1px solid ${C.border}` }}><button aria-expanded={historyOpen} onClick={() => setHistoryOpen((x) => !x)} style={{ width: '100%', padding: '13px 0', border: 0, background: 'transparent', textAlign: 'left', cursor: 'pointer', color: C.text, fontSize: 'var(--sdl-type-footnote-size)' }}>Day&apos;s history {historyOpen ? '⌃' : '⌄'}</button>{historyOpen && <div style={{ color: C.muted, fontSize: 'var(--sdl-type-caption-size)', paddingBottom: 14 }}>{closedRows.length} closed position{closedRows.length === 1 ? '' : 's'} with realised P&amp;L are included in the table. Only the {openRows.length} non-zero quantity row{openRows.length === 1 ? '' : 's'} are open.</div>}</div>
        <div style={{ borderTop: `1px solid ${C.border}`, paddingTop: 18 }}><h3 style={{ fontSize: 'var(--sdl-type-footnote-size)', fontWeight: 400 }}>Breakdown</h3>{rows.filter((p: any) => num(p.pnl) !== 0).sort((a: any, b: any) => num(a.pnl) - num(b.pnl)).map((p: any) => { const max = Math.max(...rows.map((x: any) => Math.abs(num(x.pnl))), 1); const w = `${Math.max(1, Math.abs(num(p.pnl)) / max * 100)}%`; return <div key={`b:${keyOf(p)}`} style={{ display: 'grid', gridTemplateColumns: 'minmax(100px, 210px) minmax(0,1fr)', alignItems: 'center', gap: 10, marginBottom: 8 }}><div style={{ textAlign: 'right', color: 'var(--k-ink-5)', fontSize: 'var(--sdl-type-caption-size)' }}><InstrumentLabel symbol={p.tradingsymbol} />{p.product?` (${p.product})`:''}</div><div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', position: 'relative', height: 7 }}><div style={{ display: 'flex', justifyContent: 'flex-end' }}>{num(p.pnl) < 0 && <span style={{ width: w, background: C.red }} />}</div><div>{num(p.pnl) > 0 && <span style={{ display: 'block', width: w, height: 7, background: C.blue }} />}</div><i style={{ position: 'absolute', left: '50%', width: 1, top: -1, bottom: -1, background: 'var(--k-border-strong-3)' }} /></div></div>; })}</div>
        </>}
        <details className="su-engine-protection-disclosure" open={engineOpen} onToggle={(e) => setEngineOpen((e.currentTarget as HTMLDetailsElement).open)} style={{ borderTop: `1px solid ${C.border}`, marginTop: 22, paddingTop: 10 }}><summary style={{ cursor: 'pointer', fontSize: 'var(--sdl-type-footnote-size)' }}>Engine Positions</summary><EnginePositionsPane /></details>
      </div>

      {stellar && menu && visibleMenuPosition && <StellarActionMenu id={menuId} label={`Actions for ${visibleMenuPosition.tradingsymbol}`} anchorRef={menuAnchor} initialFocus={menu.focus} actions={menuActions} onClose={() => setMenu(null)}/>}
      {!stellar && menu && menuPosition && <div onClick={(e) => e.stopPropagation()} style={{ position: 'fixed', top: menu.top, left: menu.left, width: 190, background: 'var(--k-bg)', border: `1px solid ${C.border}`, boxShadow: 'var(--kite-europe-shadow-lg, 0 5px 18px rgba(0,0,0,.18))', zIndex: 1300, padding: '5px 0', borderRadius: 'var(--sdl-radius-sm)' }}>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', borderBottom: `1px solid ${C.border}`, paddingBottom: 4, marginBottom: 4 }}><button type="button" className="pos-menu-item" onClick={() => { openOrder(menuPosition, num(menuPosition.quantity) > 0 ? 'SELL' : 'BUY'); setMenu(null); }}>↪ Exit</button><button type="button" className="pos-menu-item" onClick={() => { openOrder(menuPosition, num(menuPosition.quantity) > 0 ? 'BUY' : 'SELL'); setMenu(null); }}>＋ Add</button></div>
        {canConvert && <button type="button" className="pos-menu-item" onClick={() => { setConvertKey(keyOf(menuPosition)); setMenu(null); }}>◫ Convert</button>}
        <button type="button" className="pos-menu-item" onClick={() => { setInfo(menuPosition); setMenu(null); }}>ⓘ Info</button>
        <div className="pos-menu-sep" />
        <button type="button" className="pos-menu-item" onClick={() => { onOpenInstrument?.(`${menuPosition.exchange}:${menuPosition.tradingsymbol}`, 'chart'); setMenu(null); }}>⌁ Chart</button>
        <button type="button" className="pos-menu-item" onClick={() => { onOpenInstrument?.(`${menuPosition.exchange}:${menuPosition.tradingsymbol}`, 'option-chain'); setMenu(null); }}>◈ Option chain</button>
        <button type="button" className="pos-menu-item" onClick={() => { setInfo(menuPosition); setMenu(null); }}>≋ Market depth</button>
        <div className="pos-menu-sep" />
        <button type="button" className="pos-menu-item" onClick={() => { addToWatch(menuPosition); setMenu(null); }}>＋ Add to marketwatch</button>
        <button type="button" className="pos-menu-item" onClick={() => { addToBasket({ symbol: menuPosition.tradingsymbol, exchange: menuPosition.exchange, side: num(menuPosition.quantity) > 0 ? 'SELL' : 'BUY', qty: Math.abs(num(menuPosition.quantity)), product: menuPosition.product, orderType: 'MARKET', price: 0, trigger: 0 }); setMenu(null); }}>▣ Add to basket</button>
        <button type="button" className="pos-menu-item" onClick={() => { onOpenInstrument?.(`${menuPosition.exchange}:${menuPosition.tradingsymbol}`, 'chart'); setMenu(null); }}>⚡ Technicals</button>
      </div>}
      {infoPosition && <PositionInfo position={infoPosition} updatedAt={dataUpdatedAt} error={error} onClose={() => setInfo(null)} />}
      {analyticsOpen && <KitePortfolioAnalyticsModal view="positions" positions={rows} holdings={[]} onClose={() => setAnalyticsOpen(false)} />}
      {settingsOpen && <KiteSettingsPopover onClose={() => setSettingsOpen(false)} />}
    </div>
  );
}

export default PositionsPane;
