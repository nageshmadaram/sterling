import {DataState} from '../../sdl/components/DataState';
import {useStudioSurface} from '../../studio/useStudioSurface';
import {ArcOverview} from '../../studio/previewParity/PreviewLayout';
import {useObservationFreshness,STELLAR_ACCOUNT_MAX_AGE_MS} from '../stellar/useObservationFreshness';
import {dashboardState, finiteValue, holdingTotals, openPosition, positionPnl, quoteChangePercent, type DashboardState} from './dashboardData';
export {positionPnl} from './dashboardData';
import { useAppearance } from '../../appearance/store';
import React, { useEffect, useMemo, useRef } from 'react';
import { AreaSeries, ColorType, createChart } from 'lightweight-charts';
import {
  useKiteCorporateActions,
  useKiteHoldings,
  useKiteIPOs,
  useKiteMargins,
  useKitePositions,
  useKiteQuote,
  useKiteStatus,
} from '../../hooks/useKite';
import { useCandles } from '../../hooks/useCandles';
import { useEngineActivity } from '../../hooks/useSterlingKiteEngine';
import { MacReveal, MacSkeleton } from './MacLoadingSurface';
import { k } from '../../styles/kiteUI';
import { Glyph } from '../../art/glyphs/Glyph';
import { readThemeHex } from '../../styles/theme';
import { useTheme } from '../../store/useStore';

// These feed the CSS template below, so they can stay as variables and follow
// the theme for free.
const BLUE = 'var(--k-blue-strong)';
const GREEN = 'var(--k-green)';
const RED = 'var(--k-red)';
const BORDER = 'var(--k-hairline-3)';
const MUTED = 'var(--k-dim)';
const TEXT = 'var(--k-text)';

function nav(detail: 'holdings' | 'positions' | 'more') {
  window.dispatchEvent(new CustomEvent('kite-nav-click', { detail }));
}

function money(value: unknown, digits = 2) {
  const n = finiteValue(value);
  if (n === null) return '—';
  return n.toLocaleString('en-IN', { maximumFractionDigits: digits });
}

function pct(value: unknown) { return finiteValue(value) ?? 0; }

function symbolOf(row: any) {
  const exchange = row?.exchange || row?.exchange_segment || 'NSE';
  const trading = row?.tradingsymbol || row?.symbol || row?.instrument || '';
  if (!trading) return '';
  return String(trading).includes(':') ? String(trading) : `${exchange}:${trading}`;
}

function labelOf(row: any) {
  return String(row?.tradingsymbol || row?.symbol || row?.instrument || '').replace(/^(NSE|BSE|NFO|BFO|MCX):/, '');
}

export function MarginCard({ title, available, used, opening, loading }: {
  title: string;
  available: number | null;
  used: number | null;
  opening: number | null;
  loading: boolean;
}) {
  const commodity = title === 'Commodity';
  return (
    <section className="kd-margin-card">
      <div className="kd-card-title">
        {commodity ? (
          <Glyph name="droplet" />
        ) : (
          <Glyph name="pie" />
        )}
        <span>{title}</span>
      </div>
      <div className="kd-margin-body">
        <div className="kd-margin-main">
          {loading ? <MacSkeleton width={150} height={48} radius={6} /> : <strong>{available == null ? '—' : money(available)}</strong>}
          <span>Margin available</span>
        </div>
        <div className="kd-margin-meta">
          <div><span>Margins used</span>{loading ? <MacSkeleton width={62} height={10} /> : <b>{used == null ? '—' : money(used)}</b>}</div>
          <div><span>Opening balance</span>{loading ? <MacSkeleton width={62} height={10} /> : <b>{opening == null ? '—' : money(opening)}</b>}</div>
        </div>
      </div>
      <small className="kd-source-label">Kite account snapshot</small>
    </section>
  );
}

function EmptyHoldings() {
  return (
    <div className="kd-empty-holdings">
      <svg viewBox="0 0 64 64" aria-hidden="true">
        <rect x="10" y="20" width="44" height="33" rx="4" />
        <path d="M24 53V15a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v38" />
      </svg>
      <p>No holdings were returned for the connected Kite account.</p>
      <button type="button" onClick={() => nav('holdings')}>View holdings</button>
    </div>
  );
}

