/**
 * Single source of truth for price-role labels across every Sterling signal row
 * (Nifty Regime, SuperTrend, EMA Trend, Gamma Move, Snapback, GTI-Approx, PCR).
 *
 * Never render an unlabeled rupee figure as a row's headline price: traders must
 * immediately distinguish live market LTP from a realised stop/target exit, a
 * carried EOD close, or a static entry reference.
 */
export type PriceRole = 'LTP' | 'EXIT' | 'EOD' | 'ENTRY' | 'REF';

export type PriceRoleMeta = {
  /** Short uppercase micro-label shown inline beside the headline price. */
  label: PriceRole;
  /** Tooltip / accessible description explaining exactly what the figure represents. */
  hint: string;
  /** Visual emphasis tone shared across boards. */
  tone: 'live' | 'exit' | 'muted';
};

export const PRICE_ROLE_META: Record<PriceRole, PriceRoleMeta> = {
  LTP: { label: 'LTP', hint: 'Current last traded price', tone: 'live' },
  EXIT: { label: 'EXIT', hint: 'Realised exit price (stop-loss or target hit)', tone: 'exit' },
  EOD: { label: 'EOD', hint: 'End-of-day close (carried forward)', tone: 'muted' },
  ENTRY: { label: 'ENTRY', hint: 'Signal entry price reference', tone: 'muted' },
  REF: { label: 'REF', hint: 'Observed reference premium', tone: 'muted' },
};

/** True when a live LTP quote is present and differs from the displayed headline price. */
export function hasDistinctLiveLtp(
  headlinePrice: number | null | undefined,
  liveLtp: number | null | undefined,
): liveLtp is number {
  return (
    typeof headlinePrice === 'number' &&
    typeof liveLtp === 'number' &&
    Number.isFinite(headlinePrice) &&
    Number.isFinite(liveLtp) &&
    liveLtp >= 0 &&
    Math.abs(liveLtp - headlinePrice) >= 0.01
  );
}
