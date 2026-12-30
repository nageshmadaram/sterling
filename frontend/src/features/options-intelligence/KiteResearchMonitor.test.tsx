import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {afterEach,expect,it,vi} from 'vitest';
import {KiteResearchMonitor} from './KiteResearchMonitor';

const api=vi.hoisted(()=>({post:vi.fn(),get:vi.fn()}));
vi.mock('../../utils/api',()=>({api}));
vi.mock('../../hooks/useKiteExchanges',()=>({useKiteExchanges:()=>['NFO']}));
const expiry='2030-01-31';
const data={account_id:'a',research_adapter_version:1,option_exchange:'NFO',expiries:[{date:expiry}],chain:{[expiry]:[{call:{},put:{}}]}};
function mount(market:'open'|'closed'='open'){
 const client=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}});
 render(<QueryClientProvider client={client}><KiteResearchMonitor account="a" market={market} occupied={false}/></QueryClientProvider>);
 expect(api.get).not.toHaveBeenCalled();
 fireEvent.change(screen.getByLabelText('Underlying'),{target:{value:'xyz'}});
 fireEvent.click(screen.getByText('Find expiries'));
}
afterEach(()=>{cleanup();vi.useRealTimers();vi.resetAllMocks();});
it('shows expiries but never starts a closed-session scan',async()=>{
 api.get.mockResolvedValue(data);mount('closed');
 await screen.findByLabelText('Option expiry');
 expect(screen.queryByText('Start bounded research monitor')).toBeNull();
 expect(api.post).not.toHaveBeenCalled();
});
it('rejects mismatched broker accounts',async()=>{
 api.get.mockResolvedValue({...data,account_id:'b'});mount();
 await screen.findByRole('alert');
 expect(screen.queryByLabelText('Option expiry')).toBeNull();
});
it('collects three manual observations, renders a CE and expires the live card',async()=>{
 api.get.mockResolvedValue(data);mount();
 fireEvent.click(await screen.findByText('Fill example continuation settings'));
 vi.useFakeTimers();
 let n=0;
 api.post.mockImplementation(async(path:string)=>{
  if(path.endsWith('stop'))return {};
  const t=Date.now();n++;
  const card={underlying:'XYZ',exchange:'NFO',expiry,strike:100,side:'call',symbol:'XYZCE',signal_ms:t,quote_ms:t,
    spot:101,ltp:10,bid:9,ask:10,entry_reference:10,max_entry:11,quantity:50,debit:500,full_loss_reference:600,
    mode:'continuation',forward_method:'parity',forward_proxy:101,forward_low:100,forward_high:102};
  return {account_id:'a',underlying:'XYZ',exchange:'NFO',expiry,monitor_id:'a'.repeat(32),remaining:6-n,
   evaluated_ms:t,observations:n,qualified:false,live_entry_authorized:false,market_wide:false,
   provider_capacity_verified:false,retention:'transient_memory_only',performance_verified:false,
   result:n<3?{status:'wait',reason:'Collecting',card:null}:{status:'candidate',reason:null,card,
   decision:{version:'pcr-continuation-ablation-v1',baseline_candidate:true,checks:{net_additions:true}}}};
 });
 await act(async()=>{fireEvent.click(screen.getByText('Start bounded research monitor'));});
 expect(api.post.mock.calls[0][1]).toMatchObject({account_id:'a',underlying:'XYZ',forward_method:'parity',expiry,monitor_id:null});
 await act(async()=>{await vi.advanceTimersByTimeAsync(70000);});
 expect(n).toBe(3);
 expect(screen.getByText('100 CE')).toBeTruthy();
 expect(screen.getByLabelText('Continuation checks')).toBeTruthy();
 await act(async()=>{await vi.advanceTimersByTimeAsync(31000);});
 expect(screen.queryByText('100 CE')).toBeNull();
 expect(screen.getByText(/XYZCE/)).toBeTruthy();
 fireEvent.click(screen.getByText('Stop monitor'));
 await act(async()=>{await vi.advanceTimersByTimeAsync(35000);});
 expect(n).toBe(3);
});
