import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {SignalCard} from './PcrSignalWorkspace';
import {readIntelligence,PcrSignalIntelligence,type Intelligence} from './PcrSignalIntelligence';
import type {Card} from './PcrAutomaticScan';
afterEach(cleanup);
const now=1794889800000;
const e:Intelligence={version:'pcr-card-intelligence-v1',qualified:false,scope:{underlying:'AXISBANK',exchange:'NFO',expiry:'2026-11-26',symbol:'AXISBANKTESTCE',strike:1400,side:'call'},source_ms:now-500,prior_ms:now-35500,strike_count:3,
 premium_change:.59,oi:10520,oi_change:520,spot_change:2.8,additions:{call:8000,put:14400},reductions:{call:4200,put:1800},
 totals:{call:123000,put:137760},prior_totals:{call:119200,put:125160},atm_strike:1400,
 call_iv:21.2,put_iv:22.4,call_iv_change:.4,put_iv_change:.8,call_walls:[1410],put_walls:[1390],max_pain:[1400]};
const card:Card={underlying:'AXISBANK',exchange:'NFO',expiry:'2026-11-26',mode:'continuation',side:'call',
 strike:1400,symbol:'AXISBANKTESTCE',spot:1398.4,ltp:25.1,max_entry:26,entry_reference:24.5,quantity:100,
 quote_ms:now-1000,signal_ms:now-500,full_loss_reference:2500,intelligence:e,planning:{version:'pcr-planning-levels-v1',
 target_reference:26.5,stop_reference:22.5,stop_reason:null,round_trip_cost:50,target_rupees:150,stop_rupees:250,
 reference_only:true,actual_fill:false}};
const section=(name:string)=>within(screen.getByRole('region',{name}));
it('renders the approved compact header and all six principles after one expansion',()=>{
 render(<SignalCard card={card} now={now}/>);
 const header=screen.getByText('AXISBANK NOV 1400',{exact:false});
 const details=header.closest('details')!;
 expect(details.open).toBe(false);
 expect(screen.getByText('Research candidate · not a confirmed trade')).toBeTruthy();
 fireEvent.click(details.querySelector('summary')!);
 expect(details.open).toBe(true);
 expect(screen.getByText('26.50')).toBeTruthy();
 expect(screen.getByText('22.50')).toBeTruthy();
 for(const name of ['Price & Open Interest','Fresh Positions','Positioning Balance','Option Volatility','Key Price Levels','Stock Movement'])expect(screen.getByRole('region',{name})).toBeTruthy();
 expect(section('Market Intelligence').getByText('+2.80')).toBeTruthy();
 expect(section('Fresh Positions').getByText('+3,800')).toBeTruthy();
 expect(section('Fresh Positions').getByText('+12,600')).toBeTruthy();
 expect(section('Positioning Balance').getByText('Put OI is 12% higher than Call OI.')).toBeTruthy();
 expect(section('Positioning Balance').getByText('+0.07')).toBeTruthy();
 expect(section('Option Volatility').getByText('ND')).toBeTruthy();
 expect(section('Market Intelligence').queryByText(/volatility/i)).toBeNull();
});
it('does not present previous candidates as fresh even when their timestamp is recent',()=>{
 render(<SignalCard card={card} now={now} historical/>);
 expect(screen.getByText('Expired candidate · not a confirmed trade')).toBeTruthy();
 expect(screen.queryByText('Research candidate · not a confirmed trade')).toBeNull();
});
it('rejects inconsistent totals, chronology and invalid IV without generating fallback numbers',()=>{
 for(const invalid of [{...e,totals:{call:1,put:1}},{...e,source_ms:now+1},{...e,call_iv:501},{...e,scope:{...e.scope,symbol:'OTHER'}},{...e,oi_change:9000}]){
  expect(readIntelligence({...card,intelligence:invalid})).toBeNull();
 }
 render(<PcrSignalIntelligence card={{...card,intelligence:undefined}}/>);
 expect(screen.getAllByText('Observation data unavailable.')).toHaveLength(7);
 expect(screen.getAllByText('ND')).toHaveLength(7);
});
it('preserves PE direction, ties, and missing IV',()=>{
 const evidence={...e,scope:{...e.scope,side:'put' as const},spot_change:-2.8,call_iv:null,call_iv_change:null,put_walls:[1380,1390]};
 render(<PcrSignalIntelligence card={{...card,side:'put',intelligence:evidence}}/>);
 expect(section('Market Intelligence').getByText('PE')).toBeTruthy();
 expect(section('Stock Movement').getByText('PE')).toBeTruthy();
 expect(section('Key Price Levels').getByText('1,380, 1,390')).toBeTruthy();
 expect(section('Option Volatility').getByText('Reported ATM volatility change unavailable.')).toBeTruthy();
});

it('keeps a dual pair neutral and identifies the combined premium',()=>{
 const pair:Card={...card,side:'dual',mode:'dual',symbol:'CE + PE',ltp:45,
  intelligence:{...e,scope:{...e.scope,side:'dual',symbol:'CE + PE'},oi:22000,oi_change:1200}};
 render(<PcrSignalIntelligence card={pair}/>);
 expect(section('Market Intelligence').getByText('ND')).toBeTruthy();
 expect(section('Market Intelligence').getByText('Pair Premium')).toBeTruthy();
 expect(section('Price & Open Interest').getByText('Pair OI')).toBeTruthy();
});
