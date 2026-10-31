/**
 * Pure order-ticket logic for the Kite order window.
 *
 * Kept free of React so the lot/price/trigger/validation maths can be reasoned
 * about (and unit-tested) in isolation. Mirrors Kite Connect v3 order semantics:
 *   POST /orders/{variety}  — https://kite.trade/docs/connect/v3/orders/
 *
 *  - `quantity` is the TOTAL quantity (lots × lot_size), never the lot count.
 *  - `price` is sent only for LIMIT / SL orders.
 *  - `trigger_price` is sent only for SL / SL-M orders.
 *  - product depends on segment: equity cash → MIS/CNC, derivatives → MIS/NRML.
 */
import type { PlaceOrderBody, PlaceGttBody } from '../../types/kite';

export type Side = 'BUY' | 'SELL';
export type OrderType = 'MARKET' | 'LIMIT' | 'SL' | 'SL-M';
// MTF intentionally excluded — see the backlog note on PlaceOrderBody.product in types/kite.ts.
export type Product = 'MIS' | 'CNC' | 'NRML';
export type Validity = 'DAY' | 'IOC' | 'TTL';
export type Variety = 'regular' | 'amo';

export const ORDER_TYPES: OrderType[] = ['MARKET', 'LIMIT', 'SL', 'SL-M'];

const DERIVATIVE_EXCHANGES = new Set(['NFO', 'BFO', 'CDS', 'BCD', 'MCX']);

/** F&O / currency / commodity segments carry margin and use MIS/NRML. */
export function isDerivative(exchange: string): boolean {
  return DERIVATIVE_EXCHANGES.has((exchange || '').toUpperCase());
}

export interface ProductOption {
  value: Product;
  label: string;   // primary label shown in the toggle
  code: string;    // the Kite product code shown beside it (MIS/CNC/NRML)
}

/**
 * The two product choices Kite offers per segment. Intraday (MIS) is always the
 * first; the carry option is CNC for equity delivery, NRML for derivatives.
 */
export function productsForExchange(exchange: string): ProductOption[] {
  if (isDerivative(exchange)) {
    return [
      { value: 'MIS', label: 'Intraday', code: 'MIS' },
      { value: 'NRML', label: 'Overnight', code: 'NRML' },
    ];
  }
  return [
    { value: 'MIS', label: 'Intraday', code: 'MIS' },
    { value: 'CNC', label: 'Longterm', code: 'CNC' },
  ];
}

/** Zerodha's ticket defaults: equity → CNC (delivery), F&O → NRML (carry). */
export function defaultProduct(exchange: string): Product {
  return isDerivative(exchange) ? 'NRML' : 'CNC';
}

/** Funds bucket the margin is drawn from: commodity for MCX, else equity. */
export function marginSegment(exchange: string): 'equity' | 'commodity' {
  return (exchange || '').toUpperCase() === 'MCX' ? 'commodity' : 'equity';
}

// ─── Lot maths ────────────────────────────────────────────────────────────────

/** Effective lot size — never below 1 (equity trades in single units). */
export function effectiveLot(lotSize?: number | null): number {
  return lotSize && lotSize > 0 ? Math.floor(lotSize) : 1;
}

export function lotsFromQty(qty: number, lotSize?: number | null): number {
  const lot = effectiveLot(lotSize);
  return qty / lot;
}

/** Round an arbitrary quantity to the nearest whole lot (minimum one lot). */
export function snapToLot(qty: number, lotSize?: number | null): number {
  const lot = effectiveLot(lotSize);
  if (!Number.isFinite(qty) || qty <= 0) return lot;
  const lots = Math.max(1, Math.round(qty / lot));
  return lots * lot;
}

/** Step the quantity up/down by exactly one lot, clamped to a single lot. */
export function stepQty(qty: number, lotSize: number | null | undefined, dir: 1 | -1): number {
  const lot = effectiveLot(lotSize);
  const lots = Math.max(1, Math.round(qty / lot) + dir);
  return lots * lot;
}

