import { HALLMARK_A } from './hallmarkCatalogA';
import { HALLMARK_B } from './hallmarkCatalogB';
import { HALLMARK_C } from './hallmarkCatalogC';

export const FONTS = {
  system: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  inter: 'Inter, system-ui, sans-serif',
  humanist: 'Cantarell, "Segoe UI", system-ui, sans-serif',
  rounded: 'ui-rounded, "Arial Rounded MT Bold", system-ui, sans-serif',
  mono: '"JetBrains Mono", "Cascadia Code", "Liberation Mono", monospace',
  editorial: 'Georgia, "Times New Roman", serif',
} as const;
export type FontId = keyof typeof FONTS;
export type ThemePreset = { id: string; name: string; family: string; dark: boolean; bg: string; surface: string; text: string; accent: string; font: FontId; radius: number; category?: string; border?: string };
// Locally rendered inspiration palettes; no external fonts or assets are required.
const palettes: Array<[string, string, boolean, string, string, string, string, FontId, number]> = [
  // KITE-only Europe token system; gallery values are for its preview tile.
  ["Europe", "Sterling", false, "#f4f6f8", "#ffffff", "#17212f", "#245a9b", "inter", 8],
  // App-wide Magic token system (magicTheme.ts), Light and Dark variants.
  ["Magic", "Sterling", false, "#f6f3fc", "#ffffff", "#1f1638", "#6a3dc4", "inter", 10],
  ["Magic Dark", "Sterling", true, "#0e0b1a", "#17132d", "#f1ecff", "#b9a0ff", "inter", 10],
  ["Cupertino", "Apple", false, "#f3f6fc", "#ffffff", "#17202e", "#2563eb", "rounded", 16],
  ["Graphite", "Apple", true, "#19131a", "#2b202b", "#f0f3f8", "#ffb86c", "rounded", 16],
  ["Sequoia", "Apple", true, "#141726", "#24263b", "#f0f3f8", "#c4a5ff", "rounded", 16],
  ["Sonoma", "Apple", false, "#eff7f4", "#ffffff", "#17202e", "#0f766e", "rounded", 16],
  ["Silver", "Apple", false, "#f3f6fc", "#ffffff", "#17202e", "#be185d", "rounded", 16],
  ["Mint", "Apple", true, "#19131a", "#2b202b", "#f0f3f8", "#ff8f87", "rounded", 16],
  ["Aubergine", "Ubuntu", true, "#141726", "#24263b", "#f0f3f8", "#7dd3fc", "humanist", 8],
  ["Oracular", "Ubuntu", false, "#eff7f4", "#ffffff", "#17202e", "#166534", "humanist", 8],
  ["Jammy", "Ubuntu", true, "#111827", "#1b2433", "#f0f3f8", "#81a8ff", "humanist", 8],
  ["Orange", "Ubuntu", false, "#faf6ef", "#ffffff", "#17202e", "#b45309", "humanist", 8],
  ["Sand", "Ubuntu", false, "#f6f3fc", "#ffffff", "#17202e", "#7c3aed", "humanist", 8],
  ["GNOME", "Linux", false, "#eff7f4", "#ffffff", "#17202e", "#0f766e", "humanist", 8],
  ["KDE", "Linux", false, "#f3f6fc", "#ffffff", "#17202e", "#be185d", "humanist", 8],
  ["Breeze", "Linux", true, "#19131a", "#2b202b", "#f0f3f8", "#ff8f87", "humanist", 8],
  ["Pop", "Linux", false, "#f6f3fc", "#ffffff", "#17202e", "#0369a1", "humanist", 8],
  ["Elementary", "Linux", false, "#eff7f4", "#ffffff", "#17202e", "#166534", "humanist", 8],
  ["Mint Desktop", "Linux", true, "#111827", "#1b2433", "#f0f3f8", "#81a8ff", "humanist", 8],
  ["Matrix", "Terminal", true, "#19131a", "#2b202b", "#f0f3f8", "#ffb86c", "mono", 0],
  ["Amber", "Terminal", true, "#141726", "#24263b", "#f0f3f8", "#c4a5ff", "mono", 0],
  ["Phosphor", "Terminal", true, "#102024", "#193330", "#f0f3f8", "#5eead4", "mono", 0],
  ["Ocean Terminal", "Terminal", true, "#111827", "#1b2433", "#f0f3f8", "#f9a8d4", "mono", 0],
  ["Dracula", "Terminal", true, "#19131a", "#2b202b", "#f0f3f8", "#ff8f87", "mono", 0],
  ["Nord", "Terminal", true, "#141726", "#24263b", "#f0f3f8", "#7dd3fc", "mono", 0],
  ["Tokyo Night", "Terminal", true, "#102024", "#193330", "#f0f3f8", "#86efac", "mono", 0],
  ["Gruvbox", "Terminal", true, "#111827", "#1b2433", "#f0f3f8", "#81a8ff", "mono", 0],
  ["Catppuccin", "Terminal", true, "#19131a", "#2b202b", "#f0f3f8", "#ffb86c", "mono", 0],
  ["One Dark", "Terminal", true, "#141726", "#24263b", "#f0f3f8", "#c4a5ff", "mono", 0],
  ["Black & White", "Monochrome", false, "#f5f5f5", "#ffffff", "#17202e", "#0f766e", "system", 8],
  ["Paper", "Monochrome", false, "#f5f5f5", "#ffffff", "#17202e", "#be185d", "system", 8],
  ["Ink", "Monochrome", true, "#090909", "#1c1c1c", "#f0f3f8", "#ff8f87", "system", 8],
  ["Charcoal", "Monochrome", true, "#090909", "#1c1c1c", "#f0f3f8", "#7dd3fc", "system", 8],
  ["Platinum", "Monochrome", false, "#f5f5f5", "#ffffff", "#17202e", "#166534", "system", 8],
  ["Oxygen", "OnePlus", false, "#f3f6fc", "#ffffff", "#17202e", "#2563eb", "rounded", 8],
  ["Crimson", "OnePlus", false, "#faf6ef", "#ffffff", "#17202e", "#b45309", "rounded", 8],
  ["Carbon", "OnePlus", true, "#141726", "#24263b", "#f0f3f8", "#c4a5ff", "rounded", 8],
  ["Jade", "OnePlus", false, "#eff7f4", "#ffffff", "#17202e", "#0f766e", "rounded", 8],
  ["Glyph", "Nothing", false, "#f3f6fc", "#ffffff", "#17202e", "#be185d", "mono", 4],
  ["Dot Matrix", "Nothing", false, "#faf6ef", "#ffffff", "#17202e", "#b91c1c", "mono", 4],
  ["Porcelain", "Nothing", true, "#141726", "#24263b", "#f0f3f8", "#7dd3fc", "mono", 4],
  ["Obsidian", "Nothing", true, "#102024", "#193330", "#f0f3f8", "#86efac", "mono", 4],
  ["Forest", "Nature", false, "#f3f6fc", "#ffffff", "#17202e", "#2563eb", "system", 8],
  ["Sage", "Nature", false, "#faf6ef", "#ffffff", "#17202e", "#b45309", "system", 8],
  ["Ocean", "Nature", true, "#141726", "#24263b", "#f0f3f8", "#c4a5ff", "system", 8],
  ["Lagoon", "Nature", false, "#eff7f4", "#ffffff", "#17202e", "#0f766e", "system", 8],
  ["Desert", "Nature", false, "#f3f6fc", "#ffffff", "#17202e", "#be185d", "system", 8],
  ["Sunset", "Nature", true, "#19131a", "#2b202b", "#f0f3f8", "#ff8f87", "system", 8],
  ["Glacier", "Nature", false, "#f6f3fc", "#ffffff", "#17202e", "#0369a1", "system", 8],
  ["Lavender", "Nature", false, "#eff7f4", "#ffffff", "#17202e", "#166534", "system", 8],
  ["Rose Quartz", "Studio", false, "#f3f6fc", "#ffffff", "#17202e", "#2563eb", "system", 8],
  ["Cobalt", "Studio", false, "#faf6ef", "#ffffff", "#17202e", "#b45309", "system", 8],
  ["Solar", "Studio", true, "#141726", "#24263b", "#f0f3f8", "#c4a5ff", "system", 8],
  ["Peach", "Studio", false, "#eff7f4", "#ffffff", "#17202e", "#0f766e", "system", 8],
  ["Indigo", "Studio", false, "#f3f6fc", "#ffffff", "#17202e", "#be185d", "system", 8],
  ["Midnight", "Studio", true, "#19131a", "#2b202b", "#f0f3f8", "#ff8f87", "system", 8],
  ["Burgundy", "Studio", true, "#141726", "#24263b", "#f0f3f8", "#7dd3fc", "system", 8],
  ["Matcha", "Studio", false, "#eff7f4", "#ffffff", "#17202e", "#166534", "system", 8],
  ["Slate", "Studio", true, "#111827", "#1b2433", "#f0f3f8", "#81a8ff", "system", 8],
  ["Copper", "Studio", false, "#faf6ef", "#ffffff", "#17202e", "#b45309", "system", 8],
];
/**
 * Neutral display names for presets first named after other companies'
 * products, operating systems and theme projects. Ids still derive from the
 * original names so every saved preference keeps working.
 */
