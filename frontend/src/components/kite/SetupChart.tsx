import { useAppearance } from '../../appearance/store';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {useStudioChartChrome,applyEditionChartChrome} from '../../studio/arc/chartOptions';
import {useEditionStore} from '../../studio/editionStore';
import {
  createChart, createSeriesMarkers, CandlestickSeries, LineSeries, ColorType, PriceScaleMode, type IChartApi,
} from 'lightweight-charts';
import { readThemeHex } from '../../styles/theme';
import { useTheme } from '../../store/useStore';
import { k } from '../../styles/kiteUI';
import { useEngineSetup } from '../../hooks/useSterlingKiteEngine';
import type { SetupChart as SetupChartData } from '../../types/kiteEngine';

interface Props {
  token: number;
  underlying: string;
  onClose: () => void;
}

function dedupeSorted<T extends { time: number }>(arr: T[]): T[] {
  const valid = arr.filter((p) => p.time != null && !isNaN(p.time));
  const sorted = [...valid].sort((a, b) => a.time - b.time);
  return sorted.filter((v, i, a) => i === 0 || v.time !== a[i - 1].time);
}

export function SetupChart({ token, underlying, onClose }: Props) {
  const { data, isLoading, isError } = useEngineSetup(token, underlying, true);
  const baseTheme = useTheme();
  const appearance = useAppearance(s => s.settings);
  const appTheme = `${baseTheme}:${JSON.stringify(appearance)}`;
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef=useRef<IChartApi|null>(null);
  const fallback=useMemo(()=>({bg:readThemeHex('bg'),surface:readThemeHex('bg'),border:readThemeHex('border'),text:readThemeHex('text'),dim:readThemeHex('dim'),fontFamily:getComputedStyle(document.documentElement).getPropertyValue('--app-font').trim()||k.fontFamily}),[appTheme]);
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const chrome=useStudioChartChrome(containerRef,fallback);
  const chromeRef=useRef({studio,chrome});chromeRef.current={studio,chrome};
  useEffect(()=>{if(chartRef.current)applyEditionChartChrome(chartRef.current,studio,chrome);},[studio,chrome]);
  const [isLog, setIsLog] = useState(false);

  useEffect(() => {
    if (!containerRef.current || !data?.candles?.length) return;
    const chart = createChart(containerRef.current, {
      layout: { background: { type: ColorType.Solid, color: readThemeHex('bg') }, textColor: readThemeHex('dim'), fontFamily: getComputedStyle(document.documentElement).getPropertyValue('--app-font').trim() || k.fontFamily },
      grid: { vertLines: { color: readThemeHex('border') }, horzLines: { color: readThemeHex('border') } },
      crosshair: { mode: 1 },
      rightPriceScale: { borderVisible: false, mode: isLog ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal },
      timeScale: { borderVisible: false, timeVisible: true },
      width: containerRef.current.clientWidth,
      height: containerRef.current.clientHeight,
    });
    chartRef.current=chart;
    applyEditionChartChrome(chart,chromeRef.current.studio,chromeRef.current.chrome);

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: readThemeHex('green'), downColor: readThemeHex('red'), borderUpColor: readThemeHex('green'),
      borderDownColor: readThemeHex('red'), wickUpColor: readThemeHex('green'), wickDownColor: readThemeHex('red'),
    });
    candleSeries.setData(dedupeSorted(data.candles).map((b) => ({
      time: b.time as any, open: b.open, high: b.high, low: b.low, close: b.close,
    })));

    const addLine = (rows: { time: number; value: number }[], color: string, title: string) => {
      const s = chart.addSeries(LineSeries, { color, lineWidth: 2, title, priceLineVisible: false, lastValueVisible: false });
      s.setData(dedupeSorted(rows).map((p) => ({ time: p.time as any, value: p.value })));
    };
    addLine(data.st_fast, readThemeHex('blue'), 'ST fast (21,1)');
    addLine(data.st_mid, readThemeHex('orange'), 'ST mid (14,2)');
    addLine(data.st_slow, readThemeHex('dim'), 'ST slow (7,3)');
    // Exit threshold viz: dashed version of mid line as example "2-red exit boundary" (tightens with best-green trail)
    if (data.st_mid && data.st_mid.length) {
      const dashS = chart.addSeries(LineSeries, { color: '#f59e0b', lineWidth: 1, lineStyle: 2 as any, title: 'exit thresh (ex: 2-red)', priceLineVisible: false, lastValueVisible: false });
      dashS.setData(dedupeSorted(data.st_mid).map((p) => ({ time: p.time as any, value: p.value })));
    }

    if (data.entry_index != null && data.candles[data.entry_index]) {
      createSeriesMarkers(candleSeries, [{
        time: data.candles[data.entry_index].time as any,
        position: 'belowBar', color: readThemeHex('orange'), shape: 'arrowUp', text: 'Entry',
      }]);
    }

    chart.timeScale().fitContent();
    const ro = new ResizeObserver(() => {
      if (containerRef.current) {
        chart.applyOptions({ width: containerRef.current.clientWidth, height: containerRef.current.clientHeight });
      }
    });
    ro.observe(containerRef.current!);
    return () => { ro.disconnect(); chartRef.current=null; chart.remove(); };
  }, [data, isLog, appTheme]);

  return (
    <div data-arc-surface="setup-chart" style={{ display: 'flex', flexDirection: 'column', height: '100%', background: k.bg, fontFamily: getComputedStyle(document.documentElement).getPropertyValue('--app-font').trim() || k.fontFamily }}>
      <div style={{ padding: '10px 16px', borderBottom: `1px solid ${k.border}`, display: 'flex', alignItems: 'center', gap: 16 }}>
        <button aria-label="Close setup chart" onClick={onClose} style={{ fontSize: 12, color: k.dim, background: 'none', border: `1px solid ${k.border}`, borderRadius: 4, padding: '4px 10px', cursor: 'pointer' }}>← Back</button>
        <span style={{ fontSize: 14, fontWeight: 600, color: k.text }}>{underlying}</span>
        <span style={{ fontSize: 11, color: k.dim }}>Heikin-Ashi 1H · Sterling Arc Engine · trail: {data?.trail_target ?? 'fast'} · exit: {data?.exit_mode ?? 'one_red'} (red counter; 3-green+arrow entry)</span>
        <span style={{ marginLeft: 'auto', fontSize: 10, color: k.dim, display: 'flex', gap: 12 }}>
          <span style={{ color: k.blue }}>— fast</span>
          <span style={{ color: k.orange }}>— mid</span>
          <span style={{ color: k.dim }}>— slow</span>
          <button onClick={() => setIsLog(!isLog)} style={{ fontSize: 9, padding: '1px 4px', border: `1px solid ${k.border}`, background: isLog ? '#e0e0e0' : 'transparent' }}>Log</button>
        </span>
      </div>
      <div style={{ flex: 1, position: 'relative' }}>
        {isLoading && <div style={{ padding: 32, color: k.dim, fontSize: 12 }}>Loading setup…</div>}
        {isError && <div style={{ padding: 32, color: k.red, fontSize: 12 }}>Could not load setup chart.</div>}
        <div ref={containerRef} style={{ width: '100%', height: '100%' }} />
      </div>
    </div>
  );
}

export default SetupChart;
