import React from 'react';
import {render,screen,cleanup,waitFor,within} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {PcrPane} from './PcrPane';
import {PCR_INDICES, type PcrDeskPayload, type PcrIndex} from '../../lib/pcr/types';
import {DEFAULT_PREFS, savePrefs} from './pcrWidgets';
import {fetchPcrDesk,normalizePcrPayload} from '../../lib/pcr/fetchPcr';
const quotes=vi.hoisted(()=>({data:{} as Record<string,unknown>}));
vi.mock('../../lib/pcr/fetchPcr',async()=>({...await vi.importActual('../../lib/pcr/fetchPcr'),fetchPcrDesk:vi.fn()}));
vi.mock('../../hooks/useKite',()=>({useKiteQuote:()=>quotes}));
afterEach(()=>{cleanup();vi.useRealTimers();vi.clearAllMocks();localStorage.clear();quotes.data={};});
const data=(over:Partial<PcrDeskPayload>):PcrDeskPayload=>({asOf:'2026-10-23T15:30:00+05:30',source:'snapshot',marketOpen:false,series:{} as PcrDeskPayload['series'],...over});
it.each([
 ['snapshot',data({}),/Historical PCR.*2026-10-23.*not current/],
 ['closed feed',data({source:'live'}),/Market closed.*2026-10-23/],
 ['old live feed',data({source:'live',marketOpen:true}),/Historical PCR.*2026-10-23.*not current/],
] as const)('keeps %s provenance in the footer information feed without a Historical button',async(_name,payload,expected)=>{
 vi.useFakeTimers({toFake:['Date']});vi.setSystemTime(new Date('2026-10-24T02:00:00+05:30'));
 const statuses:string[]=[];
 const listener=(event:Event)=>{const status=(event as CustomEvent<{status?:string}|null>).detail?.status;if(status)statuses.push(status);};
 window.addEventListener('sterling-pcr-information',listener);
 try{
   vi.mocked(fetchPcrDesk).mockResolvedValue(payload);
   render(<PcrPane/>);
   await waitFor(()=>expect(statuses.some(status=>expected.test(status))).toBe(true));
   expect(screen.queryByRole('button',{name:/PCR data status:/})).toBeNull();
   expect(screen.queryByRole('button',{name:'PCR data information'})).toBeNull();
   expect(screen.queryByText('Historical', {selector:'button'})).toBeNull();
 }finally{window.removeEventListener('sterling-pcr-information',listener);}
});

it('keeps historical PCR spot and change tied to their recorded session',async()=>{
 vi.useFakeTimers({toFake:['Date']});vi.setSystemTime(new Date('2026-10-24T02:00:00+05:30'));
 quotes.data={'NSE:NIFTY 50':{last_price:28000,ohlc:{close:27000}}};
 vi.mocked(fetchPcrDesk).mockResolvedValue(data({series:normalizePcrPayload({series:{NIFTY:{id:'NIFTY',expiry:'2026-10-27',livePcr:0.74,spot:{ltp:22600,changePer:-0.39,maxPain:null,vix:null,timestamp:'2026-10-23T15:30:00+05:30'},marks:[{hhmm:'15:30',pcr:0.74,volumePcr:0.74,changeOiPcr:0,indexClose:22600}],latest:null}}})!.series}));
 render(<PcrPane/>);
 await waitFor(()=>expect(screen.getByText(/22,600/)).toBeInTheDocument());
 expect(screen.queryByRole('button',{name:/PCR data status:/})).toBeNull();
 expect(screen.queryByText(/28,000/)).not.toBeInTheDocument();
 expect(screen.getByText(/22,600/)).toBeInTheDocument();
});

it('still uses live quotes for the current active PCR session',async()=>{
 vi.useFakeTimers({toFake:['Date']});vi.setSystemTime(new Date('2026-10-23T15:00:00+05:30'));
 quotes.data={'NSE:NIFTY 50':{last_price:28000,ohlc:{close:27000}}};
 vi.mocked(fetchPcrDesk).mockResolvedValue(data({asOf:'2026-10-23T14:59:00+05:30',source:'live',marketOpen:true,series:normalizePcrPayload({series:{NIFTY:{id:'NIFTY',expiry:'2026-10-27',livePcr:0.74,spot:{ltp:22600,changePer:-0.39,maxPain:null,vix:null,timestamp:'2026-10-23T14:59:00+05:30'},marks:[],latest:null}}})!.series}));
 render(<PcrPane/>);
 await waitFor(()=>expect(screen.getByText(/28,000/)).toBeInTheDocument());
 expect(screen.queryByRole('button',{name:/PCR data status:/})).toBeNull();
 expect(screen.getByText(/28,000/)).toBeInTheDocument();
 expect(screen.queryByText(/22,600/)).not.toBeInTheDocument();
});

