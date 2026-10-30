import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { KitePaneErrorBoundary } from '../KitePaneErrorBoundary';

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('preserves workspace controls and offers local recovery when a KITE section fails', () => {
  vi.spyOn(console, 'error').mockImplementation(() => {});
  let shouldFail = true;
  const Pane = () => {
    if (shouldFail) throw new Error('Synthetic section crash');
    return <div>Signal board available</div>;
  };
  render(<div>
    <button type="button">Original KITE navigation</button>
    <KitePaneErrorBoundary resetKey="signals"><Pane /></KitePaneErrorBoundary>
  </div>);
  expect(screen.getByRole('button', { name: 'Original KITE navigation' })).toBeInTheDocument();
  expect(screen.getByRole('alert', { name: 'KITE pane unavailable' })).toBeInTheDocument();
  shouldFail = false;
  fireEvent.click(screen.getByRole('button', { name: 'Retry section' }));
  expect(screen.getByText('Signal board available')).toBeInTheDocument();
});

it('lets the user leave an unavailable pane using the existing KITE navigation event', () => {
  vi.spyOn(console, 'error').mockImplementation(() => {});
  const callback = vi.fn();
  window.addEventListener('kite-nav-click', callback);
  const Broken = (): never => { throw new Error('Synthetic panel failure'); };
  try {
    render(<KitePaneErrorBoundary resetKey="orders"><Broken /></KitePaneErrorBoundary>);
    fireEvent.click(screen.getByRole('button', { name: 'Back to Dashboard' }));
    expect(callback).toHaveBeenCalledTimes(1);
    expect((callback.mock.calls[0][0] as CustomEvent).detail).toBe('dashboard');
  } finally {
    window.removeEventListener('kite-nav-click', callback);
  }
});
