import { useExperienceOptions } from '../../store/useExperienceOptions';
import { TickerPcr } from './ticker/TickerPcr';
import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useKiteQuote } from '../../hooks/useKite';
import { useCandles } from '../../hooks/useCandles';
import { useTickerPins } from '../../store/useTickerPins';
import { TickerTile } from './ticker/TickerTile';
import { type TickerTileStyle } from '../../utils/tickerTileStyles';
import { parseInstrument } from './InstrumentLabel';

// Keep the older compact Kite tile footprint while still honoring the app font picker.
const TILE_FONT = "var(--app-font, 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif)";

// Match Kite/light-theme watchlist semantics.
const UP = 'var(--k-green)';
const DOWN = 'var(--k-red)';
const TICKER_BG = 'var(--k-bg)';
const TICKER_BORDER = 'var(--k-border)';
const CARD_BG = 'var(--k-bg)';
const CARD_BORDER = 'var(--k-dim)';
const TEXT = 'var(--k-ink-1)';
const DIM = 'var(--k-ink-5)';

const HIST = new Map<string, number[]>();
const HIST_CAP = 48;

export function pushTickerHistory(sym: string, seed: number | undefined, px: number | undefined): number[] {
  let arr = HIST.get(sym);
  if (!arr) {
    arr = seed != null && seed > 0 ? [seed] : [];
    HIST.set(sym, arr);
  }
  if (px != null && px > 0 && (arr.length === 0 || arr[arr.length - 1] !== px)) {
    arr.push(px);
    if (arr.length > HIST_CAP) arr.splice(0, arr.length - HIST_CAP);
  }
  return [...arr];
}

export function mergeTickerSeries(
  candlePoints: number[],
  livePoints: number[],
  cap = HIST_CAP,
): number[] {
  const merged = [...candlePoints.filter((v) => v > 0), ...livePoints.filter((v) => v > 0)];
  if (merged.length === 0) return [];
  const deduped = merged.filter((value, index) => index === 0 || value !== merged[index - 1]);
  return deduped.slice(-cap);
}

function isIndexSymbol(symbol: string, exchange: string): boolean {
  const value = symbol.toUpperCase();
  return exchange === 'INDICES'
    || value.includes('INDEX')
    || value === 'NIFTY 50'
    || value === 'NIFTY BANK'
    || value === 'NIFTY FIN SERVICE'
    || value === 'NIFTY 100'
    || value === 'NIFTY COMMODITIES'
    || value === 'SENSEX'
    || value === 'BANKEX';
}

function formatTickerLabel(rawTs: string, exchange: string): { primary: string; secondary: string; market: string; full: string } {
  const parsed = parseInstrument(rawTs);
  if (parsed) {
    const expiry = [parsed.day ? String(parsed.day) : null, parsed.month].filter(Boolean).join(' ');
    const secondary = [expiry, parsed.strike, parsed.type].filter(Boolean).join(' ');
    const full = [parsed.underlying, secondary].filter(Boolean).join(' ');
    return { primary: parsed.underlying, secondary, market: exchange, full };
  }

  const market = isIndexSymbol(rawTs, exchange) ? 'INDEX' : exchange;
  return { primary: rawTs, secondary: '', market, full: rawTs };
}

const scaled = (scale: number, value: number, min?: number) => {
  const next = Math.round(value * scale * 10) / 10;
  return min == null ? next : Math.max(min, next);
};

function Sparkline({ points, color, width, height }: {
  points: number[]; color: string; width: number; height: number;
}) {
  if (!points || points.length < 2) return <div style={{ width, height }} />;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const pad = Math.max(3, Math.round(height * 0.07));
  const h = height - pad * 2;
  const stepX = width / (points.length - 1);
  const d = points
    .map((p, i) => `${(i * stepX).toFixed(1)},${(pad + h - ((p - min) / range) * h).toFixed(1)}`)
    .join(' ');
  const lastX = width.toFixed(1);
  const lastY = (pad + h - ((points[points.length - 1] - min) / range) * h).toFixed(1);
  return (
    <svg width={width} height={height} className="kite-sparkline-svg" style={{ display: 'block', overflow: 'visible', flexShrink: 0 }} aria-hidden>
      <polyline className="kite-sparkline-poly" points={d} fill="none" stroke={color} strokeWidth={scaled(width / 76, 1.6, 1.1)} strokeLinejoin="round" strokeLinecap="round" />
      <circle className="kite-sparkline-point" cx={lastX} cy={lastY} r="2.2" fill={color} />
    </svg>
  );
}

