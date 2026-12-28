import {SDL_CONTROL_COLOR} from '../sdl/tokens';
import {normalizeWorkbenchPreferences,type WorkbenchPreferences} from '../components/stellar/workbenchPreferences';
import { create } from 'zustand';
import { FONTS, THEME_PRESETS, type FontId } from './catalog';
import { THEME_TOKENS } from '../styles/theme';
import { isMagicPreset } from '../styles/magicTheme';
import { isStellarPreset } from '../styles/stellarTheme';
import { isMeridianPreset, MERIDIAN_ACCENT_IDS, type MeridianAccent } from '../styles/meridianTheme';
import {isControlPreset} from '../styles/controlTheme';
import {isActiveWorkbenchAppearance} from '../styles/workbenchTheme';
export const APPEARANCE_KEY = 'sterling_appearance_v1';
export type InterfaceMode = 'classic' | 'new';
export type MeridianDensity = 'standard' | 'compact' | 'roomy';
export type MeridianHome = 'list' | 'cards';
export type MeridianTables = 'priority' | 'scroll';
export type MeridianTrading = 'classic' | 'contrast';
export type Appearance = { workbench?:WorkbenchPreferences; interfaceMode: InterfaceMode; startScreen: 'chooser' | 'overview'; interfaceGuidelines: boolean; base: 'light' | 'dark' | 'grey'; preset: string; font: FontId | 'preset'; motion: 'system' | 'off' | 'calm' | 'expressive'; background: 'plain' | 'glow' | 'grid' | 'dots'; corners: 'preset' | 'square' | 'soft'; accent: string; favorites: string[]; meridianDensity: MeridianDensity; meridianHome: MeridianHome; meridianAccent: MeridianAccent; meridianTables: MeridianTables; meridianTrading: MeridianTrading };
export const DEFAULT_APPEARANCE: Appearance = { interfaceMode:'new', startScreen: 'chooser', interfaceGuidelines: false, base: 'light', preset: 'sterling-control', font: 'preset', motion: 'system', background: 'plain', corners: 'preset', accent: '', favorites: [], meridianDensity: 'standard', meridianHome: 'list', meridianAccent: 'teal', meridianTables: 'priority', meridianTrading: 'classic' };
export function validateAppearance(raw: unknown): Appearance {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) throw new Error('Expected an appearance settings object.');
  const r = raw as Record<string, unknown>;
  if (r.interfaceGuidelines != null && typeof r.interfaceGuidelines !== 'boolean') throw new Error('Invalid interface guidelines setting.');
  const one = <T extends string>(key: string, allowed: readonly T[], fallback: T): T => {
    if (r[key] == null) return fallback;
    if (!allowed.includes(r[key] as T)) throw new Error(`Invalid ${key}.`);
    return r[key] as T;
  };
  // Retired presets (GPT, the Hallmark catalogue and the product-styled
  // gallery, removed 2026-11-05) fall back to the plain base theme without
  // rejecting the rest of the saved package (fonts, motion, accents...).
  // Anything that is not a well-formed preset id still fails validation.
  const known = ['', ...THEME_PRESETS.map(p => p.id)];
  const retired = typeof r.preset === 'string' && !known.includes(r.preset) && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(r.preset) && r.preset.length <= 48;
  const preset = retired ? '' : one('preset', known, '');
  const base = one('base', ['light', 'dark', 'grey'], 'light');
  const legacyInterfaceMode = isActiveWorkbenchAppearance(preset, base) || (preset === 'lightv2' && base === 'light') ? 'new' : 'classic';
  const accent = typeof r.accent === 'string' ? r.accent : '';
  if (accent && !/^#[0-9a-f]{6}$/i.test(accent)) throw new Error('Accent must be a six-digit hex colour.');
  return { ...(r.workbench!==undefined?{workbench:normalizeWorkbenchPreferences(r.workbench)}:{}),interfaceMode:one('interfaceMode',['classic','new'],legacyInterfaceMode),startScreen: one('startScreen', ['chooser', 'overview'], 'chooser'), interfaceGuidelines: r.interfaceGuidelines === true, base, preset, accent, font: one('font', ['preset', ...Object.keys(FONTS)] as Array<FontId | 'preset'>, 'preset'),
    motion: one('motion', ['system', 'off', 'calm', 'expressive'], 'system'),
    background: one('background', ['plain', 'glow', 'grid', 'dots'], 'plain'),
    corners: one('corners', ['preset', 'square', 'soft'], 'preset'),
    meridianDensity: one('meridianDensity', ['standard', 'compact', 'roomy'], 'standard'),
    meridianHome: one('meridianHome', ['list', 'cards'], 'list'),
    meridianAccent: one('meridianAccent', MERIDIAN_ACCENT_IDS, 'teal'),
    meridianTables: one('meridianTables', ['priority', 'scroll'], 'priority'),
    meridianTrading: one('meridianTrading', ['classic', 'contrast'], 'classic'),
    favorites: Array.isArray(r.favorites) ? [...new Set(r.favorites.filter((id): id is string => typeof id === 'string' && THEME_PRESETS.some(p => p.id === id)))] : [] };
}
function load(): Appearance { try { const saved = localStorage.getItem(APPEARANCE_KEY); if(saved)return validateAppearance(JSON.parse(saved)); const base=localStorage.getItem('sterling_theme')==='dark'||localStorage.getItem('sterling_theme')==='grey'?'dark':'light'; return {...DEFAULT_APPEARANCE,base,preset:base==='dark'?'sterling-control-dark':'sterling-control'}; } catch { return { ...DEFAULT_APPEARANCE }; } }
export const useAppearance = create<{ settings: Appearance; update: (patch: Partial<Appearance>) => void; replace: (settings: Appearance) => void }>((set, get) => ({
  settings: load(),
  update: patch => get().replace(validateAppearance({ ...get().settings, ...patch })),
  replace: settings => { const valid = validateAppearance(settings); try { localStorage.setItem(APPEARANCE_KEY, JSON.stringify(valid)); } catch { /* session still works */ } set({ settings: valid }); },
}));
function blend(a: string, b: string, ratio: number): string {
  const parse = (s: string) => s.slice(1).match(/.{2}/g)!.map(v => parseInt(v, 16));
  return '#' + parse(a).map((v, i) => Math.round(v * (1 - ratio) + parse(b)[i] * ratio).toString(16).padStart(2, '0')).join('');
}
/** Derived secondary text must remain readable on both material surfaces. */
function materialText(text: string, surface: string, bg: string, amount: number): string {
  const luminance = (hex: string) => {
    const c = hex.slice(1).match(/../g)!.map(v => {
      const n = parseInt(v,16)/255;
      return n <= .04045 ? n/12.92 : ((n+.055)/1.055)**2.4;
    });
    return c[0]*.2126+c[1]*.7152+c[2]*.0722;
  };
  const ratio = (a:string,b:string) => {
    const x=luminance(a),y=luminance(b);
    return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);
  };
  for (let step=0;step<=100;step++) {
    const color=blend(text,surface,amount*(1-step/100));
    if ([surface,bg].every(background=>ratio(color,background)>=4.5)) return color;
  }
  return text;
}
/** Keep custom accent foreground pairs legible without silently changing
 * the canonical Kite colors when a user selects an ordinary preset. */
