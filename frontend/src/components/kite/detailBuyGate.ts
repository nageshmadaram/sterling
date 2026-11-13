/**
 * Whether a SuperTrend option leg may be bought from the signal detail page, and if
 * not, why (audit UI-ST-04-1).
 *
 * The detail page used to disable Buy only for an ended signal, so a row the board
 * refused (no stop in force, price through the stop, an earlier session) was buyable
 * here. This mirrors the board's gate in `supertrendAdapter.ts` (`executionEligible`)
 * with the fields the detail payload carries. Returns null when buying is allowed.
 */
export interface DetailBuyInput {
  signalActive?: boolean;
  legActive?: boolean;
  entryPremium?: number | null;
  initialStop?: number | null;
  trailStop?: number | null;
  livePx?: number | null;
  signalTimestampMs?: number | null;
  nowMs?: number;
}

const IST_OFFSET_MS = 330 * 60 * 1000;
const istDay = (ms: number) => Math.floor((ms + IST_OFFSET_MS) / 86_400_000);
const positive = (v: number | null | undefined): number | null =>
  typeof v === 'number' && Number.isFinite(v) && v > 0 ? v : null;

export function detailLegBuyBlock(i: DetailBuyInput): string | null {
  if ((i.legActive ?? i.signalActive) !== true) return 'This signal has ended. There is nothing to buy.';
  const stops = [positive(i.initialStop), positive(i.trailStop)].filter((v): v is number => v != null);
  const stop = stops.length ? Math.max(...stops) : null;
  if (stop == null) return 'No stop is in force for this contract, so it is not buyable (same rule as the board).';
  const px = positive(i.livePx) ?? positive(i.entryPremium);
  if (px == null) return 'No price is available to check the stop against.';
  if (stop >= px) return `The price (₹${px}) is at or below the stop (₹${stop}). Not buyable.`;
  if (i.signalTimestampMs && i.nowMs != null && istDay(i.signalTimestampMs) !== istDay(i.nowMs)) {
    return 'This signal is from an earlier session. Only today\'s signals are buyable.';
  }
  return null;
}