function HoldingsSummary({ holdings }: { holdings: any[] }) {
  const {investment,current,pnl} = holdingTotals(holdings);
  return (
    <div className="kd-holdings-summary" role="region" aria-label="Holdings summary">
      <div><span>Current value</span><strong>{current === null ? '—' : `₹${money(current)}`}</strong></div>
      <div><span>Investment</span><strong>{investment === null ? '—' : `₹${money(investment)}`}</strong></div>
      <div><span>P&amp;L</span><strong className={pnl === null || pnl === 0 ? undefined : pnl > 0 ? 'positive' : 'negative'}>{pnl === null ? '—' : `${pnl > 0 ? '+' : ''}₹${money(pnl)}`}</strong></div>
      <button type="button" className="kd-link-button" onClick={() => nav('holdings')}>View holdings →</button>
    </div>
  );
}

/** Why a movers list is empty, so a weekend/holiday never looks like a broken page. */
export function moversEmptyText({ hasSymbols, marketOpen }: { hasSymbols: boolean; marketOpen: boolean | undefined }): string {
  const closed = marketOpen === false ? 'Market closed. ' : '';
  if (!hasSymbols) return `${closed}Movers are drawn from your holdings and positions, and there are none to rank.`;
  if (marketOpen === false) return 'Market closed. No last-session quotes were returned for your holdings and positions.';
  return 'No quotes returned for your holdings and positions yet.';
}

export function marketChartEmptyText(marketOpen: boolean | undefined): string {
  return marketOpen === false
    ? 'Market closed, and no NIFTY 50 daily history was returned. The chart fills when the feed reconnects.'
    : 'NIFTY 50 daily history is unavailable right now.';
}

function MarketChart({ symbol, marketOpen }: { symbol: string; marketOpen?: boolean }) {
  const host = useRef<HTMLDivElement>(null);
  const { data: candles = [], isLoading } = useCandles(symbol, 'D', 260);
  const baseTheme = useTheme();
  const appearance = useAppearance(s => s.settings);
  const theme = `${baseTheme}:${JSON.stringify(appearance)}`;

  useEffect(() => {
    if (!host.current || !candles.length) return;
    // A canvas never sees the cascade, so the chart reads the tokens' current
    // values and rebuilds when `theme` changes. Without that dependency the
    // grid and axis keep yesterday's palette after a switch.
    const axis = readThemeHex('dim', '#9b9b9b');
    const grid = readThemeHex('hairline-2', '#f2f2f2');
    const line = readThemeHex('blue-kite', '#4587ed');
    const chart = createChart(host.current, {
      width: host.current.clientWidth,
      height: 145,
      layout: { background: { type: ColorType.Solid, color: 'transparent' }, textColor: axis, fontSize: 10 },
      grid: { vertLines: { visible: false }, horzLines: { color: grid } },
      rightPriceScale: { visible: false },
      timeScale: { borderColor: grid, timeVisible: false, secondsVisible: false },
      handleScroll: false,
      handleScale: false,
      crosshair: { vertLine: { visible: false }, horzLine: { visible: false } },
    });
    const series = chart.addSeries(AreaSeries, {
      lineColor: line,
      topColor: `color-mix(in srgb, ${line} 18%, transparent)`,
      bottomColor: `color-mix(in srgb, ${line} 0%, transparent)`,
      lineWidth: 2, priceLineVisible: false, crosshairMarkerVisible: false,
    });
    const data = candles
      .filter((row: any) => Number.isFinite(Number(row.time)) && Number.isFinite(Number(row.close)))
      .map((row: any) => ({ time: Number(row.time) as any, value: Number(row.close) }))
      .sort((a: any, b: any) => a.time - b.time)
      .filter((row: any, index: number, all: any[]) => index === 0 || row.time !== all[index - 1].time);
    series.setData(data);
    chart.timeScale().fitContent();
    const resize = () => host.current && chart.applyOptions({ width: host.current.clientWidth });
    const observer = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(resize) : null;
    observer?.observe(host.current);
    window.addEventListener('resize', resize);
    return () => { observer?.disconnect(); window.removeEventListener('resize', resize); chart.remove(); };
  }, [candles, theme]);

  if (isLoading && !candles.length) return <MacSkeleton width="100%" height={145} radius={4} />;
  if (!candles.length) return <div className="kd-empty-mini" role="status">{marketChartEmptyText(marketOpen)}</div>;
  return <div ref={host} className="kd-market-chart" />;
}

