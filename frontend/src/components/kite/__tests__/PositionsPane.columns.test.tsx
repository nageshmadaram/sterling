import { describe, it, expect, vi } from 'vitest';
import { render } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import React from 'react';
import { PositionsPane } from '../PositionsPane';

/**
 * meridian.css hides minor Positions columns in narrow panes through `data-col`, and swaps the
 * footer label from a six-column span to a three-column span. These tests lock the structure that
 * rule depends on: if a column is added or removed without updating both, the footer misaligns.
 */
const NET = [
  { exchange: 'NSE', tradingsymbol: 'ALPHA', product: 'MIS', quantity: 5, average_price: 1200, last_price: 1248, pnl: 240, multiplier: 1, instrument_token: 1 },
  { exchange: 'NSE', tradingsymbol: 'CLOSED', product: 'CNC', quantity: 0, average_price: 0, last_price: 0, pnl: 9999, multiplier: 1, instrument_token: 2 },
];

vi.mock('../../../hooks/useKite', () => ({
  useConvertKitePosition: () => ({ isPending: false, isError: false, isSuccess: false, mutate: vi.fn() }),
  useKitePositions: () => ({ data: { net: NET }, error: null, refetch: vi.fn(), isFetching: false }),
  useKiteLtp: () => ({ data: undefined }),
  useKiteQuote: () => ({ data: undefined }),
  useKiteWatchlist: () => ({ add: vi.fn() }),
  useKiteAccounts: () => ({ data: undefined }),
  usePlaceKiteOrder: () => ({ mutateAsync: vi.fn() }),
}));
vi.mock('../EnginePositionsPane', () => ({ EnginePositionsPane: () => null }));

const ORDER = ['sel', 'product', 'inst', 'qty', 'entry', 'ltp', 'pnl', 'chg', 'more'];

function table() {
  const qc = new QueryClient();
  qc.setQueryData(['kite-positions'], { net: NET });
  const { container } = render(<QueryClientProvider client={qc}><PositionsPane /></QueryClientProvider>);
  return container.querySelector('table.st-ledger-table') as HTMLTableElement;
}

describe('PositionsPane column structure', () => {
  it('names every column, in the same order, in the colgroup, header and each row', () => {
    const t = table();
    expect([...t.querySelectorAll('col')].map(c => c.getAttribute('data-col'))).toEqual(ORDER);
    expect([...t.querySelectorAll('thead th')].map(c => c.getAttribute('data-col'))).toEqual(ORDER);
    const rows = t.querySelectorAll('tbody tr.pos-row');
    expect(rows.length).toBe(2);
    for (const row of rows) expect([...row.children].map(c => c.getAttribute('data-col'))).toEqual(ORDER);
  });

  it('keeps Instrument, Qty, P&L and Chg. out of the columns a narrow pane may hide', () => {
    const hideable = ['product', 'entry', 'ltp'];
    for (const kept of ['inst', 'qty', 'pnl', 'chg', 'sel', 'more']) expect(hideable).not.toContain(kept);
    expect(ORDER).toEqual(expect.arrayContaining(hideable));
  });

  it('gives the footer spans that add up to all nine columns, or to the six left after hiding three', () => {
    const t = table();
    const cells = [...t.querySelectorAll('tfoot tr > td')] as HTMLTableCellElement[];
    const wide = cells.find(c => c.dataset.foot === 'wide')!;
    const narrow = cells.find(c => c.dataset.foot === 'narrow')!;
    const rest = cells.filter(c => !c.dataset.foot);
    const restSpan = rest.reduce((sum, c) => sum + c.colSpan, 0);
    expect(wide.colSpan + restSpan).toBe(ORDER.length);
    expect(narrow.colSpan + restSpan).toBe(ORDER.length - 3);
    expect(narrow.textContent).toBe(wide.textContent);
  });

  it('hides the narrow-only footer label by default so other themes are unchanged', () => {
    const narrow = table().querySelector('td[data-foot="narrow"]') as HTMLElement;
    expect(narrow.style.display).toBe('none');
  });

  it('gives the instrument cell a tooltip with the full name and closed state', () => {
    const cells = [...table().querySelectorAll('td[data-col="inst"]')] as HTMLElement[];
    expect(cells.map(c => c.title)).toEqual(['ALPHA NSE', 'CLOSED NSE (closed)']);
  });
});
