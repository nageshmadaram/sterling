import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render } from '@testing-library/react';
import { SignalBoard, type ColumnId } from '../SignalBoard';
import type { BoardSignal } from '../boardTypes';
import { useMobileExperience } from '../../../../store/useMobileExperience';

const NOW = Date.UTC(2026, 7, 21, 5);
const WIDTH = window.innerWidth;
const STYLE = useMobileExperience.getState().style;
const COLUMNS: ColumnId[] = ['instrument', 'entry', 'stop', 'ltp', 'pnl', 'trade', 'chart', 'time'];
// Group headers intentionally share row styling; they are not contract legs.
const CONTRACT_ROW = '.sb-row:not(.sb-parent)';

function signal(id: string): BoardSignal {
  return {
    id, engine: 'supertrend', underlying: 'BANKNIFTY', direction: 'long',
    status: 'armed', atMs: NOW,
    instrument: {
      symbol: 'BANKNIFTY26NOV55200CE', exchange: 'NFO', kind: 'option',
      optionType: 'CE', strike: 55200, expiry: '2026-11-26',
      quoteKey: 'NFO:BANKNIFTY26NOV55200CE',
    },
    levels: { ltp: 1415.2, entry: 1373, stop: 1174.05, trail: 1331.25, target: null, exit: null },
    sizing: { lots: 1, quantity: 30, atRiskInr: 5968.5, deployedInr: 41190 },
    score: null, sections: [], reason: 'Valid setup',
  };
}

function resize(width: number) {
  Object.defineProperty(window, 'innerWidth', { configurable: true, value: width });
  act(() => { fireEvent.resize(window); });
}
afterEach(() => {
  resize(WIDTH);
  useMobileExperience.setState({ style: STYLE });
  localStorage.clear();
});

describe('SuperTrend mobile cards', () => {
  it('shows one collapsed leg and never enables desktop row scrolling on phones', () => {
    resize(390);
    useMobileExperience.setState({ style: 'app' });
    const parent = { ...signal('parent'), children: [signal('first-leg'), signal('second-leg')] };
    const { container } = render(
      <SignalBoard signals={[parent]} columns={COLUMNS} nowMs={NOW}
        openId={null} onToggle={vi.fn()} onToggleGroup={vi.fn()}
        collapsedGroups={new Set()} rowScroll
        renderTrade={() => <button type="button">Trade</button>} />,
    );
    const board = container.querySelector('.sterling-signal-board')!;
    expect(board.getAttribute('data-layout')).toBe('mobile-cards');
    expect(container.querySelectorAll('.sb-parent')).toHaveLength(1);
    expect(container.querySelectorAll(CONTRACT_ROW)).toHaveLength(1);
    expect(container.querySelector('.sb-row-scroll')).toBeNull();
    const cells = container.querySelector(CONTRACT_ROW)!.querySelectorAll('[data-cell]');
    expect([...cells].map(cell => cell.getAttribute('data-cell'))).toEqual(COLUMNS);
    expect(container.querySelector('[data-cell=trade] button')).toHaveTextContent('Trade');
  });

  it('reacts to orientation changes and restores the desktop table and scrolling', () => {
    resize(360);
    useMobileExperience.setState({ style: 'app' });
    const parent = { ...signal('parent'), children: [signal('first-leg'), signal('second-leg')] };
    const { container } = render(
      <SignalBoard signals={[parent]} columns={COLUMNS} nowMs={NOW}
        openId={null} onToggle={vi.fn()} onToggleGroup={vi.fn()}
        collapsedGroups={new Set()} rowScroll />,
    );
    expect(container.querySelectorAll(CONTRACT_ROW)).toHaveLength(1);
    resize(1200);
    expect(container.querySelector('.sterling-signal-board')?.getAttribute('data-layout')).toBe('desktop-table');
    expect(container.querySelectorAll(CONTRACT_ROW)).toHaveLength(2);
    expect(container.querySelectorAll('.sb-row-scroll')).toHaveLength(2);
    resize(320);
    expect(container.querySelector('.sterling-signal-board')?.getAttribute('data-layout')).toBe('mobile-cards');
    expect(container.querySelectorAll(CONTRACT_ROW)).toHaveLength(1);
    expect(container.querySelector('.sb-row-scroll')).toBeNull();
  });

  it('preserves the full-width table when the user selects Full mode on a phone', () => {
    resize(390);
    useMobileExperience.setState({ style: 'full' });
    const parent = { ...signal('parent'), children: [signal('first-leg'), signal('second-leg')] };
    const { container } = render(
      <SignalBoard signals={[parent]} columns={COLUMNS} nowMs={NOW}
        openId={null} onToggle={vi.fn()} onToggleGroup={vi.fn()}
        collapsedGroups={new Set()} rowScroll />,
    );
    expect(container.querySelector('.sterling-signal-board')?.getAttribute('data-layout')).toBe('desktop-table');
    expect(container.querySelectorAll('.sb-row-scroll')).toHaveLength(2);
    act(() => { useMobileExperience.setState({ style: 'app' }); });
    expect(container.querySelector('.sterling-signal-board')?.getAttribute('data-layout')).toBe('mobile-cards');
    expect(container.querySelector('.sb-row-scroll')).toBeNull();
  });
});
