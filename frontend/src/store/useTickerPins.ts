import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { exchangeFromSymbol, isKiteExchangeEnabled } from '../utils/kiteExchanges';
import { DEFAULT_TILE_STYLE, isTileStyle, type TickerTileStyle } from '../utils/tickerTileStyles';

// Stored as EXCHANGE:TRADINGSYMBOL strings. Defaults stay in the NSE family;
// other venues become available when enabled in Kite display settings.
const DEFAULT_PINS = ['NSE:NIFTY 50', 'NSE:NIFTY BANK'];
const DEFAULT_TILE_SCALE = 1;
const MIN_TILE_SCALE = 0.78;
const MAX_TILE_SCALE = 1.34;
const TILE_SCALE_STEP = 0.08;

function clampTileScale(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_TILE_SCALE;
  return Math.min(MAX_TILE_SCALE, Math.max(MIN_TILE_SCALE, Number(value.toFixed(2))));
}

function exchangeAllowed(symbol: string): boolean {
  return isKiteExchangeEnabled(exchangeFromSymbol(symbol));
}

// Index names are unique across venues, so an index pinned as NSE:, BSE: or INDICES: is the
// same instrument (same quote token). Without this, `NSE:NIFTY 50` and `INDICES:NIFTY 50`
// (or a case / spacing variant) both survived the Set dedupe and the strip showed
// NIFTY 50, SENSEX, NIFTY 50, SENSEX.
const INDEX_VENUES = new Set(['NSE', 'BSE', 'INDICES', '']);
const KNOWN_INDICES = new Set([
  'NIFTY 50', 'NIFTY BANK', 'NIFTY FIN SERVICE', 'NIFTY MID SELECT', 'NIFTY NEXT 50', 'NIFTY 100',
  'INDIA VIX', 'SENSEX', 'BANKEX', 'SENSEX50',
]);

/** Identity of a pin: one key per instrument, however its symbol string was written. */
export function pinKey(symbol: string): string {
  const raw = String(symbol ?? '').trim().replace(/\s+/g, ' ').toUpperCase();
  const at = raw.indexOf(':');
  const exchange = at >= 0 ? raw.slice(0, at).trim() : '';
  const ts = at >= 0 ? raw.slice(at + 1).trim() : raw;
  if (INDEX_VENUES.has(exchange) && KNOWN_INDICES.has(ts)) return `INDEX:${ts}`;
  return `${exchange}:${ts}`;
}

/** Keep the first pin of each instrument, in order. */
export function dedupePins(pins: readonly string[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const symbol of pins) {
    const key = pinKey(symbol);
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(symbol);
  }
  return out;
}

const hasPin = (pins: readonly string[], symbol: string) => {
  const key = pinKey(symbol);
  return pins.some((s) => pinKey(s) === key);
};

function filterPins(pins: unknown): string[] {
  if (!Array.isArray(pins)) return [...DEFAULT_PINS];
  const filtered = pins.filter((symbol): symbol is string => typeof symbol === 'string' && exchangeAllowed(symbol));
  return filtered.length ? dedupePins(filtered) : [...DEFAULT_PINS];
}

interface TickerPinsState {
  pins: string[];
  tileScale: number;
  /** How each pinned instrument is drawn. See utils/tickerTileStyles. */
  tileStyle: TickerTileStyle;
  /**
   * Whether the strip is shown at all.
   *
   * Separate from having no pins: an empty strip invites you to add one, a
   * switched-off strip gives the space back. Turning it off keeps the pins.
   */
  stripEnabled: boolean;
  isPinned: (symbol: string) => boolean;
  pin: (symbol: string) => void;
  unpin: (symbol: string) => void;
  toggle: (symbol: string) => void;
  increaseTileScale: () => void;
  decreaseTileScale: () => void;
  resetTileScale: () => void;
  setTileScale: (value: number) => void;
  setTileStyle: (style: TickerTileStyle) => void;
  setStripEnabled: (enabled: boolean) => void;
  resetDefaults: () => void;
  /** Restore presentation only. Pins are the user's data, not a preference. */
  resetAppearance: () => void;
}

export const useTickerPins = create<TickerPinsState>()(
  persist(
    (set, get) => ({
      pins: DEFAULT_PINS,
      tileScale: DEFAULT_TILE_SCALE,
      tileStyle: DEFAULT_TILE_STYLE,
      stripEnabled: true,
      isPinned: (symbol) => hasPin(get().pins, symbol),
      pin: (symbol) => {
        if (!exchangeAllowed(symbol)) return;
        set((st) => (hasPin(st.pins, symbol) ? st : { pins: dedupePins([...st.pins, symbol]) }));
      },
      unpin: (symbol) => set((st) => ({ pins: st.pins.filter((s) => pinKey(s) !== pinKey(symbol)) })),
      toggle: (symbol) => {
        if (!exchangeAllowed(symbol) && !hasPin(get().pins, symbol)) return;
        set((st) =>
          hasPin(st.pins, symbol)
            ? { pins: st.pins.filter((s) => pinKey(s) !== pinKey(symbol)) }
            : { pins: dedupePins([...st.pins, symbol]) },
        );
      },
      increaseTileScale: () => set((st) => ({ tileScale: clampTileScale((st.tileScale ?? DEFAULT_TILE_SCALE) + TILE_SCALE_STEP) })),
      decreaseTileScale: () => set((st) => ({ tileScale: clampTileScale((st.tileScale ?? DEFAULT_TILE_SCALE) - TILE_SCALE_STEP) })),
      resetTileScale: () => set({ tileScale: DEFAULT_TILE_SCALE }),
      setTileScale: (value) => set({ tileScale: clampTileScale(value) }),
      setTileStyle: (style) => set({ tileStyle: isTileStyle(style) ? style : DEFAULT_TILE_STYLE }),
      setStripEnabled: (enabled) => set({ stripEnabled: !!enabled }),
      resetDefaults: () => set({ pins: DEFAULT_PINS }),
      resetAppearance: () => set({ tileScale: DEFAULT_TILE_SCALE, tileStyle: DEFAULT_TILE_STYLE, stripEnabled: true }),
    }),
    {
      name: 'sterling.kite.tickerPins.v1',
      version: 7,
      migrate: (persisted: unknown) => {
        const state = (persisted ?? {}) as Partial<TickerPinsState>;
        return {
          ...state,
          pins: filterPins(state.pins),
          tileScale: clampTileScale(state.tileScale ?? DEFAULT_TILE_SCALE),
          tileStyle: isTileStyle(state.tileStyle) ? state.tileStyle : DEFAULT_TILE_STYLE,
          // Anyone upgrading had a visible strip, so keep it visible.
          stripEnabled: state.stripEnabled ?? true,
        };
      },
      merge: (persisted, current) => {
        const state = (persisted ?? {}) as Partial<TickerPinsState>;
        return { ...current, ...state, pins: filterPins(state.pins) };
      },
    },
  ),
);
