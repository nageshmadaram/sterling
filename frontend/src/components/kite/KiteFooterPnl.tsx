import React, { useMemo } from 'react';
import { useKiteLtp, useKitePositions } from '../../hooks/useKite';

/** A position row's charges when the broker payload carries them (number or {total}). */
function positionCharges(p: any): number | null {
  const c = p?.charges;
  const v = typeof c === 'number' ? c : c && typeof c === 'object' ? Number(c.total) : NaN;
  return Number.isFinite(v) ? v : null;
}

const fmtSigned = (v: number) => `${v > 0 ? '+' : v < 0 ? '−' : ''}₹${Math.abs(v).toLocaleString('en-IN', {
  minimumFractionDigits: 2, maximumFractionDigits: 2,
})}`;

/** The tick and broker-position subscriptions belong to this tiny footer chip,
 * not to KiteLayout. Otherwise every price update re-renders the entire
 * workspace and its multi-dock tree.
 *
 * This is informational only: order risk and reconciliation never use it.
 */
export const KiteFooterPnl = React.memo(function KiteFooterPnl({
  onOpenPositions, compact=false,
}: { onOpenPositions: () => void; compact?: boolean }) {
  // The broker's positions remain the inventory authority. Polling the footer
  // every second served no execution purpose; the positions pane remains free
  // to subscribe more frequently for its own needs.
  const positionsQuery = useKitePositions(true, 5_000);
  const positions = positionsQuery.data?.net;
  const symbols = useMemo(
    () => Array.from(new Set((positions ?? []).map(
      (p: any) => `${p.exchange}:${p.tradingsymbol}`))),
    [positions],
  );
  // WebSocket ticks still update live P&L; REST is a fallback/resolver instead
  // of a mandatory 1-second call from the always-mounted workspace.
  const { data: ltp } = useKiteLtp(symbols, symbols.length > 0, 30_000);
  const pnl = useMemo(() => (positions ?? []).reduce((sum: number, p: any) => {
    const brokerPnl = Number(p.pnl ?? p.m2m ?? 0);
    const live = Number(ltp?.[`${p.exchange}:${p.tradingsymbol}`]?.last_price ?? 0);
    const brokerLast = Number(p.last_price ?? 0);
    const qty = Number(p.quantity ?? 0);
    const multiplier = Number(p.multiplier ?? 1) || 1;
    return sum + (live > 0 && brokerLast > 0 && qty !== 0
      ? brokerPnl + (live - brokerLast) * qty * multiplier : brokerPnl);
  }, 0), [positions, ltp]);
  // Broker P&L is gross of brokerage, STT, exchange and GST charges. Net is shown only
  // when every row carries its charges; a partial sum would understate them.
  const charges = useMemo(() => {
    const rows = positions ?? [];
    if (!rows.length) return null;
    let total = 0;
    for (const p of rows) {
      const c = positionCharges(p);
      if (c == null) return null;
      total += c;
    }
    return total;
  }, [positions]);
  const openCount = (positions ?? []).filter((p: any) => Number(p.quantity ?? 0) !== 0).length;
  const text = fmtSigned(pnl);
  const net = charges != null ? pnl - charges : null;
  const netText = net != null ? fmtSigned(net) : null;
  if (compact) {
    // The dock is always visible when enabled. Missing or incomplete broker
    // P&L is not a genuine zero, so do not synthesize ₹0 from absent fields.
    const known = !positionsQuery.isError && Array.isArray(positions) && positions.length>0
      && positions.every((p:any)=>p.pnl != null || p.m2m != null)
      && positions.every((p:any)=>Number.isFinite(Number(p.pnl ?? p.m2m)));
    const state = !known ? 'unknown' : pnl>0 ? 'gain' : pnl<0 ? 'loss' : 'flat';
    return <button type="button" data-testid="mobile-live-pnl"
      className="mobile-live-pnl-chip" data-pnl-state={state}
      aria-label={`Live gross position P&L: ${known ? text : 'unavailable'}. Open positions`}
      title={known
        ? `Gross position P&L (before charges): ${text}. ${netText ? `Net after available charges: ${netText}.` : 'Charges not fully known.'} Tap to open Positions.`
        : 'Live position P&L unavailable or no position values returned. Tap to open Positions.'}
      onClick={onOpenPositions}>
      <span className="mobile-live-pnl-label">Live P&amp;L</span>
      <strong className="mobile-live-pnl-value">{known ? text : '—'}</strong>
    </button>;
  }
  if (!positions?.length || (openCount === 0 && pnl === 0)) return null;
  return <>
    <span aria-hidden="true" className="kite-footer-divider" />
    <button type="button" onClick={onOpenPositions}
      title={`Gross P&L (before charges): ${text}${netText ? `; net of ₹${charges!.toFixed(2)} charges: ${netText}` : '; charges not known'} across ${positions.length} position${positions.length === 1 ? '' : 's'} (${openCount} open). Click to view positions.`}
      className="sb-tool sdl-chip kite-footer-pnl sdl-tabular" data-pnl-state={pnl > 0 ? 'gain' : pnl < 0 ? 'loss' : 'flat'}>
      <span className="kite-footer-pnl__label">Gross P&amp;L</span>
      <span>{text}</span>
      {netText && <>
        <span className="kite-footer-pnl__label">Net</span>
        <span data-testid="footer-net-pnl">{netText}</span>
      </>}
    </button>
  </>;
});
