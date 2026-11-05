export const FONTS = {
  system: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  inter: 'Inter, system-ui, sans-serif',
  stellar: '-apple-system, BlinkMacSystemFont, "Inter", system-ui, sans-serif',
  humanist: 'Cantarell, "Segoe UI", system-ui, sans-serif',
  rounded: 'ui-rounded, "Arial Rounded MT Bold", system-ui, sans-serif',
  mono: '"JetBrains Mono", "Cascadia Code", "Liberation Mono", monospace',
  editorial: 'Georgia, "Times New Roman", serif',
} as const;
export type FontId = keyof typeof FONTS;
export type ThemePreset = { id: string; name: string; family: string; dark: boolean; bg: string; surface: string; text: string; accent: string; font: FontId; radius: number; category?: string; border?: string };
/**
 * Sterling's own presets. Light and Dark are the plain base themes (no preset);
 * Magic/Stellar (app-wide, light and dark) and Europe (KITE) carry complete token
 * dictionaries in their stylesheets. Other presets were retired on
 * 2026-11-05; saved choices of them fall back to Light or Dark.
 */
const palettes: Array<[string, string, boolean, string, string, string, string, FontId, number]> = [
  // KITE-only Europe token system; gallery values are for its preview tile.
  ["Europe", "Sterling", false, "#f4f6f8", "#ffffff", "#17212f", "#245a9b", "inter", 8],
  // App-wide Magic token system (magicTheme.ts), Light and Dark variants.
  ["Magic", "Sterling", false, "#f6f3fc", "#ffffff", "#1f1638", "#6a3dc4", "inter", 10],
  ["Magic Dark", "Sterling", true, "#0e0b1a", "#17132d", "#f1ecff", "#b9a0ff", "inter", 10],
  // First-party Stellar material; no third-party artwork, fonts or skins.
  ["Stellar", "Sterling", false, "#f7f5f1", "#fffefa", "#201a16", "#92502b", "stellar", 10],
  ["Stellar Dark", "Sterling", true, "#0c0c0d", "#1c1b1d", "#f4f2ef", "#dea073", "stellar", 10],
];
export const THEME_PRESETS: ThemePreset[] = palettes.map(([name, family, dark, bg, surface, text, accent, font, radius]) => ({ id: name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/-$/, ""), name, family, dark, bg, surface, text, accent, font, radius }));