it('keeps feed failure in the shared footer information feed without a Historical button',async()=>{
 vi.mocked(fetchPcrDesk).mockRejectedValue(new Error('feed unavailable'));
 render(<PcrPane/>);
 const statuses:string[]=[];
 const listener=(event:Event)=>{const status=(event as CustomEvent<{status?:string}|null>).detail?.status;if(status)statuses.push(status);};
 window.addEventListener('sterling-pcr-information',listener);
 try{
   await waitFor(()=>expect(statuses.some(status=>status.includes('PCR unavailable'))).toBe(true));
   expect(screen.queryByRole('button',{name:/PCR data status:/})).toBeNull();
 }finally{window.removeEventListener('sterling-pcr-information',listener);}
});

it('shows the forming boundary and actual print time in the tile, heat and tape',async()=>{
 vi.useFakeTimers({toFake:['Date']});vi.setSystemTime(new Date('2026-10-26T12:05:00+05:30'));
 const mark=(hhmm:string,pcr:number)=>({hhmm,pcr,volumePcr:1,changeOiPcr:0,indexClose:22600});
 vi.mocked(fetchPcrDesk).mockResolvedValue(data({asOf:'2026-10-26T12:05:00+05:30',source:'live',marketOpen:true,series:normalizePcrPayload({series:{NIFTY:{id:'NIFTY',expiry:'2026-10-27',livePcr:0.9,spot:{ltp:22600,changePer:0,maxPain:null,vix:null,timestamp:'2026-10-26T12:05:00+05:30'},marks:[mark('12:00',0.8)],latest:mark('12:05',0.9)}}})!.series}));
 const {container}=render(<PcrPane/>);
 const label='Forming until 12:15 · observed 12:05';
 await waitFor(()=>expect(container.querySelector('.kp-tile')).toHaveTextContent(label));
 expect(container.querySelector('.kp-heat-row[data-live="true"]')).toHaveTextContent(label);
 expect(container.querySelector('.kp-tape-row[data-live="true"]')).toHaveTextContent(label);
});


it.each([
 ['one', ['NIFTY'] as PcrIndex[]],
 ['two', ['NIFTY', 'SENSEX'] as PcrIndex[]],
 ['three', ['NIFTY', 'BANKNIFTY', 'SENSEX'] as PcrIndex[]],
 ['five', PCR_INDICES.map((u) => u.id)],
])('renders %s selected index columns using the current PCR time grid', async (_label, selected) => {
 vi.useFakeTimers({toFake:['Date']});
 vi.setSystemTime(new Date('2026-10-24T02:00:00+05:30'));
 savePrefs({...DEFAULT_PREFS,
   layout:'table',
   indices:selected,
   sections:{...DEFAULT_PREFS.sections,book:false,tape:false,legend:false,read:false,heat:true}
 });
 const seriesInput=Object.fromEntries(PCR_INDICES.map((u,i)=>[u.id,{
   id:u.id,expiry:'2026-10-27',livePcr:1.1+i*.1,
   spot:{ltp:22600,changePer:0,maxPain:null,vix:null,timestamp:'2026-10-23T15:30:00+05:30'},
   marks:[{hhmm:'09:15',pcr:1.1+i*.1,volumePcr:1,changeOiPcr:0,indexClose:22600}],
   latest:null
 }]));
 vi.mocked(fetchPcrDesk).mockResolvedValue(data({series:normalizePcrPayload({series:seriesInput})!.series}));
 render(<PcrPane/>);
 const region=await screen.findByRole('region',{name:'PCR time grid'});
 expect(region).toHaveAttribute('data-columns',String(selected.length));
 const grid=within(region).getByRole('table',{name:'15-minute PCR readings'});
 expect(within(grid).getAllByRole('columnheader').map(h=>h.textContent?.trim()))
   .toEqual(['Time',...PCR_INDICES.filter(u=>selected.includes(u.id)).map(u=>u.label)]);
 expect(within(grid).getAllByRole('rowheader').length).toBeGreaterThan(0);
 const firstRow=within(grid).getAllByRole('row')[1];
 expect(within(firstRow).getAllByRole('cell')).toHaveLength(selected.length);
});

