import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {PcrCardPlanning} from './PcrCompactSignalCard';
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
it('renders the approved compact header and all seven intelligence sections after one expansion',()=>{
 render(<SignalCard card={card} now={now}/>);
 const header=screen.getByTitle(card.expiry);
 const details=header.closest('details')!;
 expect(details.open).toBe(false);
 expect(screen.getByText('Current research')).toBeTruthy();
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
 expect(screen.getByText('Historical')).toBeTruthy();
 expect(screen.queryByText('Current research')).toBeNull();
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

it('reproduces the handover scales and signed position arithmetic',()=>{
 const {container}=render(<SignalCard card={card} now={now}/>);
 (container.querySelector('details') as HTMLDetailsElement).open=true;
 const left=(selector:string)=>parseFloat((container.querySelector(selector) as HTMLElement).style.left);
 expect(left('[data-entry=true]')).toBeCloseTo(50);
 expect(left('[data-observed=true]')).toBeCloseTo(65);
 expect(left('.pcr-intel-section[aria-label="Key Price Levels"] .pcr-intel-marker')).toBeCloseTo(42);
 const bars=container.querySelectorAll('.pcr-intel-fresh-row i');
 expect(parseFloat((bars[0] as HTMLElement).style.width)).toBeCloseTo(30.1587,3);
 expect((bars[1] as HTMLElement).style.width).toBe('100%');
 expect(bars[1].getAttribute('data-tone')).toBe('down');
 expect(section('Fresh Positions').getByText('−4,200')).toBeTruthy();
 expect(section('Fresh Positions').getByText('+8,000')).toBeTruthy();
 expect(section('Positioning Balance').getByText('CE 47.2%')).toBeTruthy();
 expect(section('Positioning Balance').getByText('52.8% PE')).toBeTruthy();
 expect(section('Key Price Levels').getByText('Nearest reference: 1,400 · 1.6 pts above.')).toBeTruthy();
 expect(within(container.querySelector('summary')!).getByText('+0.60')).toBeTruthy();
 expect(section('Market Intelligence').getByText('+0.59')).toBeTruthy();
});
it('keeps tiny nonzero header changes signed instead of rounding into zero',()=>{
 const {container}=render(<SignalCard card={{...card,ltp:card.entry_reference+.001}} now={now}/>);
 expect(within(container.querySelector('summary')!).getByText('+<0.01')).toBeTruthy();
});

it('omits invalid conditional scales and never invents an overnight stop',()=>{
 const {container,rerender}=render(<PcrCardPlanning stop={25} entry={24.5} target={26.5} observed={25.1}/>);
 expect(container.querySelector('.pcr-planning-track')).toBeNull();
 rerender(<PcrCardPlanning stop={22.5} entry={24.5} target={26.5} observed={30}/>);
 expect((container.querySelector('[data-observed]') as HTMLElement).style.left).toBe('100%');
 rerender(<SignalCard card={{...card,mode:'btst'}} now={now}/>);
 expect(container.querySelector('.pcr-planning-track')).toBeNull();
});
it('renders zero denominators, no fresh positions and equally near ties without directional claims',()=>{
 const zero={...e,oi:0,oi_change:0,totals:{call:0,put:0},prior_totals:{call:0,put:0},additions:{call:0,put:0},reductions:{call:0,put:0},call_walls:[1410],put_walls:[1390],max_pain:[]};
 render(<PcrSignalIntelligence card={{...card,spot:1400,intelligence:zero}}/>);
 expect(section('Positioning Balance').getByText('Call OI is zero; PCR is unavailable.')).toBeTruthy();
 expect(section('Key Price Levels').getByText('Equally near references: 1,390, 1,410 · 10 pts away.')).toBeTruthy();
 expect(section('Price & Open Interest').getByText('ND')).toBeTruthy();
 expect(section('Fresh Positions').getByText('Both sides recorded equal net OI changes.')).toBeTruthy();
});

it('keeps the event warning visible on compact current and saved BTST cards',()=>{
 const c:Card={...card,mode:'btst',underlying:'NIFTY',overnight_coverage:'partial'};
 const {rerender}=render(<SignalCard card={c} now={now}/>);
 expect(screen.getByText('NIFTY 1400 CE')).toBeTruthy();
 expect(screen.getByText('Overnight events unverified')).toBeTruthy();
 expect(screen.getByText('Target').textContent).toBe('Target ₹26.50');
 rerender(<SignalCard card={c} now={now} historical/>);
 expect(screen.getByText(/Saved research/)).toBeTruthy();
 expect(screen.getByText('Overnight events unverified')).toBeTruthy();
});

import {PcrDecisionRow} from './PcrSignalRow';
it.each([['continuation','Intraday'],['directional','Expiry'],['dual','Dual · Combined']])('shows clear live and saved levels for %s',(mode,label)=>{
 const c:Card={...card,mode,side:mode==='dual'?'dual':'call'};
 const {rerender,container}=render(<PcrDecisionRow card={c} current/>);
 expect(container.textContent).toContain('Current research · '+label);
 expect(container.textContent).toContain(mode==='dual'?'CE + PE':'1400 CE');
 expect(container.textContent).toContain('Entry ₹24.50');
 expect(container.textContent).toContain('SL ₹22.50');
 expect(container.textContent).toContain('Target ₹26.50');
 rerender(<PcrDecisionRow card={c}/>);
 expect(container.textContent).toContain('Saved research');
 expect(container.textContent).not.toContain('Current research');
});

import {PcrLevels,exitHit} from './PcrLevels';
it('shows frozen dynamic levels over fixed planning references and distinguishes historical LTP',()=>{
 const c={...card,dynamic_levels:{stop_reference:23.5,target_reference:26.5}};
 const {container}=render(<PcrDecisionRow card={c}/>);
 expect(container.textContent).toContain('Signal LTP ₹25.10');
 expect(container.textContent).toContain('SL ₹23.50');
 expect(container.textContent).not.toContain('SL hit');
});
it('requires an observed exit and preserves its status after a price reversal',()=>{
 expect(exitHit({status:'incomplete',reason:'observed_stop',exit_ms:null})).toBeUndefined();
 const hit=exitHit({status:'completed',reason:'observed_net_target',exit_ms:now});
 render(<PcrLevels entry={10} stop={8} target={14} ltp={7} hit={hit}/>);
 expect(screen.getByText('Target hit')).toBeTruthy();
 expect(screen.queryByText('SL hit')).toBeNull();
});

import {observedPremium} from './PcrLiveLevels';
it('requires fresh synchronized post-signal legs for a combined price',()=>{
 const t=Date.parse('2026-12-31T10:00:00+05:30');
 const quotes={a:{last_price:10,timestamp:'2026-12-31 10:00:00'},b:{last_price:15,timestamp:'2026-12-31 10:00:01'}};
 expect(observedPremium(quotes,['a','b'],t-500,t+2000)).toBe(25);
 expect(observedPremium(quotes,['a','b'],t,t+2000)).toBeUndefined();
 expect(observedPremium(quotes,['a','b'],t-500,t+31000)).toBeUndefined();
 expect(observedPremium(quotes,['a','missing'],t-500,t+2000)).toBeUndefined();
});
