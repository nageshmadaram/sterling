/**
 * Reactive native palettes. Text tokens meet WCAG AA on their primary card /
 * canvas surfaces; disabled controls should express state without obscuring text.
 * Matches the semantic roles used in the web application's --k-* system.
 */
export type NativeThemeName = 'light' | 'dark' | 'grey' | 'stellar' | 'stellar-dark';
/** Pure presentation flag: never changes execution or financial color semantics. */
export const isStellarNativeTheme = (mode:NativeThemeName):boolean =>
  mode === 'stellar' || mode === 'stellar-dark';

const darkColors = {
  background: '#0f1115',
  bgCard: '#171a21',
  bgHeader: '#1e222b',
  border: '#424957',
  textBright: '#f4f6fa',
  textDim: '#bcc3d0',
  textMuted: '#aeb6c3',
  green: '#4ec96a',
  red: '#f07872',
  amber: '#ffb547',
  blue: '#6ba8ff',
  orange: '#ff8c55',
  onAccent: '#0f1115',
  glassBg: 'rgba(23, 26, 33, 0.9)',
  overlayScrim: 'rgba(0, 0, 0, 0.68)',
};
const lightColors: typeof darkColors = {
  background: '#ffffff',
  bgCard: '#f9f9f9',
  bgHeader: '#f1f5f9',
  border: '#cbd5e1',
  textBright: '#1e293b',
  textDim: '#475569',
  textMuted: '#586678',
  green: '#277d38',
  red: '#b72c32',
  amber: '#995d00',
  blue: '#245fdb',
  orange: '#b94714',
  onAccent: '#ffffff',
  glassBg: 'rgba(249, 249, 249, 0.94)',
  overlayScrim: 'rgba(15, 17, 21, 0.58)',
};
const greyColors: typeof darkColors = {
  ...darkColors,
  background: '#1b1c1d',
  bgCard: '#28292b',
  bgHeader: '#303134',
  border: '#4b5159',
  textDim: '#c4c7ce',
  textMuted: '#b4bbc5',
  glassBg: 'rgba(40, 41, 43, 0.94)',
  overlayScrim: 'rgba(0, 0, 0, 0.68)',
};
// Native Stellar inherits financial, safety and brand semantics from Classic.
// Only neutral visual surfaces and text roles change; no external fonts/assets.
const stellarColors: typeof darkColors = {
  ...lightColors,
  background:'#f7f5f1',bgCard:'#fffefa',bgHeader:'#f0ece5',
  border:'#a99b8b',textBright:'#201a16',textDim:'#514a44',textMuted:'#655d55',
  glassBg:'rgba(255, 253, 250, 0.94)',overlayScrim:'rgba(27, 21, 16, 0.42)',
};
const stellarDarkColors: typeof darkColors = {
  ...darkColors,
  background:'#0c0c0d',bgCard:'#1c1b1d',bgHeader:'#29282a',
  border:'#71656a',textBright:'#f4f2ef',textDim:'#d3cdc6',textMuted:'#aaa098',
  glassBg:'rgba(28, 27, 29, 0.94)',overlayScrim:'rgba(0, 0, 0, 0.68)',
};
const spacing = {xs:4, sm:8, md:12, lg:16, xl:24};
const fonts = {mono:'monospace', sans:'System'};
const borderRadius = {sm:4, md:8, lg:12};

export const theme = {colors:darkColors, spacing, fonts, borderRadius};
export type NativeThemePalette = typeof theme;
export function themeFor(mode: NativeThemeName): NativeThemePalette {
  return {...theme, colors:mode==='light'?lightColors:mode==='grey'?greyColors:mode==='stellar'?stellarColors:mode==='stellar-dark'?stellarDarkColors:darkColors};
}
