import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { GLYPHS, GLYPH_NAMES, hasGlyph } from '../../../art/glyphs';
import {
  Icons8Icon, icons8GlyphName, renderIcons8Path, UNKNOWN_ICON_GLYPH,
} from '../Icons8Icon';
import { SterlingIconBrowser, GLYPH_GROUPS } from '../SterlingIconBrowser';
import { Icons8ProfileSection } from '../Icons8ProfileSection';
import {
  DEFAULT_ICONS8_OPTIONS, ICONS8_OPTIONS_KEY, normalizeIconStyle, normalizeIcons8Options,
  readIcons8Options, useIcons8Experience,
} from '../../../store/useIcons8Experience';
import { Icons } from '../../../styles/kiteUI';
import * as ReplayIcons from '../../kite/replay/ReplayIcons';
import { NAV_OPTIONS, MOBILE_BAR_ITEMS } from '../../../store/useExperienceOptions';
import { NavigationIcon } from '../../kite/NavigationIcon';
import { ToneIcon } from '../../../sdl/components/Toast';

/** Every icon name the app has ever passed to Icons8Icon / renderIcons8Path. */
const APP_ICON_NAMES = [
  'home', 'dashboard', 'signals', 'watchlist', 'terminal', 'replay', 'astro', 'pcr', 'orders', 'holdings',
  'positions', 'markets', 'more', 'data', 'backtest', 'settings', 'connect', 'help', 'changelog', 'pr-report',
  'pull-requests', 'radio', 'echo', 'antenna', 'tv', 'space', 'kite', 'trading', 'play', 'pause', 'forward',
  'backward', 'shuffle', 'surprise', 'random', 'repeat', 'volume', 'volume-mute', 'timer', 'wind-down', 'search',
  'heart', 'basket', 'bell', 'fullscreen', 'minimize', 'maximize', 'restore', 'half', 'close', 'grid', 'list',
  'sparkles', 'spark', 'arrow-up-right', 'external', 'arrow-right', 'arrow-left', 'alert', 'warning', 'refresh',
  'plus', 'filter', 'sort', 'calendar', 'user', 'account', 'lock', 'music', 'photo', 'shield', 'sliders', 'depth',
  'chart', 'graph', 'line-chart', 'bars', 'candlestick', 'indicator', 'crosshair', 'trendline', 'beacon', 'trash',
  'pin', 'check', 'command', 'move-up', 'move-down',
];

/** The d attributes a glyph draws, strokes then fills. */
const glyphPaths = (name: string) => [...(GLYPHS[name].stroke ?? []), ...(GLYPHS[name].fill ?? [])];
const drawnPaths = (root: ParentNode) => Array.from(root.querySelectorAll('path')).map(p => p.getAttribute('d'));
const allGlyphPaths = new Set(GLYPH_NAMES.flatMap(glyphPaths));