function accentFill(accent: string, base: string): string {
  const foreground = base === 'light' ? '#ffffff' : '#0f1115';
  const destination = base === 'light' ? '#000000' : '#ffffff';
  const luminance = (hex: string): number => {
    const rgb = hex.slice(1).match(/.{2}/g)!.map(channel => {
      const v = parseInt(channel, 16) / 255;
      return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
    });
    return rgb[0] * .2126 + rgb[1] * .7152 + rgb[2] * .0722;
  };
  const ratio = (a: string, b: string): number => {
    const x = luminance(a), y = luminance(b);
    return (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
  };
  if (ratio(accent, foreground) >= 4.5) return accent;
  // Bounded monotone blend toward maximum foreground contrast.
  for (let step = 1; step <= 100; step++) {
    const candidate = blend(accent, destination, step / 100);
    if (ratio(candidate, foreground) >= 4.5) return candidate;
  }
  return destination;
}
/** Presentation-only: retain any explicitly chosen accent and maintain AA
 * normal-text contrast against all warm-action interaction states. */
function actionPalette(accent: string, base: string): Record<string,string> {
  const dark=base!=='light', surface=dark?'#171a21':'#ffffff';
  const bg=blend(surface,accent,dark?.10:.06);
  const hover=blend(surface,accent,dark?.15:.10);
  const pressed=blend(surface,accent,dark?.20:.14);
  const luminance=(hex:string):number=>{
    const rgb=hex.slice(1).match(/.{2}/g)!.map(part=>{
      const n=parseInt(part,16)/255;return n<=.04045?n/12.92:((n+.055)/1.055)**2.4;
    });
    return rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722;
  };
  const contrast=(a:string,b:string):number=>{
    const x=luminance(a),y=luminance(b);
    return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);
  };
  const target=dark?'#ffffff':'#000000';
  let ink=target;
  for(let step=0;step<=100;step++){
    const candidate=blend(accent,target,step/100);
    if([bg,hover,pressed].every(background=>contrast(candidate,background)>=4.5)){ink=candidate;break;}
  }
  return {bg,ink,border:ink,hover,pressed};
}
/** Applies only visual tokens. Trading semantics and execution state are untouched. */
export function applyAppearance(settings: Appearance, base: string, workspace = 'kite'): void {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;
  root.dataset.interfaceMode = settings.interfaceMode;
  // Remove our previous overrides so switching back to stock themes fully restores them.
  for (const [name] of THEME_TOKENS) root.style.removeProperty(`--k-${name}`);
  for (const name of ['bg','bg-card','bg-surface','bg-input','border','border-light','text-primary','text-muted','text-dim','text-faint','brand','brand-1','brand-2','brand-3','brand-grad','blue','app-font','k-font','appearance-font','appearance-radius','sm-bg','sm-surface','sm-text','sm-border','color-bg-body','color-bg-default','color-text-default','st-ui-canvas','st-ui-surface','st-ui-surface-muted','st-ui-surface-hover','st-ui-selected','st-ui-line','st-ui-line-strong','st-ui-ink','st-ui-ink-muted','st-ui-shadow','st-ui-shadow-overlay','st-ui-radius-xs','st-ui-radius-sm','st-ui-radius-md','st-ui-radius-lg','st-ui-radius-overlay','st-custom-accent']) root.style.removeProperty(`--${name}`);
  root.dataset.workspace = workspace;
  const candidate = THEME_PRESETS.find(p => p.id === settings.preset);
  const europeOutsideKite = candidate?.id === 'europe' && workspace !== 'kite';
  const p = candidate && (candidate.dark ? base !== 'light' : base === 'light')
    && (candidate.id !== 'europe' || workspace === 'kite') ? candidate : undefined;
  root.dataset.appearance = p?.id ?? 'default';
  // Meridian options: attributes exist only while Meridian is active, so no other theme can read them.
  for (const name of ['meridianDensity', 'meridianHome', 'meridianAccent', 'meridianTables', 'meridianTrading']) delete root.dataset[name];
  if (isMeridianPreset(p?.id)) {
    root.dataset.meridianDensity = settings.meridianDensity;
    root.dataset.meridianHome = settings.meridianHome;
    root.dataset.meridianAccent = settings.meridianAccent;
    root.dataset.meridianTables = settings.meridianTables;
    root.dataset.meridianTrading = settings.meridianTrading;
  }
  root.dataset.appearanceMotion = europeOutsideKite ? 'system' : settings.motion;
  root.dataset.appearanceBackground = europeOutsideKite ? 'plain' : settings.background;
  const put = (key: string, value: string) => root.style.setProperty(`--${key}`, value);
  // Europe (europeTheme.ts) and Magic (magicTheme.ts) carry complete semantic
  // dictionaries in the theme stylesheet. Avoid inline values that would
  // defeat their scoped cascade.
  const semantic = p?.id === 'lightv2' || p?.id === 'europe' || isMagicPreset(p?.id) || isStellarPreset(p?.id) || isMeridianPreset(p?.id) || isControlPreset(p?.id);
  // Stellar shares its surfaces with the TV and Radio players through the
  // validated media material hand-off (useMediaMaterial).
  if (p && (isStellarPreset(p.id) || isControlPreset(p.id))) {
    put('sm-bg', p.bg);
    put('sm-surface', p.surface);
    put('sm-text', p.text);
    put('sm-border', isControlPreset(p.id) ? (p.dark ? SDL_CONTROL_COLOR.dark['border-default'] : SDL_CONTROL_COLOR.light['border-default']) : (p.dark ? '#35465c' : '#d6deda'));
    if (!isControlPreset(p.id)) put('text-muted', p.dark ? '#97a8bd' : '#606d77');
  }
  // A preset may change surfaces, not silently replace Kite's orange/blue/green identity.
  // Only an explicitly chosen custom accent may recolor Kite controls.
  const accent = europeOutsideKite ? '' : (workspace === 'kite' ? settings.accent : (settings.accent || (semantic ? '' : p?.accent)));
  if (accent) {
    put('brand-1', accent);
    put('brand-2', accent);
    put('brand-3', accent);
    put('brand-grad', `linear-gradient(95deg, ${accent}, ${accent})`);
    // Presets can style utility chrome but never rewrite Kite's canonical
    // blue, orange, buy/sell or warning tokens.
    for (const name of ['brand', 'blue']) put(name, accent);
    if (settings.accent) {
      // An explicit user's custom accent may recolor Kite identity, but must
      // update the WHOLE palette family, including accessible inverse fills.
      // A partial override made borders one hue and primary buttons another.
      const fill = accentFill(settings.accent, base);
      // Appearance-only overrides; cleared by THEME_TOKENS on preference reset.
      for(const [name,value] of Object.entries(actionPalette(settings.accent,base)))
        put(`k-action-${name}`,value);
      put('k-on-brand','var(--k-on-accent)');
      put('k-on-orange','var(--k-on-accent)');
      if (isStellarPreset(p?.id)) put('st-custom-accent', fill);
      for (const name of [
        'k-brand', 'k-brand-deep', 'k-orange', 'k-kite-orange',
        'k-blue', 'k-blue-kite', 'k-kite-blue',
      ]) put(name, accent);
      for (const name of [
        'k-brand-fill', 'k-orange-fill', 'k-kite-orange-fill',
        'k-blue-fill', 'k-blue-kite-fill', 'k-kite-blue-fill',
      ]) put(name, fill);
    }
  }
  const font = settings.font === 'preset' ? p?.font ?? 'inter' : settings.font;
  put('app-font',FONTS[font]); put('k-font',FONTS[font]); put('appearance-font',FONTS[font]);
  put('appearance-radius', `${settings.corners === 'square' ? 0 : settings.corners === 'soft' ? 18 : p?.radius ?? 9}px`);
  root.dispatchEvent(new Event('sterling-appearance-change'));
}

export const useInterfaceGuidelines = () => useAppearance(s => s.settings.interfaceGuidelines);