/** Whole lots → total quantity (the value Kite's `quantity` field expects). */
export function lotsToQty(lots: number, lotSize?: number | null): number {
  const lot = effectiveLot(lotSize);
  return Math.max(1, Math.round(lots)) * lot;
}

/** Decimal places a tick needs (never fewer than 2): 0.05 → 2, 0.0025 → 4. */
function tickDecimals(tick: number): number {
  const s = String(tick);
  const exp = /e-(\d+)$/.exec(s);
  const places = exp ? Number(exp[1]) : (s.split('.')[1] || '').length;
  return Math.max(2, places);
}

/** A usable tick: the instrument's own when known, else the 0.05 NSE/BSE options step. */
export function effectiveTick(tick?: number | null): number {
  return tick && tick > 0 && Number.isFinite(tick) ? tick : 0.05;
}

/**
 * Round to the nearest exchange tick (0.05 default) — keeps GTT/limit prices valid.
 * The result is fixed to the tick's decimals so float noise (105.05000000000001)
 * never reaches the broker or the screen.
 */
export function roundTick(price: number, tick = 0.05): number {
  if (!(price > 0)) return 0;
  const t = effectiveTick(tick);
  return Number((Math.round(price / t) * t).toFixed(tickDecimals(t)));
}

/** Whether `price` sits exactly on the tick grid (tolerant of float noise). */
export function isTickMultiple(price: number, tick = 0.05): boolean {
  const t = effectiveTick(tick);
  const steps = price / t;
  return Math.abs(steps - Math.round(steps)) < 1e-6;
}

// ─── Freeze quantity ─────────────────────────────────────────────────────────

/**
 * NSE/BSE per-order freeze quantities (units, not lots) for index options. An
 * order above this is rejected by the exchange; Kite only accepts it as an
 * iceberg/auto-slice, which Sterling does not send.
 */
export const INDEX_FREEZE_QTY: Record<string, number> = {
  NIFTY: 1800,
  BANKNIFTY: 900,
  FINNIFTY: 1800,
  MIDCPNIFTY: 2800,
  SENSEX: 1000,
};

/** Freeze quantity for a contract: the instrument's own when known, else the index table. */
export function freezeQtyFor(symbol: string, instrumentFreeze?: number | null): number | null {
  if (instrumentFreeze && instrumentFreeze > 0) return instrumentFreeze;
  const s = (symbol || '').toUpperCase();
  if (s.startsWith('SENSEX50')) return null;   // a different index; not in the table
  const m = /^(MIDCPNIFTY|BANKNIFTY|FINNIFTY|SENSEX|NIFTY)(?=\d)/.exec(s);
  return m ? INDEX_FREEZE_QTY[m[1]] : null;
}

// ─── Live ticket rules ───────────────────────────────────────────────────────

/**
 * What a LIVE manual ticket can do through Sterling. Mirrors the backend rules in
 * `POST /kite/orders` (backend/app/api/v1/endpoints/kite.py, _LIVE_TICKET_ALLOWED)
 * and `place_manual_order` (kite_engine/service.py): options on NFO/BFO, NRML,
 * MARKET/LIMIT, DAY validity; a BUY needs a fresh strategy plan; a SELL exits the
 * exact tracked quantity at MARKET. Everything else is refused (423), so the
 * ticket hides it instead of offering it.
 */
export const LIVE_TICKET_RULES = {
  exchanges: ['NFO', 'BFO'] as readonly string[],
  products: ['NRML'] as readonly Product[],
  orderTypes: ['MARKET', 'LIMIT'] as readonly OrderType[],
  sellOrderTypes: ['MARKET'] as readonly OrderType[],
  validities: ['DAY'] as readonly Validity[],
  gtt: false,
  modify: false,
  partialExit: false,
} as const;

export const KITE_WEB_URL = 'https://kite.zerodha.com/';

/** Option contract on a segment the live engine path accepts. */
export function isLiveTicketInstrument(symbol: string, exchange: string): boolean {
  return LIVE_TICKET_RULES.exchanges.includes((exchange || '').toUpperCase())
    && /(?:CE|PE)$/.test((symbol || '').toUpperCase());
}