const DISPLAY_NAMES: Record<string, string> = {
  Cupertino: "Harbor", Sequoia: "Redwood", Sonoma: "Vineyard", Oracular: "Oracle Bay", Jammy: "Jam",
  GNOME: "Meadow", KDE: "Prism", Elementary: "Primer", "Mint Desktop": "Mint Leaf", Oxygen: "Oxide",
  Glyph: "Pulse Light", Dracula: "Nocturne", Nord: "Fjord", "Tokyo Night": "Neon City",
  Gruvbox: "Retro Groove", Catppuccin: "Mocha", "One Dark": "Deep Night",
};
const DISPLAY_FAMILIES: Record<string, string> = { Apple: "Soft Glass", Ubuntu: "Warm Desktop", Linux: "Desktop", OnePlus: "Vivid", Nothing: "Dot" };
export const THEME_PRESETS: ThemePreset[] = palettes.map(([name, family, dark, bg, surface, text, accent, font, radius]) => ({ id: name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/-$/, ""), name: DISPLAY_NAMES[name] ?? name, family: DISPLAY_FAMILIES[family] ?? family, dark, bg, surface, text, accent, font, radius }));
// Signature palettes make the desktop-inspired presets recognizable.
const signatures: Record<string, Partial<ThemePreset>> = {
  cupertino:{bg:'#f5f5f7',surface:'#ffffff',accent:'#0071e3'}, graphite:{bg:'#161617',surface:'#242426',accent:'#a6c8ff'},
  aubergine:{bg:'#2c001e',surface:'#3d1932',accent:'#ff9a56'}, oracular:{bg:'#fbf5f0',surface:'#ffffff',accent:'#b73b0d'},
  gnome:{bg:'#f6f5f4',surface:'#ffffff',accent:'#1c71d8'}, kde:{bg:'#eff0f1',surface:'#ffffff',accent:'#1d6b9b'},
  matrix:{bg:'#020b05',surface:'#0b1910',accent:'#67ed84'}, amber:{bg:'#120e03',surface:'#241b09',accent:'#ffd178'},
  dracula:{bg:'#282a36',surface:'#343746',accent:'#bd93f9'}, nord:{bg:'#2e3440',surface:'#3b4252',accent:'#88c0d0'},
  'tokyo-night':{bg:'#16161e',surface:'#24283b',accent:'#7aa2f7'}, gruvbox:{bg:'#282828',surface:'#3c3836',accent:'#fabd2f'},
  catppuccin:{bg:'#1e1e2e',surface:'#313244',accent:'#cba6f7'}, 'one-dark':{bg:'#21252b',surface:'#282c34',accent:'#61afef'},
  'black-white':{bg:'#f5f5f5',surface:'#ffffff',accent:'#222222'}, ink:{bg:'#080808',surface:'#191919',accent:'#eeeeee'},
  oxygen:{bg:'#f5f6f8',surface:'#ffffff',accent:'#b6212a'}, carbon:{bg:'#101114',surface:'#202126',accent:'#ff7177'},
  glyph:{bg:'#f3f3ef',surface:'#ffffff',accent:'#b72025'}, 'dot-matrix':{bg:'#f5f3ef',surface:'#ffffff',accent:'#ae181f'},
  obsidian:{bg:'#050505',surface:'#181818',accent:'#ff7575'}, forest:{bg:'#eff5ef',surface:'#ffffff',accent:'#256940'},
};
for (const p of THEME_PRESETS) Object.assign(p, signatures[p.id] ?? {});

/** Source-derived Hallmark v2 catalog; IDs are namespaced to prevent collisions
 * with the existing Sterling themes (Cobalt, Ink, Midnight, Studio, etc.). */
export const HALLMARK_THEMES: ThemePreset[] = [...HALLMARK_A, ...HALLMARK_B, ...HALLMARK_C].map(theme => ({ ...theme }));
THEME_PRESETS.push(...HALLMARK_THEMES);
