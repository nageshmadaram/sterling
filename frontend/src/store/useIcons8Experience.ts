import { create } from 'zustand';

export const ICONS8_OPTIONS_KEY = 'sterling.icons8.options.v1';

export type Icons8Style = 'line-awesome' | 'material-rounded' | 'fluent' | 'ios-glyphs';

export interface Icons8Options {
  /** Master toggle binding all Icons8 products into one preference */
  enabled: boolean;
  /** Icons8 Vector Icons: enhanced navigation, toolbar and action icons */
  icons: boolean;
  /** Icons8 Illustrations (Ouch!): contextual empty states and trading banners */
  illustrations: boolean;
  /** Icons8 Photos (Moose): studio portraits and avatar picker */
  photos: boolean;
  /** Locally synthesized ambient and preview audio; no licensed Fugue stream. */
  music: boolean;
  /** Local notification chime preview. This setting is not evidence of a broker fill. */
  audioFeedback: boolean;
  /** Volume level 0 - 100 */
  volume: number;
  /** Active studio avatar id */
  curatedAvatar: string;
  /** Active icon pack style (Line Awesome, Material Rounded, Fluent, iOS) */
  iconStyle: Icons8Style;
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
  iconStyle: 'line-awesome',
};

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
    iconStyle: (raw.iconStyle === 'material-rounded' || raw.iconStyle === 'fluent' || raw.iconStyle === 'ios-glyphs' || raw.iconStyle === 'line-awesome')
      ? raw.iconStyle
      : DEFAULT_ICONS8_OPTIONS.iconStyle,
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
    document.documentElement.setAttribute('data-icons8-style', options.iconStyle || 'line-awesome');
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
