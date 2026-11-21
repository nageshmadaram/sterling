import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { act, render, screen } from '@testing-library/react';
import { Icons8Loader } from '../Icons8Loader';
import { LOADER_ANIMATIONS, loaderAnimationsFor, nextLoaderAnimation } from '../loaderLibrary';
import { LOADER_PHRASES, phrasesFor } from '../loaderPhrases';
import { useIcons8Experience, DEFAULT_ICONS8_OPTIONS, type Icons8Options } from '../../../store/useIcons8Experience';

const setOptions = (patch: Partial<Icons8Options> = {}) =>
  useIcons8Experience.setState({ options: { ...DEFAULT_ICONS8_OPTIONS, enabled: true, ...patch } });

describe('Icons8Loader component', () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });
  beforeEach(() => { localStorage.clear(); sessionStorage.clear(); setOptions(); });

  it('shows an original Clay scene and a workspace phrase by default', () => {
    const { container } = render(<Icons8Loader workspace="radio" text="Loading Echo…" />);
    const loader = container.querySelector('.icons8-animated-loader')!;
    expect(loader.getAttribute('data-mode')).toBe('both');
    expect(loader.getAttribute('data-workspace')).toBe('radio');
    expect(loaderAnimationsFor('radio').map(a => a.id)).toContain(loader.getAttribute('data-scenario'));
    // jsdom plays no video and has no WebGL2, so the scene's own pre-rendered still stands in.
    const scene = loader.getAttribute('data-scenario');
    expect(container.querySelector('.i8l-art')).toBeTruthy();
    expect(container.querySelector('video')).toBeNull();
    expect(container.querySelector('.i8l-art img.clay-still')?.getAttribute('src')).toBe(`/clay/${scene}-still.webp`);
    expect(phrasesFor('radio')).toContain(container.querySelector('.i8l-phrase-text')?.textContent);
    expect(screen.getByText('Loading Echo…')).toBeTruthy();
  });

  it('rotates to a new phrase while loading', () => {
    vi.useFakeTimers();
    const { container } = render(<Icons8Loader workspace="tv" />);
    const first = container.querySelector('.i8l-phrase-text')?.textContent;
    act(() => { vi.advanceTimersByTime(2300); });
    const second = container.querySelector('.i8l-phrase-text')?.textContent;
    expect(second).not.toBe(first);
    expect(phrasesFor('tv')).toContain(second);
  });

  it.each([
    ['illustration', true, false],
    ['words', false, true],
  ] as const)('%s mode shows only what it names', (loaderMode, art, words) => {
    setOptions({ loaderMode });
    const { container } = render(<Icons8Loader workspace="kite" />);
    expect(Boolean(container.querySelector('.i8l-art'))).toBe(art);
    expect(Boolean(container.querySelector('.i8l-phrase'))).toBe(words);
  });

  it('simple mode, master off and illustrations-off-with-illustration-mode use a plain spinner', () => {
    for (const patch of [{ loaderMode: 'simple' as const }, { enabled: false }, { illustrations: false, loaderMode: 'illustration' as const }]) {
      setOptions(patch);
      const { container, unmount } = render(<Icons8Loader workspace="kite" text="Loading KITE…" />);
      expect(container.querySelector('.icons8-loader-fallback')).toBeTruthy();
      expect(container.querySelector('.icons8-animated-loader')).toBeFalsy();
      expect(screen.getByText('Loading KITE…')).toBeTruthy();
      unmount();
    }
  });

  it('One favourite always shows the chosen animation', () => {
    setOptions({ loaderVariety: 'single', loaderFavourites: { tv: 'tv-ufo' } });
    for (let i = 0; i < 4; i++) {
      const { container, unmount } = render(<Icons8Loader workspace="tv" />);
      expect(container.querySelector('[data-scenario]')?.getAttribute('data-scenario')).toBe('tv-ufo');
      unmount();
    }
  });

  it('respects reduced motion with a still frame and a fixed phrase', () => {
    vi.stubGlobal('matchMedia', vi.fn().mockImplementation((query: string) => ({ matches: query.includes('reduce'), media: query, addEventListener: vi.fn(), removeEventListener: vi.fn() })));
    const { container } = render(<Icons8Loader workspace="kite" />);
    expect(container.querySelector('video, canvas')).toBeNull();
    expect(container.querySelector('.i8l-art img.clay-still')?.getAttribute('src')).toMatch(/^\/clay\/kite-[a-z-]+-still\.webp$/);
    expect(container.querySelector('.i8l--reduced')).toBeTruthy();
  });

  it('pauses a mounted loader when appearance motion changes and resumes on system mode', async () => {
    vi.useFakeTimers();
    const { container } = render(<Icons8Loader workspace="tv" />);
    const root = document.documentElement;
    const previous = root.dataset.appearanceMotion;
    try {
      await act(async () => { root.dataset.appearanceMotion = 'off'; });
      expect(container.querySelector('.i8l--reduced')).toBeTruthy();
      const phrase = () => container.querySelector('.i8l-phrase-text')?.textContent;
      const paused = phrase();
      act(() => vi.advanceTimersByTime(2300));
      expect(phrase()).toBe(paused);
      await act(async () => { root.dataset.appearanceMotion = 'system'; });
      expect(container.querySelector('.i8l--reduced')).toBeNull();
      act(() => vi.advanceTimersByTime(2300));
      expect(phrase()).not.toBe(paused);
    } finally {
      if (previous === undefined) delete root.dataset.appearanceMotion;
      else root.dataset.appearanceMotion = previous;
    }
  });

  it('maps legacy scenarios to their workspace', () => {
    const { container } = render(<Icons8Loader scenario="workspace-data" />);
    expect(container.querySelector('[data-workspace]')?.getAttribute('data-workspace')).toBe('data');
    expect(container.querySelector('[data-scenario]')?.getAttribute('data-scenario')).toMatch(/^kite-/);
  });
});

