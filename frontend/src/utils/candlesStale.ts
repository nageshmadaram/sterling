import type { OHLCVBar } from '../hooks/useCandles';

/** When the bars are stored fallbacks, the time (epoch s) of the newest one; otherwise null. */
export function candlesStaleAsOf(bars: readonly OHLCVBar[] | undefined): number | null {
  const last = bars?.[bars.length - 1];
  return last?.stale ? (last.as_of ?? last.time) : null;
}
