import { create } from 'zustand';
import { DENSITY_ORDER, DEFAULT_DENSITY, MIN_USER_SCALE, MAX_USER_SCALE, type Density } from '../utils/viewportScale';

const STORAGE_KEY = 'sterling_underlying';
const THEME_KEY = 'sterling_theme';
const THEME_DEFAULT_MIGRATION_KEY = 'sterling_theme_default_migrated_v1';
const MODE_KEY = 'sterling_app_mode';

type Theme = 'dark' | 'grey' | 'light';

const DEFAULT_THEME: Theme = 'light';
const THEME_CYCLE: Theme[] = ['light', 'dark', 'grey'];

function isTheme(value: string | null): value is Theme {
  return value === 'dark' || value === 'grey' || value === 'light';
}

function applyThemeToDocument(theme: Theme): void {
  if (typeof document === 'undefined') return;
  document.documentElement.setAttribute('data-theme', theme);
  document.documentElement.style.colorScheme = theme === 'light' ? 'light' : 'dark';
}

function migrateThemeDefault(): Theme {
  try {
    localStorage.setItem(THEME_KEY, DEFAULT_THEME);
    localStorage.setItem(THEME_DEFAULT_MIGRATION_KEY, 'true');
  } catch { /* ignore */ }
  return DEFAULT_THEME;
}

function loadTheme(): Theme {
  try {
    // Chrome and Chromium keep separate localStorage. Existing Chromium profiles may
    // still carry the old dark/grey terminal preference, so migrate every profile
    // once to the Kite-light default. Explicit user changes after this are honored.
    if (localStorage.getItem(THEME_DEFAULT_MIGRATION_KEY) !== 'true') {
      return migrateThemeDefault();
    }
    const saved = localStorage.getItem(THEME_KEY);
    return isTheme(saved) ? saved : DEFAULT_THEME;
  } catch { return DEFAULT_THEME; }
}

function loadUnderlying(): string {
  try {
    let val = localStorage.getItem(STORAGE_KEY) || 'NIFTY';
    if (val.includes('-')) {
      val = val.split('-')[0];
      try { localStorage.setItem(STORAGE_KEY, val); } catch { /* ignore */ }
    }
    return val;
  } catch {
    return 'NIFTY';
  }
}

function loadMode(): 'basic' | 'pro' {
  try { return (localStorage.getItem(MODE_KEY) as 'basic' | 'pro') || 'basic'; }
  catch { return 'basic'; }
}

const ENGINE_KEY = 'sterling_engine_mode';
function loadEngineMode(): 'sterling' | 'grok' {
  try { return (localStorage.getItem(ENGINE_KEY) as 'sterling' | 'grok') || 'sterling'; }
  catch { return 'sterling'; }
}

const ZOOM_KEY = 'sterling_zoom';
function loadZoom(): number {
  try { return parseFloat(localStorage.getItem(ZOOM_KEY) || '1') || 1; }
  catch { return 1; }
}

const DENSITY_KEY = 'sterling_density';
const AUTOFIT_KEY = 'sterling_autofit';
function loadDensity(): Density {
  try {
    const v = localStorage.getItem(DENSITY_KEY);
    return DENSITY_ORDER.includes(v as Density) ? (v as Density) : DEFAULT_DENSITY;
  } catch { return DEFAULT_DENSITY; }
}
/**
 * Defaults OFF, so the app renders 1:1 like every other site.
 *
 * There are two incompatible readings of "the same on every monitor". Holding
 * the layout constant makes every screen show the same content, but text size
 * then follows the panel's pixel density. Holding text size constant is what
 * YouTube and essentially everything else does — render 1:1 and trust the
 * platform's scale factor, which exists to keep a CSS pixel about 1/96 inch —
 * and let the amount of content vary with the room.
 *
 * Text size wins the default. It is the convention users already have from
 * every other application, and the board adapts by dropping columns rather
 * than clipping (see board/columnFit.ts), which is what made 1:1 viable here.
 */
function loadAutoFit(): boolean {
  try { return localStorage.getItem(AUTOFIT_KEY) === 'true'; }
  catch { return false; }
}

interface StoreState {
  selectedUnderlying: string;
  setSelectedUnderlying: (u: string) => void;
  tradingMode: string;
  setTradingMode: (mode: string) => void;
  routerMode: string;
  setRouterMode: (mode: string) => void;
  theme: Theme;
  toggleTheme: () => void;
  setTheme: (t: Theme) => void;
  /**
   * Flip light <-> dark for the app-level icon.
   *
   * Distinct from `toggleTheme`, which cycles all three: an icon that shows a
   * moon has to produce dark, not "whatever is next in the list". Grey stays
   * reachable from the status bar.
   */
  toggleLightDark: () => void;
  appMode: 'basic' | 'pro';
  setAppMode: (m: 'basic' | 'pro') => void;
  engineMode: 'sterling' | 'grok';
  setEngineMode: (m: 'sterling' | 'grok') => void;
  /** The user's manual multiplier, applied on top of the monitor fit. */
  zoomLevel: number;
  setZoomLevel: (z: number) => void;
  /** How much of the app to fit on screen at once. */
  density: Density;
  setDensity: (d: Density) => void;
  /** Off renders 1:1 with the browser, as the app did before normalisation. */
  autoFitDensity: boolean;
  setAutoFitDensity: (on: boolean) => void;
  resetUI: () => void;
}

