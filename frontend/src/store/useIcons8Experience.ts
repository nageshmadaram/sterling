import { create } from 'zustand';

export const ICONS8_OPTIONS_KEY = 'sterling.icons8.options.v1';

/** Stroke style for Sterling Glyphs: standard 1.75, bold, square-ended or fine. */
export type Icons8Style = 'standard' | 'bold' | 'square' | 'fine';
const ICON_STYLES: readonly Icons8Style[] = ['standard', 'bold', 'square', 'fine'];
/** Saved values from retired icon styles, mapped onto the in-house styles they looked like. */
const RETIRED_ICON_STYLES: Readonly<Record<string, Icons8Style>> = {
  'line-awesome': 'standard', // asset-check: allow (migrates a retired saved value)
  'material-rounded': 'bold',
  fluent: 'square',
  'ios-glyphs': 'fine',
};

export function normalizeIconStyle(value: unknown): Icons8Style {
  if (typeof value !== 'string') return 'standard';
  if ((ICON_STYLES as readonly string[]).includes(value)) return value as Icons8Style;
  return Object.prototype.hasOwnProperty.call(RETIRED_ICON_STYLES, value) ? RETIRED_ICON_STYLES[value] : 'standard';
}
/** What a loading screen shows. 'simple' is a plain spinner with no animation. */
export type LoaderMode = 'both' | 'illustration' | 'words' | 'simple';
/** Shuffle the whole library, or always show one chosen animation per workspace. */
export type LoaderVariety = 'shuffle' | 'single';
export type LoaderFavourites = Partial<Record<'kite' | 'radio' | 'tv', string>>;
const LOADER_MODES: LoaderMode[] = ['both', 'illustration', 'words', 'simple'];

export interface Icons8Options {
  /** Master toggle for icons, illustrations, avatars and sounds */
  enabled: boolean;
  /** Sterling Glyphs beside navigation, toolbar and action labels */
  icons: boolean;
  /** Sterling illustrations: contextual empty states and trading banners */
  illustrations: boolean;
  /** Locally authored illustrated avatars for the avatar picker */
  photos: boolean;
  /** Locally synthesized ambient and preview audio; no licensed stream. */
  music: boolean;
  /** Local notification chime preview. This setting is not evidence of a broker fill. */
  audioFeedback: boolean;
  /** Volume level 0 - 100 */
  volume: number;
  /** Active studio avatar id */
  curatedAvatar: string;
  /** Stroke style of the Sterling Glyphs */
  iconStyle: Icons8Style;
  loaderMode: LoaderMode;
  loaderVariety: LoaderVariety;
  /** Animation id per workspace used when loaderVariety is 'single' */
  loaderFavourites: LoaderFavourites;
}

export const DEFAULT_ICONS8_OPTIONS: Icons8Options = {
  enabled: true,
  icons: true,
  illustrations: true,
  photos: true,
  music: true,
  audioFeedback: true,
  volume: 35,
  curatedAvatar: 'moose-quant',
  iconStyle: 'standard',
  loaderMode: 'both',
  loaderVariety: 'shuffle',
  loaderFavourites: {},
};

function normalizeFavourites(input: unknown): LoaderFavourites {
  if (!input || typeof input !== 'object' || Array.isArray(input)) return {};
  const out: LoaderFavourites = {};
  for (const key of ['kite', 'radio', 'tv'] as const) {
    const value = (input as Record<string, unknown>)[key];
    if (typeof value === 'string' && /^[a-z0-9-]{1,64}$/.test(value)) out[key] = value;
  }
  return out;
}

export function normalizeIcons8Options(input: unknown): Icons8Options {
  if (!input || typeof input !== 'object' || Array.isArray(input)) {
    return { ...DEFAULT_ICONS8_OPTIONS };
  }
  const raw = input as Record<string, unknown>;
  return {
    enabled: raw.enabled !== false,
    icons: raw.icons !== false,
    illustrations: raw.illustrations !== false,
    photos: raw.photos !== false,
    music: raw.music !== false,
    audioFeedback: raw.audioFeedback !== false,
    volume: typeof raw.volume === 'number' && !Number.isNaN(raw.volume)
      ? Math.max(0, Math.min(100, Math.round(raw.volume)))
      : DEFAULT_ICONS8_OPTIONS.volume,
    curatedAvatar: typeof raw.curatedAvatar === 'string' && raw.curatedAvatar.trim()
      ? raw.curatedAvatar.trim()
      : DEFAULT_ICONS8_OPTIONS.curatedAvatar,
    iconStyle: normalizeIconStyle(raw.iconStyle),
    loaderMode: LOADER_MODES.includes(raw.loaderMode as LoaderMode) ? raw.loaderMode as LoaderMode : DEFAULT_ICONS8_OPTIONS.loaderMode,
    loaderVariety: raw.loaderVariety === 'single' ? 'single' : 'shuffle',
    loaderFavourites: normalizeFavourites(raw.loaderFavourites),
  };
}

export function readIcons8Options(): Icons8Options {
  try {
    const item = localStorage.getItem(ICONS8_OPTIONS_KEY);
    if (!item) return { ...DEFAULT_ICONS8_OPTIONS };
    return normalizeIcons8Options(JSON.parse(item));
  } catch {
    return { ...DEFAULT_ICONS8_OPTIONS };
  }
}

function syncDomAttribute(options: Icons8Options) {
  if (typeof document !== 'undefined' && document.documentElement) {
    document.documentElement.setAttribute('data-icons8', String(options.enabled && options.icons));
    document.documentElement.setAttribute('data-icons8-style', options.iconStyle || 'standard');
  }
}

function broadcastUpdate(options: Icons8Options) {
  syncDomAttribute(options);
  if (typeof window !== 'undefined') {
    try {
      window.dispatchEvent(new CustomEvent('sterling-icons8-updated', { detail: options }));
    } catch {
      // ignore
    }
  }
}

const initialOptions = readIcons8Options();
syncDomAttribute(initialOptions);

export const useIcons8Experience = create<{
  options: Icons8Options;
  toggleMaster: () => void;
  update: (patch: Partial<Icons8Options>) => void;
  setCuratedAvatar: (avatarId: string) => void;
}>((set, get) => ({
  options: initialOptions,
  toggleMaster: () => {
    const current = get().options;
    const next: Icons8Options = { ...current, enabled: !current.enabled };
    try {
      localStorage.setItem(ICONS8_OPTIONS_KEY, JSON.stringify(next));
    } catch {
      // quota or local access error
    }
    broadcastUpdate(next);
    set({ options: next });
  },
  update: (patch: Partial<Icons8Options>) => {
    const current = get().options;
    const next = normalizeIcons8Options({ ...current, ...patch });
    try {
      localStorage.setItem(ICONS8_OPTIONS_KEY, JSON.stringify(next));
    } catch {
      // quota or local access error
    }
    broadcastUpdate(next);
    set({ options: next });
  },
  setCuratedAvatar: (avatarId: string) => {
    get().update({ curatedAvatar: avatarId });
  },
}));