function Movers({ title, rows, positive, emptyText, closed, stale }: { title: string; rows: any[]; positive: boolean; emptyText: string; closed: boolean; stale: boolean }) {
  return (
    <section className="kd-movers">
      <header><span>{title}</span><small>{closed ? 'Market closed · ' : ''}Holdings &amp; positions</small></header>
      {stale && <DataState title="Quote snapshot may be stale" detail="The latest portfolio or quote refresh failed."/>}
      <div className="kd-mover-list">
        {rows.length ? rows.slice(0, 8).map((row) => {
          const change = pct(row.changePct);
          return (
            <div className="kd-mover-row" key={row.symbol}>
              <div><b>{row.name}</b><small>{row.exchange}</small></div>
              <div className={positive ? 'positive' : 'negative'}><b>{money(row.price)}</b><small>{positive ? '▲' : '▼'} {Math.abs(change).toFixed(2)}%</small></div>
            </div>
          );
        }) : <div className="kd-empty-mini" role="status">{emptyText}</div>}
      </div>
      <button className="kd-view-all" type="button" onClick={() => nav('holdings')}>View holdings →</button>
    </section>
  );
}

function IpoCalendar({ipos, corporateActions, state}: {ipos: any[]; corporateActions: any[]; state: DashboardState}) {
  const rows = [...ipos.map(item => ({item,kind:'IPO'})), ...corporateActions.map(item => ({item,kind:'Corporate action'}))].slice(0,9);
  return <section className="kd-calendar" aria-label="Market calendar">
    <header className="kd-calendar-tabs"><h3>Market calendar</h3></header>
    <div className="kd-calendar-body">
      <small>IPO &amp; corporate actions</small>
      {state === 'offline' ? <DataState title="Connect to view calendar data" detail="Calendar availability depends on your Kite connection."/>
        : state === 'loading' ? <DataState title="Loading calendar" detail="Waiting for the event sources."/>
        : state === 'unavailable' ? <DataState title="Calendar unavailable" detail="The request could not be confirmed. Check exchange announcements."/>
        : <>
          {state === 'stale' && <DataState title="Some calendar data is unavailable" detail="Available events are shown; this may be an incomplete or older snapshot."/>}
          {rows.length ? rows.map(({item,kind},index) => <div className="kd-calendar-row" key={`${item.symbol || item.name || 'event'}-${index}`}>
            <span>{item.name || item.symbol || item.company || item.tradingsymbol || 'Market event'}<small className="kd-event-kind">{kind}</small></span>
            <small>{item.dates || item.date || item.endsAt || item.ends_on || item.end_date || 'Date not supplied'}</small>
          </div>) : state === 'ready' && <DataState title="No events returned" detail="The calendar source returned an empty result. Check exchange announcements for complete coverage."/>}
        </>}
    </div>
  </section>;
}

