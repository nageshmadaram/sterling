// @vitest-environment jsdom
import React from 'react';
import {afterEach,describe,expect,it} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {StepUpQualificationAudit,type AuditRow} from './StepUpQualificationAudit';

afterEach(cleanup);
describe('StepUp qualification audit',()=>{
  it('starts collapsed and does not confuse provisional rank with final rank',()=>{
    const blocked={stage:6,state:'NOT_QUALIFIED' as const,reason:'Price acceleration not confirmed'};
    const passed={stage:5,state:'QUALIFIED' as const,reason:'MARKET_SECTOR_ALIGNMENT'};
    const rows:AuditRow[]=[
      {key:'NSE:PASS',symbol:'PASS',sector:'TEST',direction:'BUY',reward_risk:2,provisional_rank:2,unified_rank:1,unified:passed,sectoral:passed},
      {key:'NSE:REJECT',symbol:'REJECT',sector:'TEST',direction:'SELL',reward_risk:3,provisional_rank:1,unified_rank:null,unified:blocked,sectoral:blocked}
    ];
    const {container}=render(<StepUpQualificationAudit rows={rows} mode="unified"/>);
    const details=container.querySelector('details')!;
    expect(details.open).toBe(false);
    details.open=true;
    expect(screen.queryByText('PASS')).toBeNull();
    expect(screen.getByText('REJECT')).toBeTruthy();
    fireEvent.click(screen.getByRole('checkbox',{name:'Include qualified'}));
    expect(screen.getByText('PASS')).toBeTruthy();
    const body=container.querySelector('tbody')!;
    const records=within(body).getAllByRole('row');
    expect(records[0].textContent).toContain('REJECT');
    expect(within(records[0]).getAllByRole('cell')[3].textContent).toBe('—');
    expect(within(records[1]).getAllByRole('cell')[3].textContent).toBe('1');
    fireEvent.change(screen.getByLabelText('Filter qualification stage'),{target:{value:'6'}});
    expect(screen.queryByText('PASS')).toBeNull();
    expect(screen.getByText('REJECT')).toBeTruthy();
  });
  it('does not present missing historical evidence as a known empty universe',()=>{
    const {container}=render(<StepUpQualificationAudit mode="unified" historical/>);
    container.querySelector('details')!.open=true;
    expect(screen.getByText('No stage evidence recorded for this session.')).toBeTruthy();
  });
});
