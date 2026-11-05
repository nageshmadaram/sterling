import React from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { PcrPane } from './PcrPane';
import { PCR_CSS } from './pcrCss';
import { DEFAULT_PREFS, savePrefs, loadPrefs, shouldMergePcrTimeTables, normalizeMergeLimit } from './pcrWidgets';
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
  // PCR provenance is published to the shared footer information feed
  // (4c51f15b1), not rendered as an in-pane status row or button.
  const statuses: string[] = [];
  const listener = (event: Event) => {
    const status = (event as CustomEvent<{ status?: string } | null>).detail?.status;
    if (status) statuses.push(status);
  };
  window.addEventListener('sterling-pcr-information', listener);
  try {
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
  await waitFor(() => expect(statuses.some(status => /Historical PCR.*not current/.test(status))).toBe(true));
  } finally {
    window.removeEventListener('sterling-pcr-information', listener);
  }
});

it('spreads the PCR table across the dock and separates fixed ratio/action lanes', () => {
  expect(PCR_CSS).toContain('grid-template-columns:4.8ch minmax(4.6ch,max-content)');
  expect(PCR_CSS).toContain('column-gap:12px');
  expect(PCR_CSS).toContain('font-variant-numeric:tabular-nums;min-width:4.8ch;width:4.8ch;text-align:right');
  expect(PCR_CSS).toContain('.kp-heat-flow-tag{display:block;padding:0;width:auto;min-width:4.6ch');
  expect(PCR_CSS).toContain('.kp-heat-flow-tag--empty{visibility:hidden}');
  expect(PCR_CSS).toContain('.kp-sheet-heat .kp-heat{border:0}');
  expect(PCR_CSS).not.toContain('.kp-sheet-heat .kp-heat{border:0;background:transparent');
  expect(PCR_CSS).toContain('.kp-band-extreme-positive{background:#1b5e4a;color:#f4f4f5}');
  expect(PCR_CSS).toContain('.kp-band-extreme-negative{background:#a33a3a;color:#f4f4f5}');
  expect(PCR_CSS).toContain('.kp-sheet-heat .kp-heat-val{font-size:12px;font-weight:550;letter-spacing:0;font-variant-numeric:tabular-nums;min-width:4.8ch;width:4.8ch;text-align:right;color:inherit}');
  expect(PCR_CSS).not.toContain('.kp-heat.kp-band-extreme-positive{--kp-band-accent:');
  expect(PCR_CSS).not.toContain('.kp-heat-row:nth-child(even) td');
  expect(PCR_CSS).toContain('.kp-sheet-heat .kp-heat-flow-tag.ce{color:inherit;background:transparent}');
  expect(PCR_CSS).toContain('.kp-sheet-heat .kp-heat-flow-tag.wait{color:inherit;background:transparent}');
  expect(PCR_CSS).not.toContain('max-height:min(65vh,560px)');   // no nested vertical scroll box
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

it('renders compact five-row Flow Tape viewport, keeps older rows scrollable and exposes on-demand explanations', async () => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-30T16:00:00+05:30'));
  savePrefs({
    ...DEFAULT_PREFS,
    layout: 'table',
    indices: ['NIFTY', 'SENSEX'],
    sections: { ...DEFAULT_PREFS.sections, book: false, heat: false, tape: true, legend: false, read: false },
  });
  const times = ['09:15', '09:30', '09:45', '10:00', '10:15', '10:30', '10:45'];
  const series = normalizePcrPayload({
    series: Object.fromEntries(['NIFTY', 'SENSEX'].map((id, i) => [id, {
      id, expiry: '2026-11-03', livePcr: 1.85 + i * .10,
      spot: { ltp: 23000, changePer: 0, maxPain: null, vix: null, timestamp: '2026-10-30T15:30:00+05:30' },
      marks: times.map((time, j) => mark(time, 1.25 + i * .10 + j * .10)), latest: null,
    }]))
  })!.series;
  vi.mocked(fetchPcrDesk).mockResolvedValue({
    asOf: '2026-10-30T15:30:00+05:30', source: 'snapshot', marketOpen: false, series,
  });
  render(<PcrPane />);
  const viewport = await screen.findByRole('region', { name: 'Flow Tape entries' });
  expect(viewport).not.toHaveAttribute('tabindex');   // the page scrolls, not the table
  const rows = viewport.querySelectorAll('tbody tr');
  expect(rows).toHaveLength(times.length); // older data is never truncated or discarded
  expect(rows[0]).toHaveTextContent('10:45');
  expect(rows[rows.length - 1]).toHaveTextContent('09:15');
  expect(screen.queryByText(/Showing 5 of/)).toBeNull();   // every row is on the page
  expect(viewport.querySelectorAll('.kp-tape-reason summary').length).toBeGreaterThan(0);
  expect(viewport.querySelectorAll('td.kp-flow-ce, td.kp-flow-pe').length).toBeGreaterThan(0);
  expect(viewport.querySelector('.kp-tape-table thead th:nth-child(2)')).toHaveTextContent(/nifty/i);
  expect(viewport.querySelector('.kp-tape-table thead th:nth-child(2)')).not.toHaveTextContent('Buy CE');
  fireEvent.click(screen.getByRole('button', { name: 'Newest first ↓' }));
  const reversed = viewport.querySelectorAll('tbody tr');
  expect(reversed[0]).toHaveTextContent('09:15');
  expect(screen.queryByText(/Scroll inside the table/)).toBeNull();
});

it('uses the same minimal, aligned design in Flow Tape, with every row on the page', () => {
  // Only sideways scrolling: a vertical box here trapped the wheel and showed 5 of ~26 rows.
  expect(PCR_CSS).toContain('.kp-tape-viewport{width:100%;max-width:100%;max-height:none;overflow-x:auto;overflow-y:hidden;');
  expect(PCR_CSS).toContain('grid-template-columns:4.6ch minmax(0,1fr) auto');
  expect(PCR_CSS).toContain('.kp-tape-reason summary{list-style:none;cursor:pointer');
  expect(PCR_CSS).not.toContain('.kp-tape-row:nth-child(even) td{background:color-mix(');
  expect(PCR_CSS).toContain('.kp-tape-row td{height:42px;padding:7px 10px;border-bottom:1px solid color-mix(in srgb,var(--k-border) 45%,transparent);vertical-align:middle;font-size:11.5px;line-height:1.3;text-align:left;background:var(--kp-flow-bg,var(--k-surface))}');
  expect(PCR_CSS).toContain('.kp-flow-ce{--kp-flow-bg:color-mix(in srgb,var(--k-green) 12%,var(--k-surface))}');
  expect(PCR_CSS).toContain('.kp-flow-pe{--kp-flow-bg:color-mix(in srgb,var(--k-red) 12%,var(--k-surface))}');
  expect(PCR_CSS).toContain('.kp-tape-row:nth-child(even) td{background:var(--kp-flow-bg,var(--k-surface))}');
  expect(PCR_CSS).toContain('.kp-sheet-tape.one{width:100%;max-width:100%}');
  expect(PCR_CSS).toContain('.kp-sheet-tape.one table{width:100%}');
});

it('fills the workspace width while preserving the mobile horizontal scroll viewport', () => {
  expect(PCR_CSS).toContain('.kp-sheet-heat{width:100%;max-width:100%;overflow-x:auto!important;overflow-y:hidden!important}');
  expect(PCR_CSS).toContain('.kp-sheet-heat .kp-heat-table{width:100%;table-layout:fixed}');
  expect(PCR_CSS).toContain('.kp-sheet-heat{width:100%;max-height:none}');
  expect(PCR_CSS).toContain('.kp-body{flex:1;min-height:0;');
  expect(PCR_CSS).toContain('.kp-desk{display:flex;flex-direction:column;height:100%;min-height:0}');
});

it('defaults to Auto-merge with threshold 2 and preserves legacy preferences', () => {
  expect(DEFAULT_PREFS.timeTableMode).toBe('auto');
  expect(DEFAULT_PREFS.mergeLimit).toBe(2);
  expect(shouldMergePcrTimeTables('auto', 1, 2)).toBe(true);
  expect(shouldMergePcrTimeTables('auto', 2, 2)).toBe(true);
  expect(shouldMergePcrTimeTables('auto', 3, 2)).toBe(false);
  expect(shouldMergePcrTimeTables('separate', 1, 5)).toBe(false);
  expect(shouldMergePcrTimeTables('mixed', 5, 1)).toBe(true);
  expect(shouldMergePcrTimeTables('mixed', 0, 1)).toBe(false);
  expect(normalizeMergeLimit(-1)).toBe(2);
  expect(normalizeMergeLimit(50)).toBe(2);
  expect(normalizeMergeLimit(3)).toBe(3);
  localStorage.setItem('sterling.pcr.desk.v2', '{}');
  const migrated = loadPrefs();
  expect(migrated.timeTableMode).toBe('auto');
  expect(migrated.mergeLimit).toBe(2);
});

it.each([
  ['default two', 'auto', 2, ['NIFTY', 'SENSEX'], true],
  ['above default', 'auto', 2, ['NIFTY', 'SENSEX', 'BANKNIFTY'], false],
  ['custom threshold', 'auto', 3, ['NIFTY', 'SENSEX', 'BANKNIFTY'], true],
  ['always separate', 'separate', 5, ['NIFTY', 'SENSEX'], false],
  ['always mixed', 'mixed', 1, PCR_INDICES.map(u => u.id), true],
] as const)('time table mode: %s', async (_name, timeTableMode, mergeLimit, indices, mixed) => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-30T16:00:00+05:30'));
  savePrefs({
    ...DEFAULT_PREFS,
    indices: [...indices],
    timeTableMode,
    mergeLimit,
    sections: { ...DEFAULT_PREFS.sections, book: false, heat: true, tape: true, legend: false, read: false },
  });
  const times = ['09:15', '09:30', '09:45', '10:00', '10:15', '10:30', '10:45'];
  const series = normalizePcrPayload({ series: Object.fromEntries(
    PCR_INDICES.map((u, i) => [u.id, {
      id: u.id, expiry: '2026-11-03', livePcr: 1.90 + i * 0.10,
      spot: { ltp: 23000, changePer: 0, maxPain: null, vix: null, timestamp: '2026-10-30T15:30:00+05:30' },
      marks: times.map((time, j) => mark(time, 1.20 + i * .10 + j * .10)),
      latest: null,
    }])
  ) })!.series;
  vi.mocked(fetchPcrDesk).mockResolvedValue({
    asOf: '2026-10-30T15:30:00+05:30', source: 'snapshot', marketOpen: false, series,
  });
  render(<PcrPane />);
  if (mixed) {
    const viewport = await screen.findByRole('region', { name: 'Combined PCR time entries' });
    const table = within(viewport).getByRole('table', { name: 'Combined 15-minute PCR and Flow Tape' });
    expect(viewport.querySelectorAll('tbody tr')).toHaveLength(7);
    expect(viewport.querySelector('tbody tr')?.textContent).toContain('10:45');
    expect(within(table).getAllByRole('columnheader')).toHaveLength(indices.length + 1);
    expect(table.querySelector('tbody tr td')?.textContent).toMatch(/1\.\d\d/);
    expect(viewport.querySelectorAll('.kp-combined-action').length).toBeGreaterThan(0);
    expect(viewport.querySelectorAll('.kp-combined-value.kp-band-extreme-positive, .kp-combined-value.kp-band-highly-positive').length).toBeGreaterThan(0);
    expect(viewport.querySelectorAll('td.kp-flow-ce, td.kp-flow-pe').length).toBeGreaterThan(0);
    expect(viewport.querySelectorAll('.kp-combined-reason summary').length).toBeGreaterThan(0);
    expect(screen.queryByRole('region', { name: 'PCR time grid' })).toBeNull();
    expect(screen.queryByRole('region', { name: 'Flow Tape entries' })).toBeNull();
    expect(screen.queryByText(/Showing 5 of/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Newest first ↓' }));
    expect(viewport.querySelector('tbody tr')?.textContent).toContain('09:15');
  } else {
    expect(await screen.findByRole('region', { name: 'PCR time grid' })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Flow Tape entries' })).toBeInTheDocument();
    expect(screen.queryByRole('table', { name: 'Combined 15-minute PCR and Flow Tape' })).toBeNull();
  }
});

it('allows changing table mode and threshold in the page settings without discarding selected indices', async () => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-30T16:00:00+05:30'));
  savePrefs({ ...DEFAULT_PREFS, indices: ['NIFTY', 'SENSEX'] });
  vi.mocked(fetchPcrDesk).mockResolvedValue({
    asOf: '2026-10-30T15:30:00+05:30', source: 'snapshot', marketOpen: false,
    series: normalizePcrPayload({ series: {
      NIFTY: { id: 'NIFTY', expiry: '2026-11-03', livePcr: 1.40,
        spot: { ltp: 23000, changePer: 0, maxPain: null, vix: null, timestamp: '2026-10-30T15:30:00+05:30' },
        marks: [mark('09:15', 1.4), mark('09:30', 1.5)], latest: null },
      SENSEX: { id: 'SENSEX', expiry: '2026-11-03', livePcr: 1.55,
        spot: { ltp: 74000, changePer: 0, maxPain: null, vix: null, timestamp: '2026-10-30T15:30:00+05:30' },
        marks: [mark('09:15', 1.5), mark('09:30', 1.6)], latest: null },
    } })!.series,
  });
  render(<PcrPane />);
  expect(await screen.findByRole('region', { name: 'Combined PCR time entries' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Settings' }));
  fireEvent.click(screen.getByRole('button', { name: 'Separate' }));
  expect(loadPrefs().timeTableMode).toBe('separate');
  expect(screen.getByRole('region', { name: 'PCR time grid' })).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Maximum indices for auto-merge'), { target: { value: '3' } });
  fireEvent.click(screen.getByRole('button', { name: 'Auto-merge' }));
  expect(loadPrefs().mergeLimit).toBe(3);
  expect(loadPrefs().indices).toEqual(['NIFTY', 'SENSEX']);
  expect(screen.getByRole('region', { name: 'Combined PCR time entries' })).toBeInTheDocument();

  const visibility = screen.getByRole('checkbox', { name: 'Show PCR & Flow Tape tables' });
  expect(visibility).toBeChecked();
  fireEvent.click(visibility);
  expect(visibility).not.toBeChecked();
  expect(loadPrefs().showTimeTables).toBe(false);
  expect(screen.queryByRole('region', { name: 'Combined PCR time entries' })).not.toBeInTheDocument();
  expect(screen.queryByRole('region', { name: 'PCR time grid' })).not.toBeInTheDocument();
  expect(screen.queryByRole('region', { name: 'Flow Tape entries' })).not.toBeInTheDocument();
  expect(loadPrefs().indices).toEqual(['NIFTY', 'SENSEX']);
  expect(loadPrefs().mergeLimit).toBe(3);

  // A hidden time-table area must remain hidden even when users select
  // the "Separate" layout. Turning visibility back on restores both.
  fireEvent.click(screen.getByRole('button', { name: 'Separate' }));
  expect(screen.queryByRole('region', { name: 'PCR time grid' })).not.toBeInTheDocument();
  fireEvent.click(visibility);
  expect(visibility).toBeChecked();
  expect(loadPrefs().timeTableMode).toBe('separate');
  expect(screen.getByRole('region', { name: 'PCR time grid' })).toBeInTheDocument();
  expect(screen.getByRole('region', { name: 'Flow Tape entries' })).toBeInTheDocument();
  expect(loadPrefs().sections.heat).toBe(true);
  expect(loadPrefs().sections.tape).toBe(true);
});

it('enforces 100%-wide containers in all layouts; the combined table scrolls only sideways', () => {
  expect(PCR_CSS).toContain('.kp-sheet-heat{width:100%;max-width:100%');
  expect(PCR_CSS).toContain('.kp-sheet-tape{width:100%;min-width:0}');
  expect(PCR_CSS).toContain('.kp-sheet-combined{width:100%;max-width:100%');
  expect(PCR_CSS).toContain('.kp-combined-viewport{width:100%;max-width:100%');
  expect(PCR_CSS).toContain('.kp-combined-viewport{width:100%;max-width:100%;max-height:none;overflow-x:auto;overflow-y:hidden;');
  expect(PCR_CSS).toContain('.kp-combined-table{width:100%;table-layout:fixed;');
  expect(PCR_CSS).toContain('.kp-combined-cell{display:grid;grid-template-columns:5ch 4.6ch 6ch auto;');
});

it('uses the selected Sensex timeline when Nifty is unavailable and does not shift missing index readings', async () => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date('2026-10-30T16:00:00+05:30'));
  savePrefs({
    ...DEFAULT_PREFS,
    indices: ['SENSEX', 'MIDCPNIFTY'],
    timeTableMode: 'auto',
    mergeLimit: 2,
    sections: { ...DEFAULT_PREFS.sections, book: false, heat: true, tape: true, legend: false, read: false },
  });
  const series = normalizePcrPayload({
    series: {
      SENSEX: {
        id: 'SENSEX', expiry: '2026-11-05', livePcr: 1.58,
        spot: { ltp: 74000, changePer: 0, maxPain: null, vix: null, timestamp: '2026-10-30T15:30:00+05:30' },
        marks: [mark('09:15', 1.40), mark('09:30', 1.58)], latest: null,
      },
    },
  })!.series;
  vi.mocked(fetchPcrDesk).mockResolvedValue({
    asOf: '2026-10-30T15:30:00+05:30', source: 'snapshot',
    marketOpen: false, series,
  });
  render(<PcrPane />);
  const table = await screen.findByRole('table', { name: 'Combined 15-minute PCR and Flow Tape' });
  expect(within(table).getAllByRole('columnheader').map(h => h.textContent))
    .toEqual(['Time', 'Sensex', 'Midcap Nifty']);
  const rows = [...table.querySelectorAll('tbody tr')];
  expect(rows).toHaveLength(2);
  expect(rows[0]).toHaveTextContent('09:30');
  expect(rows[0].querySelectorAll('td')[0]).toHaveTextContent('1.58');
  expect(rows[0].querySelectorAll('td')[1]).toHaveTextContent('—');
  expect(rows[1]).toHaveTextContent('09:15');
  expect(rows[1].querySelectorAll('td')[0]).toHaveTextContent('1.40');
});
