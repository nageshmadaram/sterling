import { describe, it, expect } from 'vitest';
import {
  needsAmo, resolveVariety, chargeLines, roundTick, isTickMultiple, validateTicket, freezeQtyFor,
  buildProtectionGtt, liveTicketBlock, isLiveTicketInstrument, liveOrderTypes, LIVE_TICKET_RULES,
  GTT_SL_LIMIT_BUFFER_PCT, type TicketState,
} from './orderTicket';

describe('needsAmo', () => {
  it('is false when the market is open', () => {
    expect(needsAmo(true)).toBe(false);
  });
  it('is true when the market is closed', () => {
    expect(needsAmo(false)).toBe(true);
  });
  it('is false when market state is unknown (undefined)', () => {
    expect(needsAmo(undefined)).toBe(false);
  });
});

describe('resolveVariety', () => {
  it('resolves to regular when the market is open', () => {
    expect(resolveVariety(true)).toBe('regular');
  });
  it('resolves to amo when the market is closed', () => {
    expect(resolveVariety(false)).toBe('amo');
  });
  it('resolves to regular when market state is unknown', () => {
    expect(resolveVariety(undefined)).toBe('regular');
  });
});

describe('chargeLines', () => {
  it('returns undefined for a null charges object', () => {
    expect(chargeLines(null)).toBeUndefined();
  });

  it('returns undefined for an undefined charges object', () => {
    expect(chargeLines(undefined)).toBeUndefined();
  });

  it('formats a flat numeric field', () => {
    expect(chargeLines({ brokerage: 20 })).toBe('brokerage: 20.00');
  });

  it('unwraps a nested object field down to its own .total', () => {
    expect(chargeLines({ gst: { igst: 0, cgst: 1.8, sgst: 1.8, total: 3.6 } })).toBe('gst: 3.60');
  });

  it('excludes the grand total key', () => {
    expect(chargeLines({ brokerage: 20, total: 45.5 })).toBe('brokerage: 20.00');
  });

  it('returns undefined when only the total key is present (no line items)', () => {
    expect(chargeLines({ total: 42.5 })).toBeUndefined();
  });

  it('excludes a non-numeric string field (e.g. transaction_tax_type)', () => {
    expect(chargeLines({ transaction_tax_type: 'stt', brokerage: 20 })).toBe('brokerage: 20.00');
  });

  it('excludes NaN values instead of rendering the literal string "NaN"', () => {
    expect(chargeLines({ brokerage: NaN, stamp_duty: 5 })).toBe('stamp_duty: 5.00');
  });

  it('joins multiple line items with newlines, preserving insertion order', () => {
    expect(chargeLines({ brokerage: 20, stamp_duty: 5, gst: { total: 3.6 }, total: 28.6 }))
      .toBe('brokerage: 20.00\nstamp_duty: 5.00\ngst: 3.60');
  });
});

describe('roundTick', () => {
  it('removes float noise and fixes to two decimals', () => {
    expect(roundTick(105.05)).toBe(105.05);
    expect(String(roundTick(105.0499999))).toBe('105.05');
    expect(String(roundTick(0.1 + 0.2))).toBe('0.3');
    expect(roundTick(100.03)).toBe(100.05);
  });
  it('honours the instrument tick size', () => {
    expect(roundTick(100.07, 0.1)).toBe(100.1);
    expect(roundTick(82.12345, 0.0025)).toBe(82.1225);
    expect(roundTick(0)).toBe(0);
  });
  it('detects off-grid prices', () => {
    expect(isTickMultiple(105.05)).toBe(true);
    expect(isTickMultiple(105.03)).toBe(false);
    expect(isTickMultiple(100.1, 0.1)).toBe(true);
  });
});

describe('validateTicket', () => {
  const base: TicketState = {
    side: 'BUY', exchange: 'NFO', symbol: 'NIFTY26DEC25000CE', quantity: 75, lotSize: 75,
    orderType: 'LIMIT', price: 100, trigger: 0,
  };
  it('accepts a clean ticket', () => expect(validateTicket(base)).toBeNull());
  it('rejects an off-tick price and trigger', () => {
    expect(validateTicket({ ...base, price: 100.03 })).toMatch(/tick size 0.05/);
    expect(validateTicket({ ...base, orderType: 'SL-M', trigger: 99.99 })).toMatch(/Trigger must be a multiple/);
  });
  it('enforces the index freeze quantity', () => {
    expect(validateTicket({ ...base, quantity: 1800 })).toBeNull();
    expect(validateTicket({ ...base, quantity: 1875 })).toMatch(/freeze limit of 1800/);
    expect(validateTicket({ ...base, symbol: 'BANKNIFTY26DEC50000PE', lotSize: 30, quantity: 930 })).toMatch(/freeze limit of 900/);
    expect(validateTicket({ ...base, quantity: 1875, freezeQty: 3000 })).toBeNull();
  });
  it('orders SL trigger against price by side', () => {
    expect(validateTicket({ ...base, orderType: 'SL', price: 100, trigger: 101 })).toMatch(/BUY SL/);
    expect(validateTicket({ ...base, orderType: 'SL', price: 100, trigger: 99 })).toBeNull();
    expect(validateTicket({ ...base, side: 'SELL', orderType: 'SL', price: 100, trigger: 99 })).toMatch(/SELL SL/);
    expect(validateTicket({ ...base, side: 'SELL', orderType: 'SL', price: 100, trigger: 101 })).toBeNull();
  });
});

