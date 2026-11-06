import {Glyph} from '../../art/glyphs/Glyph';
import {useTickerPins} from '../../store/useTickerPins';
import {useKiteQuote} from '../../hooks/useKite';
import {finiteValue,quoteChangePercent} from '../kite/dashboardData';
import {stellarNumber} from './StellarUI';

export function StellarTicker({onOpenChart}: {onOpenChart:(symbol:string) => void}) {
  const pins = useTickerPins(state => state.pins);
  const enabled = useTickerPins(state => state.stripEnabled);
  const quotes = useKiteQuote(pins, enabled && pins.length > 0);
  const add = () => {
    window.dispatchEvent(new CustomEvent('stellar-workbench-view',{detail:'watchlist'}));
    requestAnimationFrame(() => window.dispatchEvent(new Event('kite-open-watchlist-search')));
  };
  if (!enabled) return <div className="st-ticker-disabled"><span>Pinned market strip is hidden</span><button type="button" onClick={() => useTickerPins.getState().setStripEnabled(true)}>Show ticker</button></div>;
  return <div className="st-ticker" aria-label="Pinned market instruments">
    <div className="st-ticker-items">{pins.map(symbol => {
      const quote = quotes.data?.[symbol];
      const last = finiteValue(quote?.last_price);
      const change = quoteChangePercent(quote || {});
      return <div className="st-ticker-item" key={symbol}><button type="button" aria-label={`Open ${symbol} chart`} onClick={() => onOpenChart(symbol)}><strong>{symbol.split(':').at(-1)}</strong><span className="st-number">{stellarNumber(last)}</span><span className="st-ticker-change" data-tone={change === null || change === 0 ? 'neutral' : change > 0 ? 'positive' : 'negative'}>{change === null ? 'Unconfirmed' : `${change >= 0 ? '+' : ''}${change.toFixed(2)}%`}</span>{quotes.isError && <small>Stale</small>}</button><button className="st-ticker-unpin" type="button" aria-label={`Unpin ${symbol}`} title={`Unpin ${symbol}`} onClick={() => useTickerPins.getState().unpin(symbol)}><Glyph name="close" size={11}/></button></div>;
    })}{!pins.length && <span className="st-ticker-empty">Pin instruments from your watchlist to follow them here.</span>}</div>
    <div className="st-ticker-actions"><button type="button" className="st-icon-button" aria-label="Add ticker instrument" onClick={add}><Glyph name="plus" size={15}/></button><button type="button" className="st-icon-button" aria-label="Hide ticker" onClick={() => useTickerPins.getState().setStripEnabled(false)}><Glyph name="chevron-up" size={14}/></button></div>
  </div>;
}
