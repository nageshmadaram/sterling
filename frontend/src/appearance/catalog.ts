import {SDL_CONTROL_COLOR} from '../sdl/tokens';
export const FONTS = {
  system: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  inter: 'Inter, system-ui, sans-serif',
  stellar: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  humanist: 'Cantarell, "Segoe UI", system-ui, sans-serif',
  rounded: 'ui-rounded, "Arial Rounded MT Bold", system-ui, sans-serif',
  mono: '"JetBrains Mono", "Cascadia Code", "Liberation Mono", monospace',
  editorial: 'Georgia, "Times New Roman", serif',
  // Meridian: installed humanist sans with local fallbacks; no font files are shipped.
  meridian: '"IBM Plex Sans", "Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, sans-serif',
} as const;
export type FontId = keyof typeof FONTS;
export type ThemePreset = { id: string; name: string; family: string; dark: boolean; bg: string; surface: string; text: string; accent: string; font: FontId; radius: number; category?: string; border?: string };
/**
 * Sterling's own presets. Light and Dark are the plain base themes (no preset);
 * Magic (app-wide, light and dark) and Europe (KITE) carry complete token
 * dictionaries in their stylesheets. Other presets were retired on
 * 2026-11-05; saved choices of them fall back to Light or Dark.
 */
const palettes: Array<[string, string, boolean, string, string, string, string, FontId, number]> = [
  ["Sterling Control", "Sterling", false, SDL_CONTROL_COLOR.light['bg-canvas'], SDL_CONTROL_COLOR.light['bg-surface'], SDL_CONTROL_COLOR.light['text-primary'], SDL_CONTROL_COLOR.light['action'], "system", 8],
  ["Sterling Control Dark", "Sterling", true, SDL_CONTROL_COLOR.dark['bg-canvas'], SDL_CONTROL_COLOR.dark['bg-surface'], SDL_CONTROL_COLOR.dark['text-primary'], SDL_CONTROL_COLOR.dark['action'], "system", 8],
  // LightV2 preserves the stock Light palette; only its app navigation and account layout differ.
  ["LightV2", "Sterling", false, "#ffffff", "#ffffff", "#444444", "#ff5722", "inter", 9],
  // KITE-only Europe token system; gallery values are for its preview tile.
  ["Europe", "Sterling", false, "#f4f6f8", "#ffffff", "#17212f", "#245a9b", "inter", 8],
  // App-wide Magic token system (magicTheme.ts), Light and Dark variants.
  ["Magic", "Sterling", false, "#f6f3fc", "#ffffff", "#1f1638", "#6a3dc4", "inter", 10],
  ["Magic Dark", "Sterling", true, "#0e0b1a", "#17132d", "#f1ecff", "#b9a0ff", "inter", 10],
  // Stellar's institutional light and slate presentation palette. No external assets.
  ["Stellar", "Sterling", false, "#f6f7f6", "#ffffff", "#1b2329", "#92502b", "stellar", 12],
  ["Stellar Dark", "Sterling", true, "#0b1018", "#141d29", "#edf2f7", "#dea073", "stellar", 12],
  // Meridian: flat, tinted-neutral, teal action (meridianTheme.ts). App-wide, Light and Dark.
  ["Meridian", "Sterling", false, "#f2f4f4", "#ffffff", "#14201f", "#0b6670", "meridian", 7],
  ["Meridian Dark", "Sterling", true, "#0c1413", "#131e1d", "#eaf2f1", "#5cc7cf", "meridian", 7],
];
export const THEME_PRESETS: ThemePreset[] = palettes.map(([name, family, dark, bg, surface, text, accent, font, radius]) => ({ id: name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/-$/, ""), name: name.replace(/^Sterling\b/, 'SterlingHQ'), family: family === 'Sterling' ? 'SterlingHQ' : family, dark, bg, surface, text, accent, font, radius }));
