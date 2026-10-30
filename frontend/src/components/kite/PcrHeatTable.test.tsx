import React from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { PcrPane } from './PcrPane';
import { PCR_CSS } from './pcrCss';
import { DEFAULT_PREFS, savePrefs } from './pcrWidgets';
import { PCR_INDICES, type PcrIndex } from '../../lib/pcr/types';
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
  expect(within(table).getAllByRole('columnheader').map(node => node.textContent)).toEqual(['Time', 'Nifty 50', 'Sensex']);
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

it('spreads the PCR table across the dock and separates fixed ratio/action lanes', () => {
  expect(PCR_CSS).toContain('grid-template-columns:4.8ch minmax(4.6ch,max-content)');
  expect(PCR_CSS).toContain('column-gap:12px');
  expect(PCR_CSS).toContain('font-variant-numeric:tabular-nums;min-width:4.8ch;width:4.8ch;text-align:right');
  expect(PCR_CSS).toContain('.kp-heat-flow-tag{display:block;padding:0;width:auto;min-width:4.6ch');
  expect(PCR_CSS).toContain('.kp-heat-flow-tag--empty{visibility:hidden}');
  expect(PCR_CSS).toContain('.kp-sheet-heat .kp-heat{border:0;background:transparent');
  expect(PCR_CSS).not.toContain('.kp-heat.kp-band-extreme-positive{--kp-band-accent:');
  expect(PCR_CSS).not.toContain('.kp-heat-row:nth-child(even) td');
  expect(PCR_CSS).toContain('.kp-sheet-heat .kp-heat-flow-tag.ce{color:var(--k-green);background:transparent}');
  expect(PCR_CSS).toContain('.kp-sheet-heat .kp-heat-flow-tag.wait{color:var(--k-dim);background:transparent}');
  expect(PCR_CSS).toContain('max-height:min(65vh,560px)');
});


it.each([
 ['one', ['NIFTY'] as PcrIndex[]],
 ['three', ['NIFTY', 'BANKNIFTY', 'SENSEX'] as PcrIndex[]],
 ['all five', PCR_INDICES.map(u => u.id)],
])('renders the %s user-selected index columns with their original PCR marks', async (_label, selected) => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-30T16:00:00+05:30'));
  savePrefs({
    ...DEFAULT_PREFS,
    indices: selected,
    sections: {...DEFAULT_PREFS.sections, book: false, tape: false, legend: false, read: false, heat: true},
  });
  const raw = Object.fromEntries(PCR_INDICES.map((u, i) => [u.id, {
    id: u.id, expiry: '2026-11-03', livePcr: 1.25 + i * 0.1,
    spot: {ltp: 23000, changePer: 0, maxPain: null, vix: null, timestamp: '2026-10-30T15:30:00+05:30'},
    marks: [mark('09:15', 1.25 + i * 0.1)], latest: null,
  }]));
  const series = normalizePcrPayload({series: raw})!.series;
  vi.mocked(fetchPcrDesk).mockResolvedValue({
    asOf: '2026-10-30T15:30:00+05:30', source: 'snapshot', marketOpen: false, series,
  });
  render(<PcrPane />);
  const region = await screen.findByRole('region', {name: 'PCR time grid'});
  expect(region).toHaveAttribute('data-columns', String(selected.length));
  expect(region).toHaveAttribute('tabindex', '0');
  const table = within(region).getByRole('table', {name: '15-minute PCR readings'});
  expect(within(table).getAllByRole('columnheader').map(h => h.textContent))
    .toEqual(['Time', ...PCR_INDICES.filter(u => selected.includes(u.id)).map(u => u.label)]);
  const row = within(table).getAllByRole('row').find(r => r.querySelector('th[scope="row"]')?.textContent === '09:15');
  expect(row?.querySelectorAll('td')).toHaveLength(selected.length);
  selected.forEach(id => expect(row).toHaveTextContent((1.25 + PCR_INDICES.findIndex(u => u.id === id) * 0.1).toFixed(2)));
});

it('keeps the empty-selection state explicit rather than rendering phantom columns', async () => {
  savePrefs({...DEFAULT_PREFS, indices: [], sections:{...DEFAULT_PREFS.sections,heat:true}});
  vi.mocked(fetchPcrDesk).mockResolvedValue({
    asOf:'2026-10-30T15:30:00+05:30', source:'snapshot', marketOpen:false,
    series: normalizePcrPayload({series:{},marketOpen:false})!.series,
  });
  render(<PcrPane />);
  await waitFor(() => expect(screen.getByText('Pick an index.')).toBeInTheDocument());
  expect(screen.queryByRole('region', {name:'PCR time grid'})).not.toBeInTheDocument();
  expect(screen.queryByRole('table', {name:'15-minute PCR readings'})).not.toBeInTheDocument();
});

it('fills the workspace width while preserving the mobile horizontal scroll viewport', () => {
  expect(PCR_CSS).toContain('.kp-sheet-heat{width:100%;max-width:100%;overflow:auto!important');
  expect(PCR_CSS).toContain('.kp-sheet-heat .kp-heat-table{width:100%;table-layout:fixed}');
  expect(PCR_CSS).toContain('.kp-sheet-heat{width:100%;max-height:min(65vh,560px)');
  expect(PCR_CSS).toContain('.kp-body{flex:1;min-height:0;');
  expect(PCR_CSS).toContain('.kp-desk{display:flex;flex-direction:column;height:100%;min-height:0}');
});
