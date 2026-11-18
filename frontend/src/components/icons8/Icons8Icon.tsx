import React from 'react';
import { useIcons8Experience, type Icons8Style } from '../../store/useIcons8Experience';
import { GLYPHS, hasGlyph } from '../../art/glyphs';

/**
 * Icon names the app has always asked for. Every one resolves to an original
 * Sterling Glyph (src/art/glyphs); any Sterling glyph name is accepted too.
 */
export type Icons8Glyph =
  | 'home' | 'dashboard' | 'signals' | 'watchlist' | 'terminal' | 'replay' | 'astro' | 'pcr'
  | 'orders' | 'holdings' | 'positions' | 'markets' | 'more' | 'data' | 'backtest' | 'settings'
  | 'connect' | 'help' | 'changelog' | 'todo' | 'pr-report' | 'release-tracker' | 'pull-requests'
  | 'radio' | 'echo' | 'antenna' | 'tv' | 'space' | 'kite' | 'trading'
  | 'play' | 'pause' | 'forward' | 'backward' | 'shuffle' | 'surprise' | 'repeat'
  | 'volume' | 'volume-mute' | 'timer' | 'wind-down' | 'search' | 'heart' | 'basket' | 'bell'
  | 'fullscreen' | 'minimize' | 'maximize' | 'restore' | 'half' | 'close' | 'grid' | 'list'
  | 'sparkles' | 'spark' | 'arrow-up-right' | 'external' | 'arrow-right' | 'arrow-left'
  | 'alert' | 'refresh' | 'plus' | 'filter' | 'sort' | 'calendar' | 'user' | 'lock' | 'music'
  | 'photo' | 'shield' | 'sliders' | 'depth' | 'chart' | 'graph' | 'bars' | 'candlestick'
  | 'indicator' | 'crosshair' | 'trendline' | 'beacon' | 'trash' | 'pin' | 'check' | 'account'
  | 'command' | 'move-up' | 'move-down';

export interface Icons8IconProps {
  name: Icons8Glyph | string;
  size?: number;
  color?: string;
  className?: string;
  style?: React.CSSProperties;
}

/** App icon names whose Sterling glyph has a different name. */
const ALIASES: ReadonlyMap<string, string> = new Map([
  ['changelog', 'release-notes'],
  ['options-intelligence', 'chart'],
  ['pull-requests', 'pr-report'],
  ['release-tracker', 'pr-report'],
  ['markets', 'trend-up'],
  ['echo', 'echo-mark'],
  ['antenna', 'radio-tower'],
  ['beacon', 'radio-tower'],
  ['space', 'space-mark'],
  ['trading', 'candlestick'],
  ['random', 'shuffle'],
  ['volume-mute', 'volume-off'],
  ['wind-down', 'sleep-timer'],
  ['spark', 'bolt'],
  ['warning', 'alert'],
  ['account', 'user'],
  ['graph', 'chart'],
  ['line-chart', 'chart'],
  ['trendline', 'trend-up'],
]);

/** Shown for a name nothing knows, so a typo never renders as a misleading glyph. */
export const UNKNOWN_ICON_GLYPH = 'help';

/** The Sterling glyph an app icon name draws with. */
export function icons8GlyphName(name: string): string {
  const alias = ALIASES.get(name);
  if (alias) return alias;
  return hasGlyph(name) ? name : UNKNOWN_ICON_GLYPH;
}

/** SVG children of the named icon for a 24x24 viewBox, stroked in currentColor. */
export function renderIcons8Path(name: string) {
  const glyph = GLYPHS[icons8GlyphName(name)];
  return (
    <>
      {glyph.stroke?.map((d, i) => <path key={`s${i}`} d={d} />)}
      {glyph.fill?.map((d, i) => <path key={`f${i}`} d={d} fill="currentColor" stroke="none" />)}
    </>
  );
}

const STYLE_STROKES: Record<Icons8Style, { weight: number; cap: 'round' | 'square'; join: 'round' | 'miter' }> = {
  standard: { weight: 1.75, cap: 'round', join: 'round' },
  bold: { weight: 2.3, cap: 'round', join: 'round' },
  square: { weight: 1.75, cap: 'square', join: 'miter' },
  fine: { weight: 1.4, cap: 'round', join: 'round' },
};

/** A Sterling glyph in the user's chosen stroke style; nothing when icons are switched off. */
export function Icons8Icon({
  name,
  size = 16,
  color = 'currentColor',
  className = '',
  style = {},
}: Icons8IconProps) {
  const { options } = useIcons8Experience();

  if (!options.enabled || !options.icons) {
    return null;
  }

  const glyph = icons8GlyphName(name);
  const stroke = STYLE_STROKES[options.iconStyle] ?? STYLE_STROKES.standard;
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={stroke.weight}
      strokeLinecap={stroke.cap}
      strokeLinejoin={stroke.join}
      focusable="false"
      className={`sg-glyph sg-glyph--${glyph} icons8-icon icons8-icon-${name} ${className}`.trim()}
      style={{
        display: 'inline-block',
        verticalAlign: 'middle',
        flexShrink: 0,
        color,
        ...style,
      }}
      aria-hidden="true"
    >
      {renderIcons8Path(name)}
    </svg>
  );
}