export const useStore = create<StoreState>((set) => ({
  selectedUnderlying: loadUnderlying(),
  setSelectedUnderlying: (u) => {
    try { localStorage.setItem(STORAGE_KEY, u); } catch { /* ignore */ }
    set({ selectedUnderlying: u });
  },
  tradingMode: 'swing',
  setTradingMode: (mode) => set({ tradingMode: mode }),
  routerMode: 'live',
  setRouterMode: (mode) => set({ routerMode: mode }),
  theme: loadTheme(),
  setTheme: (t: Theme) => {
    try {
      localStorage.setItem(THEME_KEY, t);
      localStorage.setItem(THEME_DEFAULT_MIGRATION_KEY, 'true');
    } catch { /* ignore */ }
    applyThemeToDocument(t);
    set({ theme: t });
  },
  toggleLightDark: () => set((s) => {
    const next: Theme = s.theme === 'light' ? 'dark' : 'light';
    try {
      localStorage.setItem(THEME_KEY, next);
      localStorage.setItem(THEME_DEFAULT_MIGRATION_KEY, 'true');
    } catch { /* ignore */ }
    applyThemeToDocument(next);
    return { theme: next };
  }),
  toggleTheme: () => set((s) => {
    const idx = THEME_CYCLE.indexOf(s.theme);
    const next = THEME_CYCLE[(idx + 1) % THEME_CYCLE.length] ?? DEFAULT_THEME;
    try {
      localStorage.setItem(THEME_KEY, next);
      localStorage.setItem(THEME_DEFAULT_MIGRATION_KEY, 'true');
    } catch { /* ignore */ }
    applyThemeToDocument(next);
    return { theme: next };
  }),
  appMode: loadMode(),
  setAppMode: (m) => {
    try { localStorage.setItem(MODE_KEY, m); } catch { /* ignore */ }
    set({ appMode: m });
  },
  engineMode: loadEngineMode(),
  setEngineMode: (m) => {
    try { localStorage.setItem(ENGINE_KEY, m); } catch { /* ignore */ }
    set({ engineMode: m });
  },
  zoomLevel: loadZoom(),
  setZoomLevel: (z) => {
    const clamped = Math.max(MIN_USER_SCALE, Math.min(MAX_USER_SCALE, z));
    try { localStorage.setItem(ZOOM_KEY, clamped.toString()); } catch { /* ignore */ }
    set({ zoomLevel: clamped });
  },
  density: loadDensity(),
  setDensity: (d) => {
    try { localStorage.setItem(DENSITY_KEY, d); } catch { /* ignore */ }
    set({ density: d });
  },
  autoFitDensity: loadAutoFit(),
  setAutoFitDensity: (on) => {
    try { localStorage.setItem(AUTOFIT_KEY, String(on)); } catch { /* ignore */ }
    set({ autoFitDensity: on });
  },
  resetUI: () => {
    try {
      localStorage.setItem(ZOOM_KEY, '1');
      localStorage.setItem(DENSITY_KEY, DEFAULT_DENSITY);
      localStorage.setItem(AUTOFIT_KEY, 'false');
      localStorage.setItem(THEME_KEY, DEFAULT_THEME);
      localStorage.setItem(THEME_DEFAULT_MIGRATION_KEY, 'true');
    } catch { /* ignore */ }
    applyThemeToDocument(DEFAULT_THEME);
    set({ zoomLevel: 1, density: DEFAULT_DENSITY, autoFitDensity: false, theme: DEFAULT_THEME });
  },
}));

export const useSelectedUnderlying = () =>
  useStore((s) => s.selectedUnderlying);

export const useSetSelectedUnderlying = () =>
  useStore((s) => s.setSelectedUnderlying);

export const useTradingModeStore = () =>
  useStore((s) => s.tradingMode);

export const useSetTradingModeStore = () =>
  useStore((s) => s.setTradingMode);

export const useRouterModeStore = () =>
  useStore((s) => s.routerMode);

export const useSetRouterModeStore = () =>
  useStore((s) => s.setRouterMode);

export type { Theme };
export { DEFAULT_THEME, THEME_DEFAULT_MIGRATION_KEY };
export const useTheme = () => useStore((s) => s.theme);
export const useSetTheme = () => useStore((s) => s.setTheme);
export const useToggleLightDark = () => useStore((s) => s.toggleLightDark);
export const useToggleTheme = () => useStore((s) => s.toggleTheme);
export const useAppMode = () => useStore((s) => s.appMode);
export const useSetAppMode = () => useStore((s) => s.setAppMode);

export const useZoomLevel = () => useStore((s) => s.zoomLevel);
export const useDensity = () => useStore((s) => s.density);
export const useSetDensity = () => useStore((s) => s.setDensity);
export const useAutoFitDensity = () => useStore((s) => s.autoFitDensity);
export const useSetAutoFitDensity = () => useStore((s) => s.setAutoFitDensity);
export const useSetZoomLevel = () => useStore((s) => s.setZoomLevel);
export const useResetUI = () => useStore((s) => s.resetUI);

export const useEngineMode = () => useStore((s) => s.engineMode);
export const useSetEngineMode = () => useStore((s) => s.setEngineMode);