/** Order types a live ticket may offer for this side. */
export function liveOrderTypes(side: Side): readonly OrderType[] {
  return side === 'SELL' ? LIVE_TICKET_RULES.sellOrderTypes : LIVE_TICKET_RULES.orderTypes;
}

/**
 * Why a live ticket cannot be sent as configured, in plain words — or null when the
 * backend would accept its shape. `heldQty` is the tracked open quantity for an exit.
 */
export function liveTicketBlock(s: {
  symbol: string; exchange: string; side: Side; product: Product; orderType: OrderType;
  validity: Validity; quantity: number; heldQty?: number | null;
}): string | null {
  if (!isLiveTicketInstrument(s.symbol, s.exchange))
    return 'Live orders through Sterling are limited to NFO/BFO options. Place this in Kite.';
  if (!LIVE_TICKET_RULES.products.includes(s.product))
    return 'Live orders use NRML (Overnight) only. Intraday (MIS) is available in Kite.';
  if (!liveOrderTypes(s.side).includes(s.orderType))
    return s.side === 'SELL'
      ? 'Live exits go out at market with protection; choose MARKET. Limit exits: use Kite.'
      : 'Live entries are MARKET or LIMIT only. SL / SL-M orders: use Kite.';
  if (!LIVE_TICKET_RULES.validities.includes(s.validity))
    return 'Live orders are DAY validity only. IOC / TTL: use Kite.';
  if (s.side === 'SELL' && s.heldQty != null && s.heldQty > 0 && s.quantity !== s.heldQty)
    return `Live exits close the whole tracked position (${s.heldQty} qty). Partial exits: use Kite.`;
  return null;
}

// ─── AMO (After Market Order) ────────────────────────────────────────────────

/** Whether the ticket must be sent as an AMO because the market is currently closed. */
export function needsAmo(marketOpen: boolean | undefined): boolean {
  return marketOpen === false;
}

/**
 * Resolve the variety to submit. `marketOpen` comes from the engine-activity
 * poll (`is_market_open()` on the backend) — an approximation used only for
 * the pre-submit advisory. The backend's own hint-based AMO conversion
 * (`client.py`, catching `switch_to_amo`) remains the actual authority and is
 * unaffected by this — this just makes the same outcome visible *before* the
 * order is sent instead of only via a post-submit toast.
 */
export function resolveVariety(marketOpen: boolean | undefined): Variety {
  return needsAmo(marketOpen) ? 'amo' : 'regular';
}

// ─── Order-type field rules ─────────────────────────────────────────────────

/** LIMIT and SL (stop-loss limit) carry a price. */
export function needsPrice(orderType: OrderType): boolean {
  return orderType === 'LIMIT' || orderType === 'SL';
}

/** SL and SL-M carry a trigger price. */
export function needsTrigger(orderType: OrderType): boolean {
  return orderType === 'SL' || orderType === 'SL-M';
}

// ─── Validation ──────────────────────────────────────────────────────────────

export interface TicketState {
  side: Side;
  exchange: string;
  quantity: number;
  lotSize?: number | null;
  orderType: OrderType;
  price: number;
  trigger: number;
  ltp?: number;
  /** Trading symbol — used to look up the index freeze quantity. */
  symbol?: string;
  /** Instrument tick size; 0.05 when unknown. */
  tickSize?: number | null;
  /** Instrument freeze quantity when the instrument data carries one. */
  freezeQty?: number | null;
}

/**
 * Client-side guard for mistakes the exchange would reject: positives, lot
 * multiples, the freeze quantity, the tick grid, and SL trigger/price ordering.
 */
