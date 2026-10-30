import React from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { PcrPane } from './PcrPane';
import { PCR_CSS } from './pcrCss';
import { DEFAULT_PREFS, savePrefs } from './pcrWidgets';
import { fetchPcrDesk, normalizePcrPayload } from '../../lib/pcr/fetchPcr';

vi.mock('../../lib/pcr/fetchPcr', async () => ({
  ...await vi.importActual('../../lib/pcr/fetchPcr'),
  fetchPcrDesk: vi.fn(),
}));
vi.mock('../../hooks/useKite', () => ({ useKiteQuote: () => ({ data: {} }) }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.useRealTimers();
  localStorage.clear();
});

const mark = (hhmm: string, pcr: number) => ({
  hhmm, pcr, volumePcr: pcr, changeOiPcr: pcr, indexClose: 23000,
});

it('shows the NIFTY/SENSEX 15-minute PCR values in the redesigned table without changing the feed', async () => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-30T16:00:00+05:30'));
  savePrefs({
    ...DEFAULT_PREFS,
    indices: ['NIFTY', 'SENSEX'],
    sections: { ...DEFAULT_PREFS.sections, book: false, tape: false, legend: false, read: false, heat: true },
  });
  const series = normalizePcrPayload({
    series: {
      NIFTY: {
        id: 'NIFTY', expiry: '2026-11-03', livePcr: 1.41,
        spot: { ltp: 23000, changePer: 0, maxPain: null, vix: null, timestamp: '2026-10-30T15:30:00+05:30' },
        marks: [mark('09:15', 1.44), mark('09:30', 1.41)], latest: null,
      },
      SENSEX: {
        id: 'SENSEX', expiry: '2026-11-05', livePcr: 1.68,
        spot: { ltp: 74000, changePer: 0, maxPain: null, vix: null, timestamp: '2026-10-30T15:30:00+05:30' },
        marks: [mark('09:15', 1.78), mark('09:30', 1.68)], latest: null,
      },
    },
  })!.series;
  vi.mocked(fetchPcrDesk).mockResolvedValue({
    asOf: '2026-10-30T15:30:00+05:30', source: 'snapshot', marketOpen: false,
    series,
  });
  render(<PcrPane />);
  const table = await screen.findByRole('table', { name: '15-minute PCR readings' });
  expect(within(table).getAllByRole('columnheader').map(node => node.textContent)).toEqual(['Time', 'Nifty', 'Sensex']);
  const rows = [...table.querySelectorAll('tbody tr')];
  const first = rows.find(row => row.querySelector('th')?.textContent === '09:15');
  const second = rows.find(row => row.querySelector('th')?.textContent === '09:30');
  expect(first?.querySelectorAll('td')).toHaveLength(2);
  expect(first).toHaveTextContent('1.44');
  expect(first).toHaveTextContent('1.78');
  expect(second).toHaveTextContent('1.41');
  expect(second).toHaveTextContent('1.68');
  expect(table.querySelectorAll('th[scope="row"]').length).toBeGreaterThanOrEqual(2);
  await waitFor(() => expect(screen.getByRole('status', { name: 'PCR data status' })).toHaveTextContent('Historical PCR'));
});

it('uses Sterling-theme tokens for compact band indicators instead of full-cell green/red fills', () => {
  expect(PCR_CSS).toContain('.kp-sheet-heat .kp-heat{--kp-band-accent:var(--k-border)');
  expect(PCR_CSS).toContain('.kp-heat.kp-band-extreme-positive{--kp-band-accent:var(--k-green)');
  expect(PCR_CSS).toContain('.kp-heat.kp-band-extreme-negative{--kp-band-accent:var(--k-red)');
  expect(PCR_CSS).toContain('width:max-content;max-width:100%;min-width:102px');
  expect(PCR_CSS).toContain('max-height:min(65vh,560px)');
});
