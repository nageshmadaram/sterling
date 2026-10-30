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
  fireEvent.click(within(details as HTMLElement).getByText('Why'));
  expect(details).toHaveAttribute('open');
  expect(details).toHaveTextContent('1.31 → 1.41');
  fireEvent.click(screen.getByRole('button', { name: 'Newest first ↓' }));
  expect(onToggleSort).toHaveBeenCalledTimes(1);
});
