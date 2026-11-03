import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import React from 'react';
import { Icons8Loader } from '../Icons8Loader';
import { useIcons8Experience, DEFAULT_ICONS8_OPTIONS } from '../../../store/useIcons8Experience';

describe('Icons8Loader component', () => {
  afterEach(() => vi.unstubAllGlobals());
  beforeEach(() => {
    localStorage.clear();
    useIcons8Experience.setState({
      options: {
        ...DEFAULT_ICONS8_OPTIONS,
        enabled: true,
      },
    });
  });

  it('renders animated vector illustration when enabled', () => {
    const { container } = render(<Icons8Loader scenario="launch" text="Starting Sterling Engine…" />);
    const loader = container.querySelector('.icons8-animated-loader');
    expect(loader).toBeTruthy();
    expect(loader?.getAttribute('data-scenario')).toBe('launch');
    expect(screen.getByText('Starting Sterling Engine…')).toBeTruthy();
  });

  it('supports randomized scenarios and quotes', () => {
    const { container } = render(<Icons8Loader random />);
    const loader = container.querySelector('.icons8-animated-loader');
    expect(loader).toBeTruthy();
    expect(container.querySelector('svg')).toBeTruthy();
  });

  it('renders minimal spinner fallback when illustrations are disabled', () => {
    useIcons8Experience.setState({
      options: {
        ...DEFAULT_ICONS8_OPTIONS,
        enabled: true,
        illustrations: false,
      },
    });

    const { container } = render(<Icons8Loader scenario="workspace-kite" text="Loading KITE…" />);
    expect(container.querySelector('.icons8-loader-fallback')).toBeTruthy();
    expect(container.querySelector('.icons8-animated-loader')).toBeFalsy();
    expect(screen.getByText('Loading KITE…')).toBeTruthy();
  });

  it('renders minimal spinner fallback when master toggle is off', () => {
    useIcons8Experience.setState({
      options: {
        ...DEFAULT_ICONS8_OPTIONS,
        enabled: false,
      },
    });

    const { container } = render(<Icons8Loader scenario="workspace-radio" />);
    expect(container.querySelector('.icons8-loader-fallback')).toBeTruthy();
    expect(container.querySelector('.icons8-animated-loader')).toBeFalsy();
  });

  it('restricts animations and quotes strictly to Kite workspace', () => {
    const { container } = render(<Icons8Loader workspace="kite" random />);
    const loader = container.querySelector('.icons8-animated-loader');
    expect(loader).toBeTruthy();
    expect(loader?.getAttribute('data-workspace')).toBe('kite');
    const scenario = loader?.getAttribute('data-scenario');
    expect(['workspace-kite', 'workspace-kite-candles', 'workspace-kite-delta', 'workspace-kite-depth', 'workspace-pcr', 'workspace-backtest', 'workspace-kite-terminal']).toContain(scenario);
  });

  it('restricts animations and quotes strictly to Radio workspace', () => {
    const { container } = render(<Icons8Loader workspace="radio" random />);
    const loader = container.querySelector('.icons8-animated-loader');
    expect(loader).toBeTruthy();
    expect(loader?.getAttribute('data-workspace')).toBe('radio');
    const scenario = loader?.getAttribute('data-scenario');
    expect(['workspace-radio', 'workspace-radio-turntable', 'workspace-radio-antenna', 'workspace-radio-reels']).toContain(scenario);
  });

  it('restricts animations and quotes strictly to TV workspace', () => {
    const { container } = render(<Icons8Loader workspace="tv" random />);
    const loader = container.querySelector('.icons8-animated-loader');
    expect(loader).toBeTruthy();
    expect(loader?.getAttribute('data-workspace')).toBe('tv');
    const scenario = loader?.getAttribute('data-scenario');
    expect(['workspace-tv', 'workspace-tv-radar', 'workspace-tv-satellite', 'workspace-tv-cinema']).toContain(scenario);
  });
  it('respects reduced motion with static accessible loading artwork', () => {
    vi.stubGlobal('matchMedia', vi.fn(() => ({
      matches: true,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })));
    const { container } = render(<Icons8Loader workspace="kite" random text="Loading KITE…" />);
    expect(container.querySelector('.icons8-loader-fallback')).toBeTruthy();
    expect(container.querySelector('.icons8-animated-loader')).toBeNull();
    expect(container.querySelector('animateTransform')).toBeNull();
    expect(screen.getByText('Loading KITE…')).toBeTruthy();
  });

});
