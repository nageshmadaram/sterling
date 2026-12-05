import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {PcrForegroundScan,validForeground} from './PcrForegroundScan';

const {post}=vi.hoisted(()=>({post:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{post}}));
const scope={account:'a',underlying:'NIFTY',venue:'NFO'} as const;
const expiry='2026-12-31',id='a'.repeat(32);
const values:Record<string,string>={
 'Assumed expiry cutoff (IST)':'2026-12-31T15:30','Lots per leg':'1',
 'Additional round-trip cost (₹)':'10','Net target (₹)':'50','Full-debit loss budget (₹)':'2000',
 'Maximum combined spread (points)':'2','Assumed annual rate (decimal)':'0','Maximum source-time skew (ms)':'2000',
 'Upward forward shock (bps)':'100','Downward forward shock (bps)':'-100','IV shock (percentage points)':'0',
 'Minimum spot move (bps)':'10','Minimum OI imbalance':'.1','Scenario horizon (seconds)':'60',
};
function wait(now=Date.now()){
 return {account_id:'a',underlying:'NIFTY',exchange:'NFO',expiry,monitor_id:id,remaining:5,observations:1,
 evaluated_ms:now,qualified:false as const,live_entry_authorized:false as const,market_wide:false as const,
 provider_capacity_verified:false as const,retention:'transient_memory_only' as const,performance_verified:false as const,
 result:{status:'wait' as const,reason:'Collecting three fresh observations',card:null,decision:null}};
}
beforeEach(()=>{post.mockReset();});
afterEach(cleanup);
it('requires explicit rules and stops the bounded monitor without another acquisition',async()=>{
 post.mockImplementation(async(url)=>url.endsWith('/foreground-scan')?wait():{stopped:true});
 render(<PcrForegroundScan scope={scope} expiry={expiry}/>);
 const start=screen.getByRole('button',{name:'Start bounded research monitor'}) as HTMLButtonElement;
 expect(start.disabled).toBe(true);
 for(const [label,value] of Object.entries(values))fireEvent.change(screen.getByLabelText(label),{target:{value}});
 expect(start.disabled).toBe(false);
 fireEvent.click(start);
 await screen.findByText(/Collecting three fresh observations/);
 expect(post.mock.calls[0][1]).toMatchObject({account_id:'a',underlying:'NIFTY',monitor_id:null,scenario_seconds:60});
 fireEvent.click(screen.getByRole('button',{name:'Stop monitor'}));
 expect(post.mock.calls[1][0]).toContain('/foreground-stop');
 expect(post.mock.calls[1][1]).toEqual({account_id:'a',monitor_id:id});
 expect(screen.queryByText(/Collecting three fresh observations/)).toBeNull();
});
it('rejects stale or cross-account results',()=>{
 const now=Date.now(),x=wait(now);
 expect(validForeground(x,scope,expiry,null,now)).toBe(true);
 expect(validForeground(x,scope,expiry,null,now+31000)).toBe(false);
 expect(validForeground({...x,account_id:'b'},scope,expiry,null,now)).toBe(false);
 expect(validForeground(x,scope,expiry,'b'.repeat(32),now)).toBe(false);
});


it('enrolls a distinct stock or index scope without reusing the primary expiry implicitly',async()=>{
 post.mockImplementation(async(url)=>url.endsWith('/foreground-scan')?{...wait(),enrolled_scopes:2,cycle:1}:{stopped:true});
 render(<PcrForegroundScan scope={scope} expiry={expiry}/>);
 const start=screen.getByRole('button',{name:'Start bounded research monitor'}) as HTMLButtonElement;
 for(const [label,value] of Object.entries(values))fireEvent.change(screen.getByLabelText(label),{target:{value}});
 fireEvent.change(screen.getByLabelText('Second underlying (optional)'),{target:{value:'AXISBANK'}});
 expect(start.disabled).toBe(true);
 fireEvent.change(screen.getByLabelText('Second assumed expiry cutoff (IST)'),{target:{value:'2026-12-31T15:30'}});
 expect(start.disabled).toBe(false);
 fireEvent.click(start);
 await screen.findByText(/Collecting three fresh observations/);
 expect(post.mock.calls[0][1]).toMatchObject({account_id:'a',secondary:{underlying:'AXISBANK',exchange:'NFO',expiry:'2026-12-31',expiry_ms:Date.parse('2026-12-31T15:30:00+05:30')}});
 fireEvent.click(screen.getByRole('button',{name:'Stop monitor'}));
 expect(post.mock.calls[1][1]).toEqual({account_id:'a',monitor_id:id});
});


