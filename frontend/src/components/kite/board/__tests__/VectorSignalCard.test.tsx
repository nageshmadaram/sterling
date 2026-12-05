import React from 'react';
import {afterEach,describe,expect,it} from 'vitest';
import {cleanup,render,screen} from '@testing-library/react';
import {VectorSignalCard,type VectorSignalView} from '../VectorSignalCard';

const now=1796292000000;
const row:VectorSignalView={
  signalId:'fixture',accountScope:'scope-a',underlying:'FIXTURE',asset:'STOCK',
  contract:'FIXTURE-CE',strike:100,expiry:'2026-12-31',side:'CE',
  horizon:'INTRADAY',setup:'ORB',timestampMs:now-1000,entryDeadlineMs:now+1000,
  entryAsk:10,underlyingAtSignal:101,underlyingStop:99,status:'ENTRY',
  quote:{observedAtMs:now-100,bid:11,underlying:102},
};
afterEach(cleanup);
describe('VECTOR signal card',()=>{
  it('shows a fresh qualified entry and not an order control',()=>{
    render(<VectorSignalCard signal={row} accountScope="scope-a" serverNowMs={now} maxQuoteAgeMs={5000}/>);
    expect(screen.getByText('BUY CE')).toBeVisible();
    expect(screen.queryByRole('button',{name:/buy/i})).toBeNull();
  });
  it('refuses stale or expired entry instructions',()=>{
    const stale={...row,quote:{...row.quote!,observedAtMs:now-6000}};
    const {rerender}=render(<VectorSignalCard signal={stale} accountScope="scope-a" serverNowMs={now} maxQuoteAgeMs={5000}/>);
    expect(screen.queryByText('BUY CE')).toBeNull();
    rerender(<VectorSignalCard signal={row} accountScope="scope-a" serverNowMs={now+1000} maxQuoteAgeMs={5000}/>);
    expect(screen.getByText('Entry expired')).toBeVisible();
    expect(screen.queryByText('BUY CE')).toBeNull();
  });
  it('isolates account scope and preserves unknown exit prices',()=>{
    const {rerender}=render(<VectorSignalCard signal={row} accountScope="scope-b" serverNowMs={now} maxQuoteAgeMs={5000}/>);
    expect(screen.queryByText('BUY CE')).toBeNull();
    rerender(<VectorSignalCard signal={{...row,status:'EXIT',quote:undefined}} accountScope="scope-a" serverNowMs={now} maxQuoteAgeMs={5000}/>);
    expect(screen.getByText('SELL TO CLOSE')).toBeVisible();
    expect(screen.getByText('Exit bid')).toBeVisible();
    expect(screen.queryByText('11.00')).toBeNull();
  });
});