beforeEach(() => {
  localStorage.clear();
  useIcons8Experience.setState({ options: { ...DEFAULT_ICONS8_OPTIONS } });
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('app icon names resolve to Sterling glyphs', () => {
  it('maps every app icon name onto a real glyph, never the unknown fallback', () => {
    for (const name of APP_ICON_NAMES) {
      const glyph = icons8GlyphName(name);
      expect(hasGlyph(glyph), `${name} -> ${glyph}`).toBe(true);
      if (name !== 'help') expect(glyph, name).not.toBe(UNKNOWN_ICON_GLYPH);
    }
    for (const [id] of [...NAV_OPTIONS, ...MOBILE_BAR_ITEMS]) {
      if (id !== 'help') expect(icons8GlyphName(id), id).not.toBe(UNKNOWN_ICON_GLYPH);
    }
  });

  it('renames only where the glyph set uses a clearer name', () => {
    expect(icons8GlyphName('changelog')).toBe('release-notes');
    expect(icons8GlyphName('account')).toBe('user');
    expect(icons8GlyphName('pull-requests')).toBe('pr-report');
    expect(icons8GlyphName('line-chart')).toBe('chart');
    expect(icons8GlyphName('volume-mute')).toBe('volume-off');
    expect(icons8GlyphName('space')).toBe('space-mark');
    expect(icons8GlyphName('candlestick')).toBe('candlestick');
    expect(icons8GlyphName('release-notes')).toBe('release-notes');
  });

  it('draws a question mark for unknown and inherited object keys', () => {
    for (const name of ['no-such-icon', 'constructor', '__proto__', 'toString', 'la-cog']) {
      expect(icons8GlyphName(name)).toBe(UNKNOWN_ICON_GLYPH);
    }
    const { container } = render(<svg>{renderIcons8Path('constructor')}</svg>);
    expect(drawnPaths(container)).toEqual(glyphPaths('help'));
  });

  it('renderIcons8Path returns the glyph geometry for a 24x24 viewBox, fills in currentColor', () => {
    const { container } = render(<svg viewBox="0 0 24 24">{renderIcons8Path('changelog')}</svg>);
    expect(drawnPaths(container)).toEqual(glyphPaths('release-notes'));
    const fills = Array.from(container.querySelectorAll('path[fill="currentColor"]'));
    expect(fills).toHaveLength(GLYPHS['release-notes'].fill?.length ?? 0);
    for (const fill of fills) expect(fill).toHaveAttribute('stroke', 'none');
  });
});

describe('Icons8Icon draws Sterling glyphs in the chosen style', () => {
  it('renders the glyph on a 24x24 grid in currentColor with the caller colour', () => {
    const { container } = render(<Icons8Icon name="changelog" size={18} color="var(--k-brand)" className="extra" />);
    const svg = container.querySelector('svg')!;
    expect(svg.getAttribute('viewBox')).toBe('0 0 24 24');
    expect(svg).toHaveAttribute('width', '18');
    expect(svg).toHaveAttribute('stroke', 'currentColor');
    expect(svg).toHaveAttribute('aria-hidden', 'true');
    expect(svg).toHaveClass('sg-glyph', 'sg-glyph--release-notes', 'icons8-icon', 'icons8-icon-changelog', 'extra');
    expect(svg.style.color).toBe('var(--k-brand)');
    expect(drawnPaths(svg)).toEqual(glyphPaths('release-notes'));
  });

  it('never renders a 32x32 vendor path, whatever style was saved', () => {
    for (const iconStyle of ['standard', 'bold', 'square', 'fine'] as const) {
      useIcons8Experience.setState({ options: { ...DEFAULT_ICONS8_OPTIONS, iconStyle } });
      for (const name of ['dashboard', 'settings', 'close', 'sparkles', 'search', 'bell', 'check', 'shuffle']) {
        const { container, unmount } = render(<Icons8Icon name={name} />);
        const svg = container.querySelector('svg')!;
        expect(svg.getAttribute('viewBox')).toBe('0 0 24 24');
        for (const d of drawnPaths(svg)) expect(allGlyphPaths.has(d!)).toBe(true);
        unmount();
      }
    }
  });

  it('applies the stroke style: standard, bold, square ends, fine', () => {
    const strokeOf = (iconStyle: 'standard' | 'bold' | 'square' | 'fine') => {
      useIcons8Experience.setState({ options: { ...DEFAULT_ICONS8_OPTIONS, iconStyle } });
      const { container, unmount } = render(<Icons8Icon name="orders" />);
      const svg = container.querySelector('svg')!;
      const result = [svg.getAttribute('stroke-width'), svg.getAttribute('stroke-linecap')];
      unmount();
      return result;
    };
    expect(strokeOf('standard')).toEqual(['1.75', 'round']);
    expect(strokeOf('bold')).toEqual(['2.3', 'round']);
    expect(strokeOf('square')).toEqual(['1.75', 'square']);
    expect(strokeOf('fine')).toEqual(['1.4', 'round']);
  });
});

describe('icon style preference', () => {
  it('defaults to the Sterling standard style', () => {
    expect(DEFAULT_ICONS8_OPTIONS.iconStyle).toBe('standard');
  });

  it('migrates saved styles from retired icon packs instead of failing', () => {
    expect(normalizeIconStyle('line-awesome')).toBe('standard');
    expect(normalizeIconStyle('material-rounded')).toBe('bold');
    expect(normalizeIconStyle('fluent')).toBe('square');
    expect(normalizeIconStyle('ios-glyphs')).toBe('fine');
    expect(normalizeIconStyle('bold')).toBe('bold');
    for (const junk of [undefined, null, 7, '', 'constructor', '__proto__', 'unknown']) {
      expect(normalizeIconStyle(junk)).toBe('standard');
    }
    expect(normalizeIcons8Options({ iconStyle: 'line-awesome', volume: 20 })).toMatchObject({ iconStyle: 'standard', volume: 20 });
  });

  it('reads a saved retired style from storage and keeps the other saved choices', () => {
    localStorage.setItem(ICONS8_OPTIONS_KEY, JSON.stringify({ ...DEFAULT_ICONS8_OPTIONS, iconStyle: 'material-rounded', music: false }));
    expect(readIcons8Options()).toMatchObject({ iconStyle: 'bold', music: false, enabled: true });
    useIcons8Experience.getState().update({ iconStyle: 'fine' });
    expect(JSON.parse(localStorage.getItem(ICONS8_OPTIONS_KEY)!).iconStyle).toBe('fine');
  });
});

describe('shared icon sets are Sterling glyphs', () => {
  it('draws every kiteUI icon with glyph geometry at its old size', () => {
    for (const [key, Icon] of Object.entries(Icons)) {
      const { container, unmount } = render(<Icon />);
      const svg = container.querySelector('svg.sg-glyph');
      expect(svg, key).not.toBeNull();
      expect(svg!.getAttribute('viewBox')).toBe('0 0 24 24');
      const expected = key.startsWith('Chevron') ? '10' : key.startsWith('Arrow') ? '12' : '14';
      expect(svg!.getAttribute('width'), key).toBe(expected);
      for (const d of drawnPaths(svg!)) expect(allGlyphPaths.has(d!), `${key}: ${d}`).toBe(true);
      unmount();
    }
  });

  it('builds the replay dock controls from glyphs and drops the copied gear', () => {
    expect('Config' in ReplayIcons).toBe(false);
    for (const key of ['Play', 'Pause', 'Close', 'ChevronDown', 'Alert', 'Minimise', 'Half', 'Fullscreen', 'Restore', 'Export'] as const) {
      const Icon = ReplayIcons[key];
      const { container, unmount } = render(<Icon size={13} className="probe" />);
      const svg = container.querySelector('svg.sg-glyph.probe');
      expect(svg, key).not.toBeNull();
      expect(svg).toHaveAttribute('width', '13');
      unmount();
    }
  });

  it('gives navigation and toasts real glyphs even when icon extras are off', () => {
    useIcons8Experience.setState({ options: { ...DEFAULT_ICONS8_OPTIONS, enabled: false } });
    const { container } = render(<><NavigationIcon id="changelog" size={17} /><ToneIcon tone="warning" /></>);
    expect(container.querySelector('svg.sg-glyph--release-notes')).toHaveAttribute('width', '17');
    expect(container.querySelector('svg.sg-glyph--alert')).not.toBeNull();
  });
});

describe('Sterling icon browser', () => {
  it('groups every glyph exactly once, one group per glyph set', () => {
    const grouped = GLYPH_GROUPS.flatMap(group => group.names);
    expect(new Set(grouped).size).toBe(grouped.length);
    expect([...grouped].sort()).toEqual([...GLYPH_NAMES]);
    expect(GLYPH_GROUPS.map(group => group.label)).toEqual(expect.arrayContaining(['Navigation', 'Trading', 'Layout']));
  });

  it('shows the whole set, filters by group and by search', () => {
    render(<SterlingIconBrowser />);
    expect(screen.getAllByRole('button', { name: /^Copy icon name / })).toHaveLength(GLYPH_NAMES.length);
    fireEvent.click(screen.getByRole('button', { name: 'Trading' }));
    expect(screen.getByRole('button', { name: 'Trading' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Copy icon name candlestick' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Copy icon name music' })).toBeNull();
    fireEvent.change(screen.getByRole('searchbox', { name: 'Search SterlingHQ icon names' }), { target: { value: 'chevron' } });
    const results = screen.getAllByRole('button', { name: /^Copy icon name / });
    expect(results.map(button => button.getAttribute('aria-label'))).toEqual(
      GLYPH_NAMES.filter(name => name.includes('chevron')).map(name => `Copy icon name ${name}`),
    );
    expect(screen.getByRole('status')).toHaveTextContent(`${results.length} icons match “chevron”.`);
  });

  it('copies the plain glyph name and says so; explains when the clipboard is unavailable', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } });
    const { unmount } = render(<SterlingIconBrowser />);
    const button = screen.getByRole('button', { name: 'Copy icon name candlestick' });
    expect(button.querySelector('svg.sg-glyph--candlestick')).not.toBeNull();
    await act(async () => { fireEvent.click(button); });
    expect(writeText).toHaveBeenCalledWith('candlestick');
    expect(screen.getByRole('status')).toHaveTextContent('Copied candlestick to clipboard.');
    unmount();
    vi.stubGlobal('navigator', { ...navigator, clipboard: undefined });
    render(<SterlingIconBrowser />);
    fireEvent.click(screen.getByRole('button', { name: 'Copy icon name pie' }));
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Clipboard unavailable. Icon name: pie'));
  });

  it('replaces the old vendor explorer in Profile > Appearance', () => {
    const { container } = render(<Icons8ProfileSection />);
    expect(screen.getByText('SterlingHQ icons')).toBeInTheDocument();
    expect(screen.getByText(`${GLYPH_NAMES.length} SterlingHQ glyphs`)).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/Line Awesome|1,544|1,393|Icons8/);
    expect(screen.queryAllByRole('button', { name: /^Copy icon name la-/ })).toHaveLength(0);
    const styles = ['SterlingHQ standard', 'Rounded vectors', 'Square strokes', 'Fine line'].map(name =>
      screen.getByRole('button', { name: new RegExp(name) }));
    expect(styles[0]).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(styles[3]);
    expect(useIcons8Experience.getState().options.iconStyle).toBe('fine');
    expect(within(styles[3]).getByText('Thin strokes')).toBeInTheDocument();
  });
});
