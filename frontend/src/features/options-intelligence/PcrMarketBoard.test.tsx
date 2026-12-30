import {act,cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,it,expect,vi} from 'vitest';
import {PcrMarketBoard} from './PcrMarketBoard';
const post=vi.hoisted(()=>vi.fn());
vi.mock('../../utils/api',()=>({api:{post}}));
afterEach(()=>{cleanup();vi.useRealTimers();post.mockReset();});
function batch(cycle:number){
 const time=Date.now();
 return {account_id:'a',cycle,monitor_id:'a'.repeat(32),universe_id:'b'.repeat(64),evaluated_ms:time,
  excluded:[],qualified:false,live_entry_authorized:false,retention:'transient_memory_only',
  rows:['index','stock'].map((instrument_class,i)=>{
    const scope={underlying:i?'XYZ':'INDEX',exchange:'NFO',expiry:'2027-01-05',mode:'continuation'};
    return {...scope,instrument_class,state:cycle===3?'candidate':'collecting',reason:null,evaluated_ms:time,
     card:cycle<3?null:{...scope,side:i?'put':'call',symbol:i?'XYZPE':'INDEXCE',spot:100,strike:100,entry_reference:10,
      max_entry:11,quantity:50,quote_ms:time,signal_ms:time,ltp:10,full_loss_reference:600}};
  })};
}
function view(configured=true){
 return <PcrMarketBoard account="a" venues={['NFO']} open configured={configured} occupied={false}
   now={Date.now()} renderCard={(c,expired)=>c.symbol+(expired?' expired':' fresh')} onRunning={()=>{}}/>;
}
it('requires a grant and does not start reads when opened',()=>{
 render(view(false));
 expect((screen.getByText('Scan indices & stocks') as HTMLButtonElement).disabled).toBe(true);
 expect(post).not.toHaveBeenCalled();
});
it('groups both sides after three samples, labels expired cards and stops',async()=>{
 vi.useFakeTimers();let cycle=0;
 post.mockImplementation(async()=>batch(++cycle));
 const ui=render(view());
 await act(async()=>{fireEvent.click(screen.getByText('Scan indices & stocks'));});
 expect(post.mock.calls[0][1]).toEqual({account_id:'a',exchanges:['NFO'],monitor_id:null});
 await act(async()=>{await vi.advanceTimersByTimeAsync(70000);});
 ui.rerender(view());
 expect(within(screen.getByLabelText('Indices research signals')).getByText('INDEXCE fresh')).toBeTruthy();
 expect(within(screen.getByLabelText('Stocks research signals')).getByText('XYZPE fresh')).toBeTruthy();
 await act(async()=>{await vi.advanceTimersByTimeAsync(40000);});
 ui.rerender(view());
 expect(screen.getByText('INDEXCE expired')).toBeTruthy();
 expect(cycle).toBe(3);
});
it('rejects a changed account',async()=>{
 post.mockResolvedValue({...batch(1),account_id:'other'});
 render(view());
 fireEvent.click(screen.getByText('Scan indices & stocks'));
 await screen.findByText(/could not be verified/);
 expect(post).toHaveBeenCalledTimes(1);
});