describe('loader animation library', () => {
  beforeEach(() => localStorage.clear());

  it('has unique ids and a large library for every workspace', () => {
    expect(new Set(LOADER_ANIMATIONS.map(a => a.id)).size).toBe(LOADER_ANIMATIONS.length);
    for (const ws of ['kite', 'radio', 'tv'] as const) expect(loaderAnimationsFor(ws).length).toBeGreaterThanOrEqual(8);
  });

  it('shuffle bag shows each animation once per round and never repeats back to back', () => {
    const ids = loaderAnimationsFor('kite').map(a => a.id);
    const round = ids.map(() => nextLoaderAnimation('kite').id);
    expect(new Set(round).size).toBe(ids.length);
    let last = round[round.length - 1];
    for (let i = 0; i < 40; i++) {
      const next = nextLoaderAnimation('kite').id;
      expect(next).not.toBe(last);
      last = next;
    }
  });
});

describe('loader phrase dictionary', () => {
  it('is large and simple for every workspace', () => {
    for (const [ws, set] of Object.entries(LOADER_PHRASES)) {
      const all = [...set.verbs, ...set.lines];
      expect(all.length, ws).toBeGreaterThanOrEqual(ws === 'kite' || ws === 'radio' || ws === 'tv' ? 60 : 10);
      expect(new Set(all).size, ws).toBe(all.length);
      for (const phrase of all) {
        expect(phrase.split(' ').length, phrase).toBeLessThanOrEqual(8);
        expect(phrase, phrase).not.toMatch(/[!?]/);
      }
    }
  });

  it('never implies broker activity in KITE', () => {
    const kite = [...LOADER_PHRASES.kite.verbs, ...LOADER_PHRASES.kite.lines].join(' ').toLowerCase();
    expect(kite).not.toMatch(/\b(broker|order|orders|trade|trading|buy|sell|profit|loss|price|prices|live|connect|execut)/);
  });
});
