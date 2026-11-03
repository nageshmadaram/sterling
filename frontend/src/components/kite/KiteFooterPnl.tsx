import React, { useMemo } from 'react';
import { useKiteLtp, useKitePositions } from '../../hooks/useKite';
import { k } from '../../styles/kiteUI';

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
  onOpenPositions, compact = false,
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
    // An unobserved broker feed is not ₹0. Preserve a visible placeholder in
    // the reserved two-icon dock until every position has a valid P&L value.
    const measured = Array.isArray(positions) && positions.length > 0
      && !positionsQuery.isError
      && positions.every((p: any) => p.pnl != null || p.m2m != null)
      && positions.every((p: any) => Number.isFinite(Number(p.pnl ?? p.m2m)));
    return <button type="button" data-testid="mobile-live-pnl" className="mobile-live-pnl-chip"
      aria-label={`Live position P&L: ${measured ? text : 'unavailable'}. Open positions`}
      title={measured
        ? `Broker-reported gross position P&L (before charges), adjusted for available live quotes: ${text}. ${netText ? `Net after available charges: ${netText}.` : 'Charges are not fully known.'} Tap to open Positions.`
        : 'Live position P&L unavailable or no position values returned. Tap to open Positions.'}
      onClick={onOpenPositions} data-pnl-state={measured ? pnl > 0 ? 'gain' : pnl < 0 ? 'loss' : 'flat' : 'unknown'}>
      <span className="mobile-live-pnl-label">Live P&amp;L</span>
      <strong className="mobile-live-pnl-value" aria-live="off">{measured ? text : '—'}</strong>
    </button>;
  }
  if (!positions?.length || (openCount === 0 && pnl === 0)) return null;
  return <>
    <span aria-hidden="true" style={{ width: 1, height: 14, background: 'var(--k-border)' }} />
    <button type="button" onClick={onOpenPositions}
      title={`Gross P&L (before charges): ${text}${netText ? `; net of ₹${charges!.toFixed(2)} charges: ${netText}` : '; charges not known'} across ${positions.length} position${positions.length === 1 ? '' : 's'} (${openCount} open). Click to view positions.`}
      className="sb-tool"
      style={{
        display: 'inline-flex', alignItems: 'center', gap: 4, height: 20,
        padding: '0 6px', borderRadius: 4, whiteSpace: 'nowrap',
        background: pnl > 0 ? 'var(--k-tint-green, rgba(34, 197, 94, 0.1))'
          : pnl < 0 ? 'var(--k-tint-red, rgba(239, 68, 68, 0.1))' : 'var(--k-surface-hover)',
        border: `1px solid ${pnl > 0 ? 'rgba(34, 197, 94, 0.3)'
          : pnl < 0 ? 'rgba(239, 68, 68, 0.3)' : 'var(--k-border)'}`,
        color: pnl > 0 ? k.green : pnl < 0 ? k.red : 'var(--k-dim)',
        fontFamily: 'inherit', fontSize: 9.5, fontWeight: 800,
        letterSpacing: '.03em', cursor: 'pointer',
      }}>
      <span style={{ fontSize: 8.5, color: 'var(--k-dim)', fontWeight: 700 }}>Gross P&amp;L</span>
      <span>{text}</span>
      {netText && <>
        <span style={{ fontSize: 8.5, color: 'var(--k-dim)', fontWeight: 700, marginLeft: 4 }}>Net</span>
        <span data-testid="footer-net-pnl">{netText}</span>
      </>}
    </button>
  </>;
});
