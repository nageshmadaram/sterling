import {act,cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {DEFAULT_KITE_EXCHANGES,writeKiteExchanges} from '../../utils/kiteExchanges';
const state=vi.hoisted(()=>({account:'broker-a',connected:true,get:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{get:state.get}}));
vi.mock('../../hooks/useKite',()=>({useKiteQuote:()=>({data:{}}),useKiteStatus:()=>({data:{account_id:state.account,connected:state.connected}})}));
vi.mock('../../store/useViewStore',()=>({useView:()=> 'live'}));
import {OptionsIntelligencePane} from './OptionsIntelligencePane';
let client:QueryClient;
beforeEach(()=>{
 state.account='broker-a';state.connected=true;client=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}});
 state.get.mockReset();state.get.mockImplementation(async(path:string)=>{
  if(path.includes('/signal-status?'))return {account_id:state.account,market:'closed',connected:true,scanner_configured:false,live_entry_authorized:false};
  if(path.includes('/automatic-scan?'))return {account_id:state.account,job:null};
  if(path.includes('/opportunities/history?')){const until=Date.now();return {account_id:state.account,rows:[],truncated:false,coverage:'saved_historical_results_only',qualified_count:0,history_days:7,from_ms:until-7*86400000,until_ms:until,strategy:new URLSearchParams(path.split('?')[1]).get('strategy'),matching_count:0,next_cursor:null,connected_strategies:['Intraday','Scalp','BTST','Expiry','Dual'],market_wide:false};}
  throw Error('No current observation');
 });
});
afterEach(()=>{cleanup();client.clear();writeKiteExchanges(DEFAULT_KITE_EXCHANGES);});
const mount=()=>render(<QueryClientProvider client={client}><OptionsIntelligencePane/></QueryClientProvider>);
it('opens only compact PCR signals, with no legacy futures presentation',async()=>{
 mount();await screen.findByText('Market closed. No fresh signals.');
 expect(screen.getByRole('navigation',{name:'PCR signal horizons'})).toBeTruthy();
 for(const label of ['All F&O','Futures Flow','Options Intelligence','Opportunity radar'])expect(screen.queryByText(label)).toBeNull();
 expect(state.get.mock.calls.every(([path])=>path.includes('/signal-status?')||path.includes('/automatic-scan?')||path.includes('/opportunities/history?'))).toBe(true);
});
it('analysis contains only compact positioning, data coverage and replay tools',async()=>{
 mount();fireEvent.click(screen.getByRole('button',{name:'Analysis'}));
 expect(screen.getByRole('region',{name:'Extended PCR analysis'})).toBeTruthy();
 for(const label of ['All F&O','Futures Flow','Options Intelligence','Opportunity radar'])expect(screen.queryByText(label)).toBeNull();
 expect(screen.getByRole('button',{name:'Replay / Studies'})).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Replay / Studies'}));
 fireEvent.click(screen.getByRole('button',{name:'Frozen research studies'}));
 expect(screen.getByLabelText('Require registration before the test period')).toBeTruthy();
});
it('fetches latest option data only on request and reports missing observations honestly',async()=>{
 mount();fireEvent.click(screen.getByRole('button',{name:'Analysis'}));
 expect(state.get.mock.calls.every(([path])=>!path.includes('/research-option-chain?'))).toBe(true);
 fireEvent.click(screen.getByRole('button',{name:'Fetch latest Kite data'}));
 await screen.findByRole('alert');expect(state.get.mock.calls.some(([path])=>path.includes('/research-option-chain?'))).toBe(true);
});
it('resets the analysis selection on account change or disconnect',async()=>{
 const view=mount();fireEvent.click(screen.getByRole('button',{name:'Analysis'}));
 fireEvent.change(screen.getByLabelText('PCR analysis underlying'),{target:{value:'AXISBANK'}});
 state.account='broker-b';view.rerender(<QueryClientProvider client={client}><OptionsIntelligencePane/></QueryClientProvider>);
 expect(screen.queryByLabelText('PCR analysis underlying')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Analysis'}));expect(screen.getByLabelText('PCR analysis underlying')).toHaveValue('NIFTY 50');
 state.connected=false;view.rerender(<QueryClientProvider client={client}><OptionsIntelligencePane/></QueryClientProvider>);
 expect(screen.queryByLabelText('PCR analysis underlying')).toBeNull();expect(screen.getByRole('status')).toHaveTextContent('Connect an authorized');
});
it('disabled exchanges cannot trigger a quote fetch',()=>{
 mount();fireEvent.click(screen.getByRole('button',{name:'Analysis'}));
 act(()=>writeKiteExchanges(['NSE']));expect(screen.getByRole('button',{name:'Fetch latest Kite data'})).toBeDisabled();
});
it('rejects a fresh-looking chain from the wrong venue',async()=>{
 const original=state.get.getMockImplementation()!;
 state.get.mockImplementation(async(path:string)=>path.includes('/research-option-chain?')?{account_id:'broker-a',research_adapter_version:1,option_exchange:'BFO',oldest_quote_timestamp_ms:Date.now(),expiries:[],chain:{}}:original(path));
 mount();fireEvent.click(screen.getByRole('button',{name:'Analysis'}));fireEvent.click(screen.getByRole('button',{name:'Fetch latest Kite data'}));
 await screen.findByText(/Kite returned no admitted current observation/);
 expect(screen.queryByText(/Oldest quote/)).toBeNull();
});
it('universe discovery reads only enabled account-bound masters',async()=>{
 writeKiteExchanges(['NSE','NFO']);mount();fireEvent.click(screen.getByRole('button',{name:'Analysis'}));
 fireEvent.click(screen.getByText('Kite instrument coverage'));fireEvent.click(screen.getByRole('button',{name:'Refresh Kite universe'}));
 await waitFor(()=>expect(state.get.mock.calls.some(([path])=>path.includes('/research-futures?'))).toBe(true));
 const requests=state.get.mock.calls.filter(([path])=>path.includes('/research-futures?'));
 expect(requests).toHaveLength(1);expect(requests[0][0]).toContain('account_id=broker-a');expect(requests[0][0]).toContain('exchange=NFO');
});

function saved(day:string,account=state.account){
 const signal={id:1,exchange:'NFO',strike:100,expiry:'2027-01-28',entry_reference:5,max_entry:6,
  signal_ms:Date.parse(day+'T10:30:00+05:30'),side:'call'};
 return {account_id:account,day,provider:'kite',qualified:false,live_entry_authorized:false,page_size:40,
  index:{rows:[{...signal,underlying:'NIFTY',symbol:'NIFTY100CE'}],total:1,page:0},
  stock:{rows:[{...signal,id:2,underlying:'XYZ',symbol:'XYZ100CE'}],total:1,page:0}};
}
it('places the day’s index and stock signals above the closed board and loads older IST days',async()=>{
 state.get.mockImplementation(async(path:string)=>{
  if(path.includes('/signal-status?'))return {account_id:state.account,market:'closed',connected:true,board_history:true,board_configured:true,board_auto:true,scanner_configured:true,live_entry_authorized:false};
  if(path.includes('/board-history?'))return saved(new URLSearchParams(path.split('?')[1]).get('day')!);
  if(path.includes('/automatic-scan?'))return {account_id:state.account,job:null};
  throw Error('No other history');
 });
 mount();
 await screen.findByText('NIFTY 100 CE');
 expect(screen.getByText('XYZ 100 CE')).toBeTruthy();
 expect(screen.getAllByText('10:30:00')).toHaveLength(2);
 fireEvent.change(screen.getByLabelText('Signal date in India'),{target:{value:'2026-11-13'}});
 await screen.findByText('NIFTY 100 CE');
 expect(state.get.mock.calls.some(([url])=>url.includes('day=2026-11-13'))).toBe(true);
 expect(state.get.mock.calls.every(([url])=>!url.includes('/market-schedule'))).toBe(true);
});
it('allows history while the broker is disconnected and rejects foreign data',async()=>{
 state.connected=false;
 state.get.mockImplementation(async(path:string)=>saved(new URLSearchParams(path.split('?')[1]).get('day')!));
 mount();
 await screen.findByText('NIFTY 100 CE');
 state.get.mockImplementation(async(path:string)=>saved(new URLSearchParams(path.split('?')[1]).get('day')!,'someone-else'));
 fireEvent.change(screen.getByLabelText('Search saved signals'),{target:{value:'ABC'}});
 await screen.findByText(/Unable to load saved signals/);
 expect(screen.queryByText('NIFTY 100 CE')).toBeNull();
});

it('loads the preceding saved session automatically across empty days',async()=>{
 state.get.mockImplementation(async(path:string)=>{
  if(path.includes('/signal-status?'))return {account_id:state.account,market:'closed',connected:true,board_history:true,board_configured:true,board_auto:true,scanner_configured:true,live_entry_authorized:false};
  if(path.includes('/board-history?')){
   const day=new URLSearchParams(path.split('?')[1]).get('day')!;
   return day==='2025-12-24'?saved(day):{...saved(day),previous_day:'2025-12-24'};
  }
  if(path.includes('/automatic-scan?'))return {account_id:state.account,job:null};
  throw Error('No other history');
 });
 mount();
 await screen.findByText('2025-12-24 · Research');
 await waitFor(()=>expect(screen.getAllByText('NIFTY 100 CE')).toHaveLength(2));
 expect(screen.getAllByText('XYZ 100 CE')).toHaveLength(2);
});