it('requires explicit contextual thresholds and verifies the returned hypothesis',async()=>{
 post.mockImplementation(async(url)=>url.endsWith('/foreground-scan')?{...wait(),account_id:'a',underlying:'AXISBANK',mode:'breakout'}:{stopped:true});
 render(<PcrForegroundScan scope={{...scope,underlying:'AXISBANK'}} expiry={expiry}/>);
 for(const [label,value] of Object.entries(values))fireEvent.change(screen.getByLabelText(label),{target:{value}});
 fireEvent.change(screen.getByLabelText('Research hypothesis'),{target:{value:'breakout'}});
 const start=screen.getByRole('button',{name:'Start bounded research monitor'}) as HTMLButtonElement;
 expect(start.disabled).toBe(true);
 for(const [label,value] of Object.entries({'Minimum relative cash volume':'1.5','Minimum directional F&O stock breadth':'.6','Minimum opposing OI reduction fraction':'.1','Opening range buffer (bps)':'0'}))
   fireEvent.change(screen.getByLabelText(label),{target:{value}});
 expect(start.disabled).toBe(false);
 fireEvent.click(start);
 await screen.findByText(/Collecting three fresh observations/);
 expect(post.mock.calls[0][1]).toMatchObject({underlying:'AXISBANK',mode:'breakout',context_min_relative_volume:1.5,
   context_min_directional_breadth:.6,context_min_wall_reduction:.1,context_breakout_buffer_bps:0});
 expect(validForeground(wait(),scope,expiry,null,Date.now(),'futures','breakout')).toBe(false);
});


it('requires expiry session windows and separate dual valuation constraints',async()=>{
 post.mockImplementation(async(url)=>url.endsWith('/foreground-scan')?{...wait(),mode:'dual'}:{stopped:true});
 render(<PcrForegroundScan scope={scope} expiry={expiry} initialMode="dual"/>);
 for(const [label,value] of Object.entries(values))fireEvent.change(screen.getByLabelText(label),{target:{value}});
 const start=screen.getByRole('button',{name:'Start bounded research monitor'}) as HTMLButtonElement;
 expect(start.disabled).toBe(true);
 for(const [label,value] of Object.entries({'Assumed net stop (₹; research only)':'100','Minimum minutes to expiry':'1',
 'Maximum minutes to expiry':'60','Minimum expiry wall reduction fraction':'.1','Minimum forward gamma':'.000001',
 'Maximum daily theta cost (₹)':'1000','Maximum Hero Zero premium (points)':'5',
 'Expiry entry cutoff (IST)':'2026-12-31T14:50','Expiry liquidation start (IST)':'2026-12-31T15:00',
 'Expiry liquidation cutoff (IST)':'2026-12-31T15:15'})){
   fireEvent.change(screen.getByLabelText(label),{target:{value}});
 }
 expect(start.disabled).toBe(false);
 fireEvent.click(start);
 await screen.findByText(/Collecting three fresh observations/);
 expect(post.mock.calls[0][1]).toMatchObject({mode:'dual',expiry_entry_cutoff_ms:Date.parse('2026-12-31T14:50:00+05:30'),
   expiry_exit_start_ms:Date.parse('2026-12-31T15:00:00+05:30'),expiry_exit_cutoff_ms:Date.parse('2026-12-31T15:15:00+05:30'),
   expiry_min_gamma:.000001,expiry_min_wall_reduction:.1});
});


it('requires separate BTST entry and next-session windows without a fabricated intraday scenario',async()=>{
 post.mockImplementation(async(url)=>url.endsWith('/foreground-scan')?{...wait(),mode:'btst'}:{stopped:true});
 render(<PcrForegroundScan scope={scope} expiry={expiry} initialMode="btst"/>);
 for(const [label,value] of Object.entries(values))if(label!=='Scenario horizon (seconds)')fireEvent.change(screen.getByLabelText(label),{target:{value}});
 const start=screen.getByRole('button',{name:'Start bounded research monitor'}) as HTMLButtonElement;
 expect(start.disabled).toBe(true);
 expect(screen.queryByLabelText('Scenario horizon (seconds)')).toBeNull();
 expect(screen.queryByText('Track one frozen candidate (sampled research)')).toBeNull();
 for(const [label,value] of Object.entries({'BTST closing window start (IST)':'2026-12-28T15:10',
   'BTST closing cutoff (IST)':'2026-12-28T15:25','Next-session exit start (IST)':'2026-12-29T09:15',
   'Next-session exit cutoff (IST)':'2026-12-29T09:20','Minimum directional closing location':'.8',
   'Minimum directional reviewed basket breadth':'.6','Maximum calendar nights':'1'})){
   fireEvent.change(screen.getByLabelText(label),{target:{value}});
 }
 expect(start.disabled).toBe(false);
 fireEvent.click(start);
 await screen.findByText(/Collecting three fresh observations/);
 expect(post.mock.calls[0][1]).toMatchObject({mode:'btst',btst:{
   entry_start_ms:Date.parse('2026-12-28T15:10:00+05:30'),
   exit_start_ms:Date.parse('2026-12-29T09:15:00+05:30'),
   min_close_location:.8,min_breadth:.6,max_calendar_nights:1,allow_nonconsecutive_dates:false}});
 expect(post.mock.calls[0][1]).not.toHaveProperty('scenario_seconds');
 expect(post.mock.calls[0][1]).not.toHaveProperty('lifecycle');
 expect(post.mock.calls[0][1].btst).not.toHaveProperty('event_status');
});
