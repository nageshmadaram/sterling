import React from 'react';
import { render, screen, cleanup } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { StepUpHybridPane } from '../StepUpHybridPane';
import type { PhpMaddyHybrid } from '../../../../hooks/useStepUp';
afterEach(cleanup);
it('labels candidate observations without presenting them as trades or parity', () => {
  const data: PhpMaddyHybrid = { policy:'php_entry_maddy_style_v1', qualification:'candidate', live_execution:false,
    feed_blocked:false, counts:{php_signals:1,opened:1,closed:1},
    rows:[{symbol:'ABB',exchange:'NSE',signal_id:1,direction:'BUY',entry_time:'09:15:01',entry:7434,target:7504,stop:7417,
      evidence:'ticker',status:'CLOSED',exit_time:'09:20:00',exit_price:7505,reason:'RUNG_TARGET_OBSERVED'}],recent:[] };
  render(<StepUpHybridPane data={data}/>);
  expect(screen.getByText(/Observations are not trade fills/)).toBeInTheDocument();
  expect(screen.getByText('7434')).toBeInTheDocument();
  expect(screen.getByText('7504')).toBeInTheDocument();
  expect(screen.getByText(/Exit observed/)).toBeInTheDocument();
  expect(screen.queryByRole('button',{name:/buy|sell|trade/i})).not.toBeInTheDocument();
});
it('shows login blockers and unavailable data instead of stale observations', () => {
  render(<StepUpHybridPane blocker="Kite login required"/>);
  expect(screen.getByRole('status')).toHaveTextContent('Kite login required');
  expect(screen.queryByRole('table')).not.toBeInTheDocument();
});