function PositionsChart({positions, state}: {positions: any[]; state: DashboardState}) {
  const all = positions.filter(openPosition);
  const visible = all.slice(0,12);
  const max = Math.max(1,...visible.map(row => Math.abs(positionPnl(row) ?? 0)));
  return <section className="kd-positions-chart" aria-label="Position profit and loss">
    <h3>Positions {state === 'ready' || state === 'stale' ? `(${all.length})` : ''}</h3>
    {state === 'loading' ? <DataState title="Loading positions" detail="Waiting for the broker snapshot."/>
      : state === 'offline' ? <DataState title="Connect to view positions" detail="An offline account is not evidence of an empty portfolio."/>
      : state === 'unavailable' ? <DataState title="Positions unavailable" detail="Open positions could not be confirmed. Use the Positions view to retry."/>
      : <>
        {state === 'stale' && <DataState title="Position snapshot may be stale" detail="The latest refresh failed. Confirm positions before acting."/>}
        <div className="kd-position-bars">
          {visible.length ? visible.map(row => {
            const value = positionPnl(row);
            return <div className="kd-position-row" key={`${symbolOf(row)}:${row.product || ''}`}>
              <span>{labelOf(row)} ({row.product || 'Product not supplied'})</span>
              <i aria-hidden="true"><b className={value === null ? undefined : value >= 0 ? 'positive-bg' : 'negative-bg'} style={{width:`${value === null ? 0 : Math.abs(value) / max * 100}%`}}/></i>
              <output className="kd-position-value">{value === null ? 'Unavailable' : `${value > 0 ? '+' : ''}₹${money(value)}`}</output>
            </div>;
          }) : state === 'ready' && <DataState title="No open positions" detail="The connected broker returned no nonzero positions."/>}
        </div>
        {all.length > visible.length && <p className="kd-source-label">Showing {visible.length} of {all.length} open positions.</p>}
      </>}
    <button type="button" className="kd-link-button" onClick={() => nav('positions')}>View positions →</button>
  </section>;
}