export function validateTicket(s: TicketState): string | null {
  const lot = effectiveLot(s.lotSize);
  const tick = effectiveTick(s.tickSize);
  if (!Number.isFinite(s.quantity) || s.quantity <= 0) {
    return 'Enter a quantity greater than 0';
  }
  if (lot > 1 && s.quantity % lot !== 0) {
    return `Quantity must be in multiples of ${lot}`;
  }
  const freeze = freezeQtyFor(s.symbol || '', s.freezeQty);
  if (freeze != null && s.quantity > freeze) {
    return `Quantity ${s.quantity} is above the exchange freeze limit of ${freeze}; split it into smaller orders`;
  }
  if (needsPrice(s.orderType) && !(s.price > 0)) {
    return 'Enter a valid limit price';
  }
  if (needsTrigger(s.orderType) && !(s.trigger > 0)) {
    return 'Enter a valid trigger price';
  }
  if (needsPrice(s.orderType) && !isTickMultiple(s.price, tick)) {
    return `Price must be a multiple of the tick size ${tick} (e.g. ${roundTick(s.price, tick).toFixed(2)})`;
  }
  if (needsTrigger(s.orderType) && !isTickMultiple(s.trigger, tick)) {
    return `Trigger must be a multiple of the tick size ${tick} (e.g. ${roundTick(s.trigger, tick).toFixed(2)})`;
  }
  if (s.orderType === 'SL') {
    // A stop-loss BUY fires as price rises to the trigger, then rests at a limit at or
    // above it; a SELL mirrors that. The other way round the exchange rejects it.
    if (s.side === 'BUY' && s.trigger > s.price) return 'For a BUY SL order the trigger must be at or below the limit price';
    if (s.side === 'SELL' && s.trigger < s.price) return 'For a SELL SL order the trigger must be at or above the limit price';
  }
  return null;
}

// ─── Builders ────────────────────────────────────────────────────────────────

export interface BuildArgs {
  tradingsymbol: string;
  exchange: string;
  side: Side;
  quantity: number;
  product: Product;
  orderType: OrderType;
  price: number;
  trigger: number;
  validity?: Validity;
  validityTtl?: number;   // minutes, when validity === 'TTL'
  variety?: Variety;
  disclosedQty?: number;
  tag?: string;
}

/** Build the body for POST /api/v1/kite/orders. */
export function buildOrderBody(a: BuildArgs): PlaceOrderBody {
  const body: PlaceOrderBody = {
    tradingsymbol: a.tradingsymbol,
    exchange: a.exchange,
    transaction_type: a.side,
    quantity: Math.round(a.quantity),
    order_type: a.orderType,
    product: a.product,
    variety: a.variety ?? 'regular',
    validity: a.validity ?? 'DAY',
  };
  if (needsPrice(a.orderType)) body.price = a.price;
  if (needsTrigger(a.orderType)) body.trigger_price = a.trigger;
  if (a.validity === 'TTL' && a.validityTtl && a.validityTtl > 0) body.validity_ttl = Math.round(a.validityTtl);
  if (a.disclosedQty && a.disclosedQty > 0) body.disclosed_quantity = Math.round(a.disclosedQty);
  if (a.tag) body.tag = a.tag.slice(0, 20);
  return body;
}

// ── Protective GTT (the "gtt" Stoploss / Target row) ─────────────────────────
export interface GttArgs {
  tradingsymbol: string;
  exchange: string;
  entrySide: Side;     // the side of the ENTRY order being protected
  quantity: number;
  product: Product;
  basePrice: number;   // entry/limit price or LTP the % are measured from
  slPct?: number;      // e.g. -5 (below entry for a long)
  tgtPct?: number;     // e.g.  5 (above entry for a long)
  tickSize?: number | null;
}

/** How far beyond its trigger the protective GTT stop's LIMIT rests (percent). */
export const GTT_SL_LIMIT_BUFFER_PCT = 1.5;

/**
 * Build a protective GTT for the position the entry order opens. A long is
 * protected by SELL legs (SL below, target above); a short by BUY legs. With
 * both legs it's a two-leg OCO; with one, a single GTT. Prices are tick-rounded.
 * Returns null when there's nothing to protect or no base price.
 */
