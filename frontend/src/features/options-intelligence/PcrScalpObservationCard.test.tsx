import {cleanup,render,screen,within} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {PcrScalpObservationCard} from './PcrScalpObservationCard';
import type {ScalpSignal} from './pcrScalpObservation';
afterEach(cleanup);
const s:ScalpSignal={source_ms:3000,callback_ms:3100,spot:102,bid:11,ask:11.1,entry_cap:12,quantity:1200,evidence:{
 version:'pcr-scalp-observation-v1',prior_source_ms:2000,prior_callback_ms:2100,prior_spot:101,prior_bid:10.5,prior_ask:10.6,
 entry_reference:11.2,sell_vwap_velocity:.5,sell_vwap_acceleration:.2}};
const card=(signal:ScalpSignal|null)=>render(<PcrScalpObservationCard underlying="AXISBANK" symbol="EXACTCE" expiry="2026-12-29"
 side="call" signal={signal} statusText="Historical"><span>Actual P&amp;L unavailable</span></PcrScalpObservationCard>);
it('renders observed bid changes and no synthetic chain values',()=>{
 const view=card(s);
 const details=view.container.querySelector('details')!;
 expect(screen.getByText('EXACTCE')).toBeTruthy();
 expect(within(details.querySelector('summary')!).getByText('+0.50')).toBeTruthy();
 details.open=true;
 expect(within(screen.getByRole('region',{name:'Scalp market intelligence'})).getByText('+1.00')).toBeTruthy();
 expect(screen.getByText(/PCR, OI, IV and chain price levels are unavailable/)).toBeTruthy();
 expect(screen.getByText(/Captured research, not live entry/)).toBeTruthy();
});
it('keeps legacy capture data readable without invented changes or references',()=>{
 card({...s,evidence:undefined});
 expect(screen.getByText('Previous decision observation unavailable.')).toBeTruthy();
 expect(screen.queryByText('+0.50')).toBeNull();
});