/**
 * One pinned instrument: fetches its data, hands it to the chosen preset.
 *
 * Kept as a component per tile rather than one bulk fetch because each tile
 * pulls its own candle history, and React Query dedupes identical symbols
 * across the strip and the rest of the app for free.
 */
function KiteCard({ sym, q, tileScale, tileStyle, compact = false, onOpenChart }: {
  sym: string; q: any; tileScale: number; tileStyle: TickerTileStyle; compact?: boolean; onOpenChart?: (symbol: string) => void;
}) {
  const unpin = useTickerPins((s) => s.unpin);
  const options=useExperienceOptions(s=>s.options);

  const last: number | undefined = q?.last_price;
  const close: number | undefined = q?.ohlc?.close;
  const open: number | undefined = q?.ohlc?.open;
  const hasPrice = last != null && last > 0;

  let abs: number | null = null;
  let pct: number | null = null;
  if (hasPrice && close && close > 0) {
    abs = last! - close;
    pct = (abs / close) * 100;
  } else if (q?.net_change != null) {
    abs = q.net_change;
  }

  const { data: candles } = useCandles(['pcr','price'].includes(options.tickerContent)?'':sym, '5m', 90);
  const liveSeries = useMemo(() => pushTickerHistory(sym, close ?? open, last), [sym, close, open, last]);
  const series = useMemo(() => {
    const toMs = (t: number) => (t < 1e12 ? t * 1000 : t);
    let candleSeries: number[] = [];
    if (candles && candles.length > 1) {
      const lastDay = new Date(toMs(candles[candles.length - 1].time)).toDateString();
      const dayBars = candles.filter((c) => new Date(toMs(c.time)).toDateString() === lastDay);
      candleSeries = (dayBars.length > 1 ? dayBars : candles).map((c) => c.close).filter((v) => v > 0);
    }
    const merged = mergeTickerSeries(candleSeries, liveSeries);
    if (merged.length > 1) return merged;
    const base = close ?? open ?? last;
    return base != null && base > 0 ? [base, last ?? base] : [];
  }, [candles, liveSeries, close, open, last]);

  const segments = sym.split(':');
  const exch = segments[0] || '';
  const rawTs = segments.slice(1).join(':') || sym;
  const label = formatTickerLabel(rawTs, exch);

  return (
    <div className={`ticker-enhanced ticker-layout-${options.tickerLayout} ticker-content-${options.tickerContent}`}><TickerTile
      style={tileStyle}
      compact={compact || options.tickerLayout === 'mobile'}
      scale={tileScale}
      onOpenChart={onOpenChart}
      onUnpin={unpin}
      data={{
        symbol: sym,
        primary: label.primary,
        secondary: label.secondary,
        market: label.market || exch,
        last: hasPrice ? last! : null,
        change: abs,
        changePct: pct,
        open: open ?? null,
        high: q?.ohlc?.high ?? null,
        low: q?.ohlc?.low ?? null,
        series: options.tickerContent==='pcr'||options.tickerContent==='price'?[]:series,
      }}
    />{!['graph','price'].includes(options.tickerContent)&&<TickerPcr symbol={sym}/>}</div>
  );
}

function TickerAddButton() {
  return <button type="button" className="ticker-add-instrument" aria-label="Add ticker instrument" title="Search and add an instrument" onClick={e=>{e.stopPropagation();window.dispatchEvent(new CustomEvent('kite-open-watchlist-search'));}}><svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M8 3v10M3 8h10"/></svg></button>;
}

