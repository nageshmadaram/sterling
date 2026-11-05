/** Display-only calculations. Missing broker data must not become a zero balance. */
export function finiteValue(value: unknown): number | null {
  if ((typeof value !== 'number' && typeof value !== 'string') || (typeof value === 'string' && !value.trim())) return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

export function positionPnl(row: Record<string, unknown>): number | null {
  return finiteValue(row?.pnl ?? row?.m2m ?? row?.unrealised);
}

export function openPosition(row: Record<string, unknown>): boolean {
  const quantity = finiteValue(row.quantity ?? row.net_quantity);
  return quantity !== null && quantity !== 0;
}

export function holdingTotals(rows: Array<Record<string, unknown>>) {
  let investment = 0, current = 0;
  let investmentKnown = true, currentKnown = true;
  for (const row of rows) {
    const quantity = finiteValue(row.quantity);
    // A zero-quantity row contributes no value, even without a quote.
    if (quantity === 0) continue;
    const average = finiteValue(row.average_price);
    const last = finiteValue(row.last_price ?? row.close_price);
    if (quantity === null || average === null) investmentKnown = false;
    else investment += quantity * average;
    if (quantity === null || last === null) currentKnown = false;
    else current += quantity * last;
  }
  return {
    investment: investmentKnown && Number.isFinite(investment) ? investment : null,
    current: currentKnown && Number.isFinite(current) ? current : null,
    pnl: investmentKnown && currentKnown && Number.isFinite(current - investment) ? current - investment : null,
  };
}

export function quoteChangePercent(quote: Record<string, any>): number | null {
  const last = finiteValue(quote.last_price);
  const close = finiteValue(quote.ohlc?.close ?? quote.close);
  // REST net_change is absolute; derive percent from the previous close.
  if (last !== null && close !== null && close > 0) return (last - close) / close * 100;
  // Streaming ticks supply percent in change. Never coerce null into 0%.
  return finiteValue(quote.change);
}

export type DashboardState = 'loading' | 'offline' | 'unavailable' | 'stale' | 'ready';
export function dashboardState({connected, loading, error, hasData}: {
  connected: boolean; loading: boolean; error: boolean; hasData: boolean;
}): DashboardState {
  if (loading && !hasData) return 'loading';
  if (!connected) return 'offline';
  if (error) return hasData ? 'stale' : 'unavailable';
  return hasData ? 'ready' : 'unavailable';
}
