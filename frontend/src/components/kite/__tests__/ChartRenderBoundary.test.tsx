import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { ChartRenderBoundary } from '../ChartRenderBoundary';

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('contains a chart exception and retries without unmounting the surrounding workspace', () => {
  vi.spyOn(console, 'error').mockImplementation(() => {});
  let canRender = false;
  function Chart() {
    if (!canRender) throw new Error('Synthetic chart canvas unavailable');
    return <div>Chart canvas ready</div>;
  }
  render(
    <div>
      <span>Other trading panels remain mounted</span>
      <ChartRenderBoundary resetKey="NIFTY|15m"><Chart /></ChartRenderBoundary>
    </div>,
  );
  expect(screen.getByRole('alert', { name: 'Chart unavailable' })).toBeInTheDocument();
  expect(screen.getByText('Other trading panels remain mounted')).toBeInTheDocument();
  canRender = true;
  fireEvent.click(screen.getByRole('button', { name: 'Retry chart' }));
  expect(screen.getByText('Chart canvas ready')).toBeInTheDocument();
  expect(screen.getByText('Other trading panels remain mounted')).toBeInTheDocument();
});

it('recovers from a previous failed chart after switching instrument/timeframe', () => {
  vi.spyOn(console, 'error').mockImplementation(() => {});
  const Chart = ({ symbol }: { symbol: string }) => {
    if (symbol === 'OLD') throw new Error('Synthetic old chart failure');
    return <span>New chart is ready</span>;
  };
  const view = render(<ChartRenderBoundary resetKey="OLD|15m"><Chart symbol="OLD" /></ChartRenderBoundary>);
  expect(screen.getByRole('button', { name: 'Retry chart' })).toBeInTheDocument();
  view.rerender(<ChartRenderBoundary resetKey="NEW|1h"><Chart symbol="NEW" /></ChartRenderBoundary>);
  expect(screen.getByText('New chart is ready')).toBeInTheDocument();
});
