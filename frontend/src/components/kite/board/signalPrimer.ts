/**
 * Shared 2026 Option-Chain Primer helpers (Vivek Singh, Dec 2026):
 *  - Section 02: 4-quadrant Price-OI Regime (pair ΔPrice with ΔOI).
 *  - Sections 07-08: Exchange-aware statutory round-trip cost & breakeven move
 *    mirroring `backend/app/services/snapback_costs_v2.py`
 *    (`zerodha_fno_costs_2026_04_exchange_aware_v2`) so drawers stay exact with
 *    zero extra API calls.
 */

export type PriceOiRegime = {
  label: 'Long build-up' | 'Short build-up' | 'Short covering' | 'Long unwinding';
  detail: string;
  tone: 'up' | 'down' | 'neutral';
};

/** Classify ΔPrice paired with ΔOI into the four standard futures/options regimes. */
export function classifyPriceOiRegime(
  priceChange: number | null | undefined,
  oiChange: number | null | undefined,
): PriceOiRegime | null {
  if (
    typeof priceChange !== 'number' ||
    typeof oiChange !== 'number' ||
    !Number.isFinite(priceChange) ||
    !Number.isFinite(oiChange) ||
    priceChange === 0 ||
    oiChange === 0
  ) {
    return null;
  }
  if (priceChange > 0 && oiChange > 0) {
    return { label: 'Long build-up', detail: 'Fresh buying entering', tone: 'up' };
  }
  if (priceChange < 0 && oiChange > 0) {
    return { label: 'Short build-up', detail: 'Fresh writing / supply', tone: 'down' };
  }
  if (priceChange > 0 && oiChange < 0) {
    return { label: 'Short covering', detail: 'Trapped shorts exiting', tone: 'up' };
  }
  return { label: 'Long unwinding', detail: 'Old longs closing out', tone: 'down' };
}

// Mirrors `backend/app/services/snapback_costs_v2.py` (2026-04 schedule).
const BROKERAGE_OPTIONS_FLAT_INR = 20.0;
const STT_SELL_OPTIONS = 0.0015; // 0.15% sell / exercise
const EXCHANGE_TXN_OPTIONS: Record<'NFO' | 'BFO', number> = {
  NFO: 0.0003553, // 0.03553%
  BFO: 0.000325, // 0.0325%
};
const SEBI_CHARGES = 0.000001; // 0.0001%
const GST_RATE = 0.18;
const STAMP_DUTY_BUY_OPTIONS = 0.00003; // 0.003% buy

function oneSideOptionCost(
  exchange: 'NFO' | 'BFO',
  side: 'BUY' | 'SELL',
  price: number,
  quantity: number,
): number {
  const turnover = price * quantity;
  if (turnover <= 0) return 0;
  const brokerage = BROKERAGE_OPTIONS_FLAT_INR;
  const stt = side === 'SELL' ? turnover * STT_SELL_OPTIONS : 0;
  const exchTxn = turnover * EXCHANGE_TXN_OPTIONS[exchange];
  const sebi = turnover * SEBI_CHARGES;
  const gst = (brokerage + sebi + exchTxn) * GST_RATE;
  const stamp = side === 'BUY' ? turnover * STAMP_DUTY_BUY_OPTIONS : 0;
  return brokerage + stt + exchTxn + sebi + gst + stamp;
}

export type OptionCostBreakeven = {
  roundTripCost: number;
  breakevenPremiumPts: number;
  breakevenSpotPts: number;
  delta: number;
};

/**
 * Exact 2026 round-trip statutory + brokerage charges and cost-adjusted
 * breakeven move: `Round-Trip Cost / (Lot Size × |Δ|)`.
 */
export function computeOptionCostBreakeven(args: {
  exchange?: 'NFO' | 'BFO' | string;
  entryPrice: number;
  exitPrice?: number;
  quantity: number;
  delta?: number;
}): OptionCostBreakeven | null {
  const { entryPrice, quantity } = args;
  const exitPrice = typeof args.exitPrice === 'number' && Number.isFinite(args.exitPrice) && args.exitPrice > 0
    ? args.exitPrice
    : entryPrice;
  const delta = typeof args.delta === 'number' && Number.isFinite(args.delta) && Math.abs(args.delta) > 0
    ? Math.abs(args.delta)
    : 0.5;
  if (
    !Number.isFinite(entryPrice) ||
    entryPrice <= 0 ||
    !Number.isFinite(quantity) ||
    quantity <= 0
  ) {
    return null;
  }
  const exch: 'NFO' | 'BFO' = String(args.exchange ?? 'NFO').toUpperCase() === 'BFO' ? 'BFO' : 'NFO';
  const total =
    oneSideOptionCost(exch, 'BUY', entryPrice, quantity) +
    oneSideOptionCost(exch, 'SELL', exitPrice, quantity);
  return {
    roundTripCost: Math.round(total * 100) / 100,
    breakevenPremiumPts: Math.round((total / quantity) * 100) / 100,
    breakevenSpotPts: Math.round((total / (quantity * delta)) * 100) / 100,
    delta,
  };
}