export function KiteTicker({ onOpenChart, compact = false }: { onOpenChart?: (symbol: string) => void; compact?: boolean }) {
  const pins = useTickerPins((s) => s.pins);
  const tileScale = useTickerPins((s) => s.tileScale ?? 1);
  const tileStyle = useTickerPins((s) => s.tileStyle ?? 'card');
  const stripEnabled = useTickerPins((s) => s.stripEnabled ?? true);
  const items = useMemo(() => pins.map((symbol) => ({ symbol })), [pins]);
  const symbols = pins;
  const { data: quotes } = useKiteQuote(symbols, items.length > 0);
  const outerRef = useRef<HTMLDivElement>(null);
  const copyRef = useRef<HTMLDivElement>(null);
  const [overflow, setOverflow] = useState(false);
  const [shift, setShift] = useState(0);
  const [hover, setHover] = useState(false);
  // Read inside the ResizeObserver without making it a dependency.
  const tileStyleRef = useRef(tileStyle);
  tileStyleRef.current = tileStyle;

  useLayoutEffect(() => {
    const outer = outerRef.current;
    const copy = copyRef.current;
    if (!outer || !copy) return;
    // Let the browser finish its normal layout and deliver both sizes. Even a
    // one-off scrollWidth read here forces layout of the entire signal screen.
    let copyW=0,avail=0,haveCopy=false,haveOuter=false;
    const apply=()=>{
      if(!haveCopy||!haveOuter)return;
      const over=copyW>0&&copyW>avail;
      setOverflow(over);setShift(over||tileStyleRef.current==='tape'?copyW+10:0);
    };
    if(typeof ResizeObserver!=='undefined'){
      const ro=new ResizeObserver(entries=>{
        for(const entry of entries){
          if(entry.target===outer){avail=Math.round(entry.contentRect.width);haveOuter=true;}
          else if(entry.target===copy){copyW=Math.ceil(entry.contentRect.width);haveCopy=true;}
        }
        apply();
      });
      ro.observe(outer);ro.observe(copy);return()=>ro.disconnect();
    }
    // Compatibility for browsers without ResizeObserver.
    const padding=getComputedStyle(outer);copyW=copy.scrollWidth;
    avail=outer.clientWidth-parseFloat(padding.paddingLeft||'0')-parseFloat(padding.paddingRight||'0');
    haveCopy=haveOuter=true;apply();
  }, [items.length, tileScale, tileStyle, stripEnabled]);

  // Off means gone, not empty: the whole point of the switch is the space.
  if (!stripEnabled) return null;

  if (items.length === 0) {
    return (
      <div ref={outerRef} style={{
        height: 56, background: TICKER_BG, borderBottom: `1px solid ${TICKER_BORDER}`,
        display: 'flex', alignItems: 'center', padding: '0 20px', flexShrink: 0,
        fontFamily: TILE_FONT, position: 'relative',
      }}>
        <span style={{ color: DIM, fontSize: 11 }}>
          No pinned tiles — search and add an instrument.
        </span>
        <TickerAddButton />
      </div>
    );
  }

  const cards = items.map((w) => (
    <KiteCard compact={compact} key={w.symbol} sym={w.symbol} q={quotes?.[w.symbol]} tileScale={tileScale} tileStyle={tileStyle} onOpenChart={onOpenChart} />
  ));

  const GAP = tileStyle === 'tape' ? 0 : tileStyle === 'badge' || tileStyle === 'minimal' ? 6 : 10;
  const duration = Math.min(120, Math.max(12, shift / 45));

  return (
    <div
      className="kite-ticker-strip" data-count={items.length} ref={outerRef}
      onMouseEnter={() => setHover(true)}
      onMouseLeave={() => setHover(false)}
      style={{
        background: TICKER_BG,
        borderBottom: `1px solid ${TICKER_BORDER}`,
        padding: '10px 20px', flexShrink: 0, overflow: 'hidden',
        fontFamily: TILE_FONT, position: 'relative',
      }}
    >
      <TickerAddButton />

      <div
        className={`ticker-track${overflow || tileStyle === 'tape' ? ' ticker-marquee' : ''}`}
        style={{
          display: 'flex', alignItems: 'stretch', gap: GAP, width: 'max-content',
          ...(overflow ? { ['--ticker-shift' as string]: `${shift}px`, animationDuration: `${duration}s` } : {}),
        } as React.CSSProperties}
      >
        <div className="ticker-copy" ref={copyRef} style={{ display: 'flex', alignItems: 'stretch', gap: GAP }}>{cards}</div>
        {overflow && <div aria-hidden style={{ display: 'flex', alignItems: 'stretch', gap: GAP }}>{cards}</div>}
      </div>
    </div>
  );
}