describe('freezeQtyFor', () => {
  it('maps index option symbols', () => {
    expect(freezeQtyFor('NIFTY26DEC25000CE')).toBe(1800);
    expect(freezeQtyFor('BANKNIFTY26DEC50000PE')).toBe(900);
    expect(freezeQtyFor('FINNIFTY26DEC24000CE')).toBe(1800);
    expect(freezeQtyFor('MIDCPNIFTY26DEC12000CE')).toBe(2800);
    expect(freezeQtyFor('SENSEX26D0480000CE')).toBe(1000);
    expect(freezeQtyFor('NIFTYNXT5026DEC1000CE')).toBeNull();
    expect(freezeQtyFor('INFY')).toBeNull();
  });
});

describe('buildProtectionGtt', () => {
  it('rests the stop leg limit a buffer beyond its trigger, without float noise', () => {
    const g = buildProtectionGtt({ tradingsymbol: 'X', exchange: 'NFO', entrySide: 'BUY', quantity: 75,
      product: 'NRML', basePrice: 110.6, slPct: -5, tgtPct: 10 })!;
    expect(g.trigger_type).toBe('two-leg');
    const [slTrig, tgtTrig] = g.trigger_values;
    expect(slTrig).toBe(105.05);
    expect(tgtTrig).toBe(121.65);
    expect(g.orders[0].price).toBe(roundTick(105.05 * (1 - GTT_SL_LIMIT_BUFFER_PCT / 100)));
    expect(g.orders[0].price).toBeLessThan(slTrig);
    expect(g.orders[1].price).toBe(tgtTrig);
  });
  it('buffers above the trigger for a short (BUY exit)', () => {
    const g = buildProtectionGtt({ tradingsymbol: 'X', exchange: 'NFO', entrySide: 'SELL', quantity: 75,
      product: 'NRML', basePrice: 100, slPct: -5 })!;
    expect(g.trigger_values).toEqual([105]);
    expect(g.orders[0].price).toBeGreaterThan(105);
  });
});

describe('live ticket rules', () => {
  const ok = { symbol: 'NIFTY26DEC25000CE', exchange: 'NFO', side: 'BUY' as const, product: 'NRML' as const,
    orderType: 'LIMIT' as const, validity: 'DAY' as const, quantity: 75 };
  it('mirror the backend: options NFO/BFO, NRML, MARKET/LIMIT, DAY', () => {
    expect(LIVE_TICKET_RULES.products).toEqual(['NRML']);
    expect(liveOrderTypes('BUY')).toEqual(['MARKET', 'LIMIT']);
    expect(liveOrderTypes('SELL')).toEqual(['MARKET']);
    expect(isLiveTicketInstrument('SENSEX26D0480000PE', 'BFO')).toBe(true);
    expect(isLiveTicketInstrument('INFY', 'NSE')).toBe(false);
    expect(liveTicketBlock(ok)).toBeNull();
  });
  it('explain each refused shape', () => {
    expect(liveTicketBlock({ ...ok, symbol: 'INFY', exchange: 'NSE' })).toMatch(/NFO\/BFO options/);
    expect(liveTicketBlock({ ...ok, product: 'MIS' })).toMatch(/NRML/);
    expect(liveTicketBlock({ ...ok, orderType: 'SL' })).toMatch(/SL/);
    expect(liveTicketBlock({ ...ok, side: 'SELL' })).toMatch(/choose MARKET/);
    expect(liveTicketBlock({ ...ok, validity: 'IOC' })).toMatch(/DAY/);
    expect(liveTicketBlock({ ...ok, side: 'SELL', orderType: 'MARKET', quantity: 75, heldQty: 150 })).toMatch(/Partial exits/);
    expect(liveTicketBlock({ ...ok, side: 'SELL', orderType: 'MARKET', quantity: 150, heldQty: 150 })).toBeNull();
  });
});
