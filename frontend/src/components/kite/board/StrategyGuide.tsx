/**
 * A plain-English line under the strategy tabs: what the strategy does, and the three steps a new
 * user needs (look, buy, or let it trade). Hidden per strategy once the user taps "Got it".
 */
import { useState } from 'react';
import { k } from '../../../styles/kiteUI';
import type { EngineId } from './boardTypes';

const WHAT: Partial<Record<EngineId | 'price_rules' | 'stepup' | 'nifty_regime' | 'sector_rs', string>> = {
  supertrend: 'Buys a call when three trend lines turn up together. Lanes are long-only (calls) unless shorting is turned on in SuperTrend settings, so a downtrend buys nothing. Sells when the lines turn against it or the trailing stop is hit.',
  sector_rs: 'Waits for the 09:45 Nifty 30m close, ranks 6 sectors by relative strength vs Nifty, picks the Top 3 aligned indices and their top gainers/losers, maps 30m/15m S/R levels, and consolidates signals to enter only the stock whose LTP sits inside the optimal trigger window.',
  nifty_regime: 'Read-only Nifty 50 options regime desk: Black-76 pricing and Greeks, 4 defined-risk playbooks, 20-concept field guide, 30 Dec 2026 baseline, and STERLING_SIGNAL/v1 JSON. Never submits or arms orders.',
  gamma_move: 'Watches options whose sellers are leaving. Buys when the option price breaks above its recent range. At +20%, moves the stop to entry without selling. At +40%, exits the remaining position.',
  snapback: 'Finds stocks that moved too far, too fast. Buys an option that gains when the price comes back toward its average.',
  ema_trend: 'Practice only, no real orders. Follows stocks trending above their 10- and 21-day averages.',
  intraday: 'Same-day trades on index options. Every position is closed before the market shuts.',
  navigator: 'Trade ideas from the Navigator scanner, with the option already picked for you.',
  adaptive_edge: 'Short option scalps from order flow. For watching and learning; it does not place orders.',
  price_rules: 'Your own price rules: buy when a price you set is reached.',
  stepup: 'Open-anchored intraday ladder & stop-reversal table across 42 Nifty, BankNifty, Sensex and NSE equities (read-only V4 signals; no automatic orders).',
};

const storageKey = (engine: string) => `sterling.strategy-guide.hidden.${engine}`;
const readHidden = (engine: string) => {
  try { return localStorage.getItem(storageKey(engine)) === '1'; } catch { return false; }
};

export function StrategyGuide({ engine, inDisclosure = false }: { engine: string; inDisclosure?: boolean }) {
  const [hidden, setHidden] = useState<Record<string, boolean>>({});
  const what = WHAT[engine as EngineId | 'price_rules' | 'stepup' | 'nifty_regime' | 'sector_rs'];
  const practice = engine === 'ema_trend' || engine === 'adaptive_edge' || engine === 'stepup' || engine === 'nifty_regime' || engine === 'sector_rs';
  const notice = <strong>Practice only — no real orders</strong>;
  if (!what) return null;
  if (!inDisclosure && (hidden[engine] || readHidden(engine))) return practice
    ? <div role="note" aria-label="Practice only" style={{ padding: '8px 12px', color: k.text, fontSize: 12 }}>{notice}</div>
    : null;
  const hide = () => {
    try { localStorage.setItem(storageKey(engine), '1'); } catch { /* storage blocked: hide for this visit */ }
    setHidden(h => ({ ...h, [engine]: true }));
  };
  return (
    <div role="note" aria-label="How this strategy works" style={{
      display: 'flex', alignItems: 'flex-start', gap: 10, padding: '8px 12px', flexShrink: 0,
      borderBottom: `1px solid ${k.border}`, background: 'var(--k-bg-2, transparent)', fontSize: 11.5, lineHeight: 1.45, color: k.text,
    }}>
      <div style={{ flex: 1, minWidth: 0 }}>
        {practice && <div style={{ marginBottom: 3 }}>{notice}</div>}
        <div>{what}</div>
        {practice ? <div style={{ color: k.dim, marginTop: 3 }}>Open a row for research and practice details. Real orders and automatic live trading are unavailable.</div> : <div style={{ color: k.dim, marginTop: 3 }}>
          <strong style={{ color: k.text }}>1</strong> Tap a row to see the plan ·{' '}
          <strong style={{ color: k.text }}>2</strong> Press <strong style={{ color: k.green }}>B</strong> to buy it yourself ·{' '}
          <strong style={{ color: k.text }}>3</strong> To let Sterling trade for you: Tools → Connect → Algo Trade → turn ALGO on for this strategy.
        </div>}
      </div>
      {!inDisclosure && <button type="button" onClick={hide} aria-label="Hide this guide" style={{
        flexShrink: 0, border: `1px solid ${k.border}`, borderRadius: 4, background: 'transparent', color: k.dim,
        fontSize: 10.5, padding: '3px 8px', cursor: 'pointer', fontFamily: 'inherit',
      }}>Got it</button>}
    </div>
  );
}