export function KiteDashboard() {
  const surface=useStudioSurface();const studio=surface['data-edition']==='studio';
  const statusQuery = useKiteStatus();
  const connected = !!statusQuery.data?.connected;
  const marginsQuery = useKiteMargins(connected);
  const holdingsQuery = useKiteHoldings(connected);
  const positionsQuery = useKitePositions(connected);
  const iposQuery = useKiteIPOs(connected);
  const actionsQuery = useKiteCorporateActions(connected);
  const brokerFresh=useObservationFreshness(statusQuery.dataUpdatedAt,STELLAR_ACCOUNT_MAX_AGE_MS);
  const marginsFresh=useObservationFreshness(marginsQuery.dataUpdatedAt,STELLAR_ACCOUNT_MAX_AGE_MS);
  const holdingsFresh=useObservationFreshness(holdingsQuery.dataUpdatedAt,STELLAR_ACCOUNT_MAX_AGE_MS);
  const positionsFresh=useObservationFreshness(positionsQuery.dataUpdatedAt,STELLAR_ACCOUNT_MAX_AGE_MS);

  const holdings = holdingsQuery.data || [];
  const positions = positionsQuery.data?.net || [];
  const holdingsState = dashboardState({connected,loading:statusQuery.isLoading || holdingsQuery.isLoading,error:holdingsQuery.isError||(studio&&(!holdingsFresh||!brokerFresh)),hasData:Array.isArray(holdingsQuery.data)});
  const positionsState = dashboardState({connected,loading:statusQuery.isLoading || positionsQuery.isLoading,error:positionsQuery.isError||(studio&&(!positionsFresh||!brokerFresh)),hasData:Array.isArray(positionsQuery.data?.net)});
  const marginState=dashboardState({connected,loading:statusQuery.isLoading||marginsQuery.isLoading,error:marginsQuery.isError||!marginsFresh||!brokerFresh,hasData:!!marginsQuery.data});
  const calendarState = dashboardState({connected,loading:iposQuery.isLoading || actionsQuery.isLoading,error:iposQuery.isError || actionsQuery.isError,hasData:Array.isArray(iposQuery.data) || Array.isArray(actionsQuery.data)});
  const quoteSymbols = useMemo(() => Array.from(new Set([...holdings, ...positions].map(symbolOf).filter(Boolean))).slice(0, 60), [holdings, positions]);
  const quotesQuery = useKiteQuote(quoteSymbols, connected && quoteSymbols.length > 0, 30_000, 'quote');

  const movers = useMemo(() => quoteSymbols.map((symbol) => {
    const quote = quotesQuery.data?.[symbol] || {};
    const last = finiteValue(quote.last_price);
    const changePct = quoteChangePercent(quote);
    return { symbol, name: symbol.split(':').pop() || symbol, exchange: symbol.split(':')[0] || 'NSE', price: last, changePct };
  }).filter((row) => row.price !== null && row.price > 0 && row.changePct !== null), [quoteSymbols, quotesQuery.data]);

  const { data: activity } = useEngineActivity();
  const marketOpen: boolean | undefined = activity?.market_open;
  const moversEmpty = !connected ? 'Connect to Kite to load portfolio quotes.' : holdingsState === 'unavailable' || positionsState === 'unavailable' || quotesQuery.isError ? 'Portfolio quotes are unavailable. No ranking can be confirmed.' : moversEmptyText({ hasSymbols: quoteSymbols.length > 0, marketOpen });
  const gainers = (connected ? [...movers] : []).filter((row) => row.changePct !== null && row.changePct > 0).sort((a, b) => b.changePct! - a.changePct!);
  const moversStale = connected && (holdingsState === 'stale' || positionsState === 'stale' || quotesQuery.isError);
  const losers = (connected ? [...movers] : []).filter((row) => row.changePct !== null && row.changePct < 0).sort((a, b) => a.changePct! - b.changePct!);
  const margins = marginsQuery.data;
  const marginValue = (value: unknown) => studio?(marginState==='ready'||marginState==='stale'?finiteValue(value):null):connected && !marginsQuery.isError && value != null && Number.isFinite(Number(value)) ? Number(value) : null;
  const eq = marginValue(margins?.equity?.net);
  const eqUsed = marginValue(margins?.equity?.utilised?.debits);
  const eqOpening = marginValue(margins?.equity?.available?.opening_balance);
  const com = marginValue(margins?.commodity?.net);
  const comUsed = marginValue(margins?.commodity?.utilised?.debits);
  const comOpening = marginValue(margins?.commodity?.available?.opening_balance);
  const busy = statusQuery.isLoading || marginsQuery.isLoading || holdingsQuery.isLoading || positionsQuery.isLoading;
  const totals=holdingTotals(holdings);
  const pnlValues=positions.filter(openPosition).map(positionPnl);
  const openPnl=pnlValues.every(value=>value!==null)?pnlValues.reduce<number>((sum,value)=>sum+(value??0),0):null;
  const amount=(value:number|null)=>value===null?'—':`₹${money(value)}`;

  return (
    <div {...surface} className="kite-dashboard-parity" aria-busy={busy}>
      <style>{`
        .kite-dashboard-parity{--kd-border:${BORDER};--kd-text:${TEXT};--kd-muted:${MUTED};width:100%;min-height:100%;background:var(--k-bg);color:var(--kd-text);font-family:${k.fontFamily};font-size:12px}.kite-dashboard-parity *{box-sizing:border-box}.kd-shell{width:min(1240px,100%);margin:0 auto;padding:24px 28px 54px}.kd-greeting{font-size:21px;font-weight:400;margin:0 0 24px}.kd-margins{display:grid;grid-template-columns:1fr 1fr;border-bottom:1px solid var(--kd-border);padding-bottom:28px}.kd-margin-card{min-height:160px;padding:0 44px 0 0}.kd-margin-card+ .kd-margin-card{border-left:1px solid var(--kd-border);padding-left:44px;padding-right:0}.kd-card-title{display:flex;align-items:center;gap:8px;font-size:14px;margin-bottom:20px}.kd-card-title svg{width:15px;height:15px;fill:none;stroke:var(--k-ink-7);stroke-width:1.6}.kd-margin-body{display:flex;justify-content:space-between;gap:32px}.kd-margin-main strong{display:block;font-size:42px;line-height:1.05;font-weight:300;letter-spacing:-1px}.kd-margin-main span,.kd-margin-meta span{color:var(--kd-muted)}.kd-margin-main span{display:block;margin-top:8px}.kd-margin-meta{min-width:180px;padding-top:8px}.kd-margin-meta div{display:flex;justify-content:space-between;gap:22px;margin-bottom:14px}.kd-margin-meta b{font-weight:500}.kd-link,.kd-link-button,.kd-view-all{color:${BLUE};text-decoration:none;border:0;background:none;padding:0;cursor:pointer;font-size:11px}.kd-margin-card>.kd-link{display:inline-block;margin-top:23px}.kd-holdings-zone{min-height:285px;border-bottom:1px solid var(--kd-border);display:flex;align-items:center;justify-content:center;padding:34px 0}.kd-empty-holdings{text-align:center;color:var(--kd-muted)}.kd-empty-holdings svg{width:62px;height:62px;fill:none;stroke:var(--k-faint-4);stroke-width:2}.kd-empty-holdings p{line-height:1.55;margin:18px 0}.kd-empty-holdings button{border:0;border-radius:3px;background:${BLUE};color:var(--k-on-accent);padding:10px 25px;cursor:pointer}.kd-holdings-summary{width:min(720px,100%);display:grid;grid-template-columns:repeat(3,1fr);gap:28px;text-align:center}.kd-holdings-summary div{padding:18px;border-right:1px solid var(--kd-border)}.kd-holdings-summary div:nth-child(3){border-right:0}.kd-holdings-summary span{display:block;color:var(--kd-muted);margin-bottom:8px}.kd-holdings-summary strong{font-size:24px;font-weight:400}.kd-holdings-summary button{grid-column:1/-1;margin:auto}.kd-middle{display:grid;grid-template-columns:1fr 1fr 1.8fr;gap:22px;padding:34px 0;border-bottom:1px solid var(--kd-border)}.kd-movers,.kd-calendar{min-width:0}.kd-movers header{display:flex;align-items:center;gap:8px;margin-bottom:13px;font-size:13px}.kd-movers header small{font-size:9px;color:var(--kd-muted);background:var(--k-surface-4);padding:2px 5px}.kd-movers header button{margin-left:auto;border:0;background:none;color:var(--k-ink-5)}.kd-mover-list{border:1px solid var(--kd-border)}.kd-mover-row{display:flex;justify-content:space-between;gap:12px;padding:9px 10px;border-bottom:1px solid var(--k-hairline)}.kd-mover-row:last-child{border-bottom:0}.kd-mover-row>div{display:flex;flex-direction:column;gap:2px}.kd-mover-row>div:last-child{text-align:right}.kd-mover-row b{font-size:11px;font-weight:500}.kd-mover-row small{font-size:9px;color:var(--kd-muted)}.kite-dashboard-parity .positive{color:${GREEN}!important}.kite-dashboard-parity .negative{color:${RED}!important}.kd-view-all{margin-top:11px}.kd-calendar-tabs{display:flex;gap:20px;border-bottom:1px solid var(--kd-border);overflow:auto}.kd-calendar-tabs button{white-space:nowrap;border:0;background:none;padding:0 0 10px;color:var(--kd-muted);font-size:11px}.kd-calendar-tabs button.active{color:var(--kd-text);border-bottom:2px solid var(--k-orange)}.kd-calendar-body{border:1px solid var(--kd-border);border-top:0;padding:11px}.kd-calendar-body>small{font-size:11px;color:var(--k-ink-5)}.kd-calendar-row{display:flex;justify-content:space-between;gap:14px;border-bottom:1px solid var(--k-hairline-2);padding:8px 0}.kd-calendar-row span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.kd-calendar-row small{color:var(--kd-muted);white-space:nowrap;font-size:9px}.kd-bottom{display:grid;grid-template-columns:1fr 1fr;gap:46px;padding-top:34px}.kd-market h3,.kd-positions-chart h3{font-size:13px;font-weight:500;margin:0 0 20px}.kd-market-select{display:inline-flex;border:1px solid var(--kd-border);padding:5px 8px;color:var(--kd-muted);margin-bottom:8px}.kd-market-chart{width:100%;height:145px}.kd-position-bars{padding-top:8px}.kd-position-row{display:grid;grid-template-columns:minmax(150px,45%) 1fr;gap:16px;align-items:center;margin-bottom:10px}.kd-position-row>span{color:var(--kd-muted);text-align:right;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:10px}.kd-position-row i{height:7px;background:var(--k-surface-4);display:block}.kd-position-row i b{display:block;height:100%}.kite-dashboard-parity .positive-bg{background:var(--k-blue-bar)}.kite-dashboard-parity .negative-bg{background:var(--k-orange-bar)}.kd-empty-mini{padding:18px;color:var(--kd-muted);text-align:center}@media(max-width:1050px){.kd-middle{grid-template-columns:1fr 1fr}.kd-calendar{grid-column:1/-1}.kd-margin-meta{min-width:150px}.kd-margin-card{padding-right:24px}.kd-margin-card+.kd-margin-card{padding-left:24px}}@media(max-width:760px){.kd-shell{padding:20px 16px}.kd-margins,.kd-bottom,.kd-middle{grid-template-columns:1fr}.kd-margin-card+.kd-margin-card{border-left:0;border-top:1px solid var(--kd-border);padding:24px 0 0;margin-top:24px}.kd-margin-card{padding:0}.kd-margin-body{flex-direction:column}.kd-margin-meta{width:100%}.kd-calendar{grid-column:auto}.kd-holdings-summary{grid-template-columns:1fr}.kd-holdings-summary div{border-right:0;border-bottom:1px solid var(--kd-border)}.kd-position-row{grid-template-columns:42% 1fr}}
        /* A dashboard dock can be narrow even on a wide monitor. */
        .kite-dashboard-parity{container-type:inline-size}
        .kd-margin-card,.kd-margin-main,.kd-margin-meta{min-width:0}
        @container(max-width:760px){
          .kd-shell{padding:20px 16px}
          .kd-margins,.kd-bottom,.kd-middle{grid-template-columns:minmax(0,1fr)}
          .kd-margin-card+.kd-margin-card{border-left:0;border-top:1px solid var(--kd-border);padding:24px 0 0;margin-top:24px}
          .kd-margin-card{padding:0}
          .kd-margin-body{flex-direction:column;gap:16px}
          .kd-margin-meta{width:100%;min-width:0}
          .kd-calendar{grid-column:auto}
          .kd-holdings-summary{grid-template-columns:minmax(0,1fr)}
          .kd-holdings-summary div{border-right:0;border-bottom:1px solid var(--kd-border)}
          .kd-position-row{grid-template-columns:42% 1fr}
        }
      `}</style>
      <div className="kd-shell">
        <MacReveal>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 16, marginBottom: 24, flexWrap: 'wrap' }}>
            <h1 className="kd-greeting" style={{ margin: 0 }}>{studio?'Overview':'Dashboard'}</h1>
            <button type="button" className="kd-search-trigger" aria-label="Search symbols, contracts and commands"
              onClick={() => window.dispatchEvent(new CustomEvent('kite-open-command-palette'))}
              title="Search symbols, contracts, strategies & layout commands (Ctrl+K)"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 9,
                width: 'min(440px, 100%)',
                padding: '7px 14px',
                borderRadius: 8,
                border: '1px solid var(--k-border-strong-3)',
                background: 'var(--k-surface-3)',
                cursor: 'pointer',
                boxShadow: '0 2px 6px rgba(0,0,0,0.04)',
                color: 'var(--k-dim)',
                userSelect: 'none',
              }}
            >
              <span className="kd-search-icon" aria-hidden="true" style={{ fontSize: 13, color: 'var(--k-brand)' }}>🔍</span>
              <span style={{ flex: 1, fontSize: 11.5, color: 'var(--k-dim)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                Search symbols, contracts, strategies, commands...
              </span>
              <kbd style={{ fontSize: 9.5, fontWeight: 700, padding: '2px 6px', borderRadius: 4, background: 'var(--k-surface-2)', border: '1px solid var(--k-border)', color: 'var(--k-dim-2)' }}>
                Ctrl+K
              </kbd>
            </button>
          </div>
        </MacReveal>
        {!connected && <DataState title={statusQuery.isLoading ? 'Checking broker connection' : statusQuery.isError ? 'Broker connection unavailable' : 'Kite is offline'} detail="Connect your broker to view verified account data." action={<button type="button" className="kd-link-button" onClick={() => window.dispatchEvent(new CustomEvent('kite-nav-click',{detail:'connect'}))}>Open broker connection →</button>}/>}
        {connected && marginsQuery.isError && <DataState title={marginsQuery.data ? 'Balance snapshot may be stale' : 'Balances unavailable'} detail="The latest margin request failed. Missing values are not zero balances." action={<button type="button" className="kd-link-button" onClick={() => void marginsQuery.refetch()}>Retry balances</button>}/>}

        {studio?<div data-studio-preview="v1" data-tone={surface['data-tone']} className="su-classic-metrics"><ArcOverview metricsOnly funds={{label:marginState==='stale'?'Available funds · stale':marginState==='ready'?'Available funds':`Available funds · ${marginState}`,value:amount(eq),open:()=>nav('more')}} used={amount(eqUsed)} balanceLabel="Opening balance" balance={amount(eqOpening)} day={{label:'Open position P&L',value:amount(positionsState==='ready'||positionsState==='stale'?openPnl:null),open:()=>nav('positions')}} dayIcon={<Glyph name="chart" size={20}/>} sparkline={<span>{positionsState==='ready'?'Broker snapshot':positionsState}</span>} holdings={{label:'Holdings',value:amount(holdingsState==='ready'||holdingsState==='stale'?totals.current:null),open:()=>nav('holdings')}} holdingsIcon={<Glyph name="holdings" size={20}/>} holdingsSummary={holdingsState==='ready'?`${holdings.length} holdings`:holdingsState} portfolio={null} watchlist={null} signals={null}/></div>:<div className="kd-margins">
          <MarginCard title="Equity" available={eq} used={eqUsed} opening={eqOpening} loading={marginsQuery.isLoading && !margins} />
          <MarginCard title="Commodity" available={com} used={comUsed} opening={comOpening} loading={marginsQuery.isLoading && !margins} />
        </div>}
        <div className="kd-holdings-zone">
          {holdingsState === 'loading' ? <MacSkeleton width="70%" height={150} radius={5}/>
            : holdingsState === 'offline' ? <DataState title="Connect to view holdings" detail="Portfolio contents have not been confirmed."/>
            : holdingsState === 'unavailable' ? <DataState title="Holdings unavailable" detail="We could not confirm your holdings. No portfolio value is inferred." action={<button type="button" className="kd-link-button" onClick={() => void holdingsQuery.refetch()}>Retry holdings</button>}/>
            : <div className="kd-verified-holdings">{holdingsState === 'stale' && <DataState title="Holdings snapshot may be stale" detail="The latest refresh failed; the previous snapshot remains visible."/>}{holdings.length ? <HoldingsSummary holdings={holdings}/> : holdingsState === 'ready' && <EmptyHoldings/>}</div>}
        </div>
        <div className="kd-middle">
          <Movers title="Portfolio gainers" rows={gainers} positive emptyText={movers.length ? 'No positive moves in the available portfolio quotes.' : moversEmpty} closed={marketOpen === false} stale={moversStale}/>
          <Movers title="Portfolio losers" rows={losers} positive={false} emptyText={movers.length ? 'No negative moves in the available portfolio quotes.' : moversEmpty} closed={marketOpen === false} stale={moversStale}/>
          <IpoCalendar ipos={iposQuery.data || []} corporateActions={actionsQuery.data || []} state={calendarState}/>
        </div>
        <div className="kd-bottom">
          <section className="kd-market"><h3>⌁ Market overview</h3><div className="kd-market-select">NIFTY 50⌄</div><MarketChart symbol="NSE:NIFTY 50" marketOpen={marketOpen} /></section>
          <PositionsChart positions={positions} state={positionsState}/>
        </div>
      </div>
    </div>
  );
}

export default KiteDashboard;