export function buildProtectionGtt(a: GttArgs): PlaceGttBody | null {
  if (!(a.basePrice > 0)) return null;
  const hasSl = a.slPct != null && a.slPct !== 0;
  const hasTgt = a.tgtPct != null && a.tgtPct !== 0;
  if (!hasSl && !hasTgt) return null;

  const exitSide: Side = a.entrySide === 'BUY' ? 'SELL' : 'BUY';
  const dir = a.entrySide === 'BUY' ? 1 : -1;   // long: +% above, short: mirror
  const tick = effectiveTick(a.tickSize);
  const slTrigger = roundTick(a.basePrice * (1 + dir * (a.slPct ?? 0) / 100), tick);
  const tgtTrigger = roundTick(a.basePrice * (1 + dir * (a.tgtPct ?? 0) / 100), tick);
  // A stop's LIMIT placed exactly at the trigger misses on any gap through it and
  // leaves the position open. Rest it a buffer beyond the trigger (below for a SELL
  // exit, above for a BUY exit) so it fills on a fast move.
  const slLimit = Math.max(tick, roundTick(slTrigger * (1 - dir * GTT_SL_LIMIT_BUFFER_PCT / 100), tick));
  const leg = (price: number) => ({
    tradingsymbol: a.tradingsymbol, exchange: a.exchange, transaction_type: exitSide,
    quantity: Math.round(a.quantity), order_type: 'LIMIT', product: a.product, price,
  });

  if (hasSl && hasTgt) {
    // Kite needs ascending triggers, with each order at its trigger's index.
    const legs = [{ trigger: slTrigger, price: slLimit }, { trigger: tgtTrigger, price: tgtTrigger }]
      .sort((x, y) => x.trigger - y.trigger);
    return {
      trigger_type: 'two-leg', tradingsymbol: a.tradingsymbol, exchange: a.exchange,
      last_price: a.basePrice, trigger_values: legs.map((l) => l.trigger), orders: legs.map((l) => leg(l.price)),
    };
  }
  const t = hasSl ? slTrigger : tgtTrigger;
  return {
    trigger_type: 'single', tradingsymbol: a.tradingsymbol, exchange: a.exchange,
    last_price: a.basePrice, trigger_values: [t], orders: [leg(hasSl ? slLimit : t)],
  };
}

/** Build a single order entry for the /margins/orders calculator. */
export function buildMarginOrder(a: BuildArgs): Record<string, unknown> {
  return {
    exchange: a.exchange,
    tradingsymbol: a.tradingsymbol,
    transaction_type: a.side,
    variety: a.variety ?? 'regular',
    product: a.product,
    order_type: a.orderType,
    quantity: Math.round(a.quantity),
    price: needsPrice(a.orderType) ? a.price : 0,
    trigger_price: needsTrigger(a.orderType) ? a.trigger : 0,
  };
}

/** Pull Required (margin) and charges out of a /margins/orders response row. */
export function parseMargin(resp: any): { total: number; charges: number } | null {
  const row = Array.isArray(resp) ? resp[0] : resp;
  if (!row) return null;
  const total = Number(row.total ?? 0);
  const charges = Number(row?.charges?.total ?? 0);
  if (!Number.isFinite(total)) return null;
  return { total, charges };
}

/**
 * Format the itemized fields of a /charges/orders `charges` object into
 * newline-separated "key: value" lines for a tooltip. Kite's response mixes
 * plain numeric fields (brokerage, stamp_duty, ...) with a nested `gst`
 * object ({igst, cgst, sgst, total}) and non-numeric leaves — a bare
 * `Number(v).toFixed(2)` over every entry would render "NaN" for those and
 * silently drop `gst` (an object, not a number). Skip the grand `total` key
 * and only emit finite-numeric leaves, unwrapping one level into `.total`
 * for nested fields like `gst`.
 */
export function chargeLines(charges: Record<string, any> | null | undefined): string | undefined {
  if (!charges) return undefined;
  const lines: string[] = [];
  for (const [key, v] of Object.entries(charges)) {
    if (key === 'total') continue;
    if (typeof v === 'number' && Number.isFinite(v)) lines.push(`${key}: ${v.toFixed(2)}`);
    else if (v && typeof v === 'object' && Number.isFinite(v.total)) lines.push(`${key}: ${Number(v.total).toFixed(2)}`);
  }
  return lines.length ? lines.join('\n') : undefined;
}
