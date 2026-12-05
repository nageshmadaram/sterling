import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {SignalCard} from './PcrSignalWorkspace';
import type {Card} from './PcrAutomaticScan';
afterEach(cleanup);
const now=1794889800000;
const card:Card={underlying:'AXISBANK',exchange:'NFO',expiry:'2026-11-26',mode:'continuation',side:'call',
 strike:1200,symbol:'AXISBANKTESTCE',spot:1198,ltp:20,max_entry:21,entry_reference:20,quantity:100,
 quote_ms:now-1000,signal_ms:now-500,full_loss_reference:2050,planning:{version:'pcr-planning-levels-v1',
 target_reference:23,stop_reference:18.5,stop_reason:null,round_trip_cost:50,target_rupees:250,stop_rupees:200,
 reference_only:true,actual_fill:false}};
it('renders compact option card with levels expanded',()=>{
 render(<SignalCard card={card} now={now}/>);
 expect(screen.getByText('BUY 1200 CE')).toBeTruthy();
 expect(screen.getByText('Research candidate · not a confirmed trade')).toBeTruthy();
 const details=screen.getByText('BUY 1200 CE').closest('details')!;
 expect(details.open).toBe(false);
 fireEvent.click(details.querySelector('summary')!);
 expect(screen.getByText('₹23')).toBeTruthy();
 expect(screen.getByText('₹18.5')).toBeTruthy();
});
it('does not present previous candidates as fresh even when their timestamp is recent',()=>{
 render(<SignalCard card={card} now={now} historical/>);
 expect(screen.getByText('Expired candidate · not a confirmed trade')).toBeTruthy();
 expect(screen.queryByText('Research candidate · not a confirmed trade')).toBeNull();
});
