import React from 'react';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import '@testing-library/jest-dom/vitest';
import type { PcrIndex, PcrSlot } from '../../lib/pcr/types';
import { PCR_INDICES } from '../../lib/pcr/types';
import { CombinedPcrTimeTable } from './CombinedPcrTimeTable';

const slot = (hhmm: string, pcr: number | null, delta: number | null): PcrSlot => ({
  hhmm, label: hhmm,
  minutes: Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5)),
  pcr, delta, band: pcr == null ? 'empty' : 'positive', live: false,
  observedHhmm: pcr == null ? null : hhmm,
});

it('joins PCR and flow by actual time, never by the other index row offset', () => {
  const cols = PCR_INDICES.filter(u => ['NIFTY', 'SENSEX'].includes(u.id));
  const boards = Object.fromEntries(
    PCR_INDICES.map(u => [u.id, [] as PcrSlot[]]),
  ) as Record<PcrIndex, PcrSlot[]>;
  boards.NIFTY = [slot('09:15', 1.31, null), slot('09:30', 1.41, 0.10)];
  boards.SENSEX = [slot('09:30', 1.72, null)];
  const onToggleSort = vi.fn();
  render(<CombinedPcrTimeTable
    cols={cols}
    slots={[slot('09:15', null, null), slot('09:30', null, null), slot('09:45', null, null)]}
    boards={boards}
    metric="oi" sortOrder="desc" onToggleSort={onToggleSort}
  />);
  const viewport = screen.getByRole('region', { name: 'Combined PCR time entries' });
  const table = within(viewport).getByRole('table', { name: 'Combined 15-minute PCR and Flow Tape' });
  const rows = [...table.querySelectorAll('tbody tr')];
  expect(rows).toHaveLength(2); // 09:45 has no actual print in either index
  expect(rows[0]).toHaveTextContent('09:30');
  expect(rows[0].querySelectorAll('td')[0]).toHaveTextContent('1.41');
  expect(rows[0].querySelectorAll('td')[1]).toHaveTextContent('1.72');
  expect(rows[1]).toHaveTextContent('09:15');
  expect(rows[1].querySelectorAll('td')[0]).toHaveTextContent('1.31');
  expect(rows[1].querySelectorAll('td')[1]).toHaveTextContent('—'); // no false Sensex print
  expect(rows[0].querySelector('.kp-combined-delta')).toHaveTextContent('+0.10');
  const details = rows[0].querySelector('details');
  expect(details).not.toBeNull();
  // The newest observed interval opens without requiring a click.
  expect(details).toHaveAttribute('open');
  expect(details).toHaveTextContent('1.31 → 1.41');
  // The user can still manually close and reopen it.
  fireEvent.click(within(details as HTMLElement).getByText('Why'));
  expect(details).not.toHaveAttribute('open');
  fireEvent.click(within(details as HTMLElement).getByText('Why'));
  expect(details).toHaveAttribute('open');
  fireEvent.click(screen.getByRole('button', { name: 'Newest first ↓' }));
  expect(onToggleSort).toHaveBeenCalledTimes(1);
});

it('opens Why for each selected index at the current observation, not for older time rows', () => {
  const cols = PCR_INDICES.filter(u => ['NIFTY', 'SENSEX'].includes(u.id));
  const boards = Object.fromEntries(PCR_INDICES.map(u => [u.id, [] as PcrSlot[]])) as Record<PcrIndex, PcrSlot[]>;
  boards.NIFTY = [slot('09:15', 1.31, 0.03), slot('09:30', 1.41, 0.10)];
  boards.SENSEX = [slot('09:15', 1.52, 0.02), slot('09:30', 1.62, 0.10)];
  const slots = [slot('09:15', null, null), slot('09:30', null, null)];
  const { rerender } = render(<CombinedPcrTimeTable cols={cols} slots={slots}
    boards={boards} metric="oi" sortOrder="desc" onToggleSort={() => {}} />);
  let rows = [...screen.getByRole('table', { name: 'Combined 15-minute PCR and Flow Tape' }).querySelectorAll('tbody tr')];
  expect(rows[0]).toHaveTextContent('09:30');
  expect(rows[0].querySelectorAll('details')).toHaveLength(2);
  [...rows[0].querySelectorAll('details')].forEach(detail => expect(detail).toHaveAttribute('open'));
  [...rows[1].querySelectorAll('details')].forEach(detail => expect(detail).not.toHaveAttribute('open'));

  // Sort changes must not relocate which observation is considered current.
  rerender(<CombinedPcrTimeTable cols={cols} slots={slots}
    boards={boards} metric="oi" sortOrder="asc" onToggleSort={() => {}} />);
  rows = [...screen.getByRole('table', { name: 'Combined 15-minute PCR and Flow Tape' }).querySelectorAll('tbody tr')];
  expect(rows[0]).toHaveTextContent('09:15');
  [...rows[0].querySelectorAll('details')].forEach(detail => expect(detail).not.toHaveAttribute('open'));
  [...rows[1].querySelectorAll('details')].forEach(detail => expect(detail).toHaveAttribute('open'));

  // A manually expanded older Why remains open on data refresh.
  const older = rows[0].querySelector('details') as HTMLDetailsElement;
  fireEvent.click(within(older).getByText('Why'));
  expect(older).toHaveAttribute('open');
  rerender(<CombinedPcrTimeTable cols={cols} slots={[...slots]}
    boards={{...boards}} metric="oi" sortOrder="asc" onToggleSort={() => {}} />);
  expect(older).toHaveAttribute('open');
});

it('auto-moves expanded Why when a new live PCR interval becomes current', () => {
  const cols = PCR_INDICES.filter(u => u.id === 'NIFTY');
  const first = [slot('09:15', 1.31, null), {...slot('09:30', 1.41, 0.10), live: true}];
  const boards = Object.fromEntries(PCR_INDICES.map(u => [u.id, [] as PcrSlot[]])) as Record<PcrIndex, PcrSlot[]>;
  boards.NIFTY = first;
  const baseSlots = ['09:15', '09:30', '09:45'].map(t => slot(t, null, null));
  const { rerender } = render(<CombinedPcrTimeTable cols={cols} slots={baseSlots}
    boards={boards} metric="oi" sortOrder="desc" onToggleSort={() => {}} />);
  const table = screen.getByRole('table', { name: 'Combined 15-minute PCR and Flow Tape' });
  expect(table.querySelectorAll('tbody tr')).toHaveLength(2);
  expect(table.querySelector('tbody tr')?.textContent).toContain('09:30');
  expect(table.querySelector('tbody tr details')).toHaveAttribute('open');

  const nextBoards = { ...boards, NIFTY: [
    slot('09:15', 1.31, null), slot('09:30', 1.41, 0.10),
    {...slot('09:45', 1.57, 0.16), live: true},
  ] };
  rerender(<CombinedPcrTimeTable cols={cols} slots={baseSlots}
    boards={nextBoards} metric="oi" sortOrder="desc" onToggleSort={() => {}} />);
  const rows = [...table.querySelectorAll('tbody tr')];
  expect(rows).toHaveLength(3);
  expect(rows[0]).toHaveTextContent('09:45');
  expect(rows[0].querySelector('details')).toHaveAttribute('open');
  expect(rows[1]).toHaveTextContent('09:30');
  expect(rows[1].querySelector('details')).not.toHaveAttribute('open');
});
