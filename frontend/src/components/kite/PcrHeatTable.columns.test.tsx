import React from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { PcrPane } from './PcrPane';
import { DEFAULT_PREFS, savePrefs } from './pcrWidgets';
import { PCR_INDICES, type PcrIndex, type PcrDeskPayload } from '../../lib/pcr/types';
import { fetchPcrDesk, normalizePcrPayload } from '../../lib/pcr/fetchPcr';

vi.mock('../../lib/pcr/fetchPcr', async () => ({
  ...await vi.importActual('../../lib/pcr/fetchPcr'),
  fetchPcrDesk: vi.fn(),
}));
vi.mock('../../hooks/useKite', () => ({ useKiteQuote: () => ({ data: {} }) }));

const fixture = (): PcrDeskPayload => ({
  asOf: '2026-10-30T15:30:00+05:30',
  source: 'snapshot',
  marketOpen: false,
  series: normalizePcrPayload({
    series: Object.fromEntries(PCR_INDICES.map((u, i) => [u.id, {
      id: u.id,
      expiry: '2026-11-05',
      livePcr: 1 + i / 10,
      spot: { ltp: 22000, changePer: 0, maxPain: null, vix: null, timestamp: '2026-10-30T15:30:00+05:30' },
      marks: [{ hhmm: '09:15', pcr: 1 + i / 10, volumePcr: 1, changeOiPcr: 0, indexClose: 22000 }],
      latest: null,
    }])),
  })!.series,
});

function configure(indices: PcrIndex[]) {
  savePrefs({
    ...DEFAULT_PREFS,
    indices,
    sections: { book: false, heat: true, tape: false, legend: false, read: false },
  });
  vi.mocked(fetchPcrDesk).mockResolvedValue(fixture());
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.clearAllMocks();
  localStorage.clear();
});

it.each([
  ['one index', ['MIDCPNIFTY']],
  ['three indexes', ['NIFTY', 'FINNIFTY', 'SENSEX']],
  ['all five indexes', ['NIFTY', 'BANKNIFTY', 'FINNIFTY', 'SENSEX', 'MIDCPNIFTY']],
] as [string, PcrIndex[]][])('renders %s in the chosen desk order without fixed NIFTY/SENSEX columns', async (_case, selected) => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-30T16:00:00+05:30'));
  configure(selected);
  const { container } = render(<PcrPane />);
  const table = await screen.findByRole('table', { name: '15-minute PCR readings' });
  const labels = selected.map(id => PCR_INDICES.find(x => x.id === id)!.label);
  expect(within(table).getAllByRole('columnheader').map(node => node.textContent)).toEqual(['Time', ...labels]);
  expect(table.querySelectorAll('col')).toHaveLength(selected.length + 1);
  expect(container.querySelector('.kp-sheet-heat')).toHaveAttribute('data-columns', String(selected.length));
  expect(table.getAttribute('style')).toContain(`min-width: ${96 + selected.length * 156}px`);
  const first = [...table.querySelectorAll('tbody tr')].find(row => row.querySelector('th')?.textContent === '09:15');
  expect(first?.querySelectorAll('td')).toHaveLength(selected.length);
  selected.forEach(id => {
    const i = PCR_INDICES.findIndex(u => u.id === id);
    expect(first).toHaveTextContent((1 + i / 10).toFixed(2));
  });
});

it('shows a helpful selection prompt instead of an empty time-only table', async () => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-30T16:00:00+05:30'));
  configure([]);
  render(<PcrPane />);
  // #349 made the empty selection an explicit desk-level prompt; no time grid
  // (and so no time-only table) is mounted until an index is chosen.
  expect(await screen.findByText('Pick an index.')).toBeVisible();
  expect(screen.queryByRole('region', { name: 'PCR time grid' })).not.toBeInTheDocument();
  expect(screen.queryByRole('table', { name: '15-minute PCR readings' })).not.toBeInTheDocument();
});
