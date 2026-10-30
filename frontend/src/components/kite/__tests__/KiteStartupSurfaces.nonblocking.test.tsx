import React from 'react';
import { act, cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

vi.mock('../../../hooks/useKite', () => ({
  useKitePositions: () => ({ data: undefined, isLoading: true }),
  useKiteQuote: () => ({ data: undefined, isLoading: true }),
}));
vi.mock('../../../hooks/useSterlingKiteEngine', () => ({
  useEngineConfig: () => ({ data: undefined, isLoading: true, isFetching: true }),
  useEngineSignals: () => ({ data: undefined, isLoading: true, isFetching: true }),
}));
vi.mock('../../../store/useTickerPins', () => ({
  useTickerPins: (select: (state: { pins: string[] }) => unknown) => select({ pins: [] }),
}));

import { EngineStartupBoundary, KiteStartupCoordinator, WatchlistStartupBoundary } from '../KiteStartupSurfaces';

beforeEach(() => { vi.useFakeTimers(); localStorage.clear(); });
afterEach(() => { cleanup(); vi.useRealTimers(); });

it('does not relock an authenticated workspace for a slow KITE status request', () => {
  document.documentElement.dataset.startup = 'ready';
  const view = render(<div>
    <button type="button">KITE navigation</button>
    <KiteStartupCoordinator statusLoading hasStatus={false} />
  </div>);
  expect(screen.getByRole('button', { name: 'KITE navigation' })).toBeInTheDocument();
  expect(view.container).not.toHaveAttribute('inert');
  expect(document.documentElement.dataset.startup).toBe('ready');
});

it('renders a local watchlist placeholder then reveals the pane even if API remains slow', async () => {
  const view = render(<WatchlistStartupBoundary><button type="button">Watchlist available</button></WatchlistStartupBoundary>);
  expect(view.container.querySelector('[data-startup-surface="kite-watchlist-startup"]')).toHaveAttribute('aria-busy', 'true');
  expect(screen.queryByRole('button', { name: 'Watchlist available' })).toBeNull();
  await act(async () => { await vi.advanceTimersByTimeAsync(350); });
  expect(screen.getByRole('button', { name: 'Watchlist available' })).toBeInTheDocument();
  expect(view.container.querySelector('[data-startup-surface="kite-watchlist-startup"]')).toHaveAttribute('aria-busy', 'false');
  expect(view.container).not.toHaveAttribute('inert');
});

it('keeps the engine panel usable when the optional signal and configuration reads stall', async () => {
  render(<EngineStartupBoundary><div>Engine error and retry controls</div></EngineStartupBoundary>);
  await act(async () => { await vi.advanceTimersByTimeAsync(350); });
  expect(screen.getByText('Engine error and retry controls')).toBeInTheDocument();
});
