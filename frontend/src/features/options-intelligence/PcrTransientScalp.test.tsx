import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {PcrTransientScalp,validTransientScalp} from './PcrTransientScalp';
const {post}=vi.hoisted(()=>({post:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{post}}));
const scope={account:'a',underlying:'AXISBANK',venue:'NFO'} as const;
const expiry='2026-11-26',symbol='TESTCE';
const wait={version:'pcr-transient-scalp-v1',account_id:'a',capture_id:'a'.repeat(32),
 contract:{provider:'kite',account:'a',venue:'NFO',underlying:'AXISBANK',expiry,symbol,side:'call' as const,instrument_kind:'stock_option',lot_size:1200},
 strike:100,observations:0,option_observations:0,status:'wait' as const,reason:'Insufficient aligned streaming observations',signal:null,replay:null,
 actual_net_pnl:null,qualified:false as const,live_entry_authorized:false as const,provider_entitlement_verified:false as const,
 exchange_sequence_verified:false as const,wire_arrival_verified:false as const,new_subscriptions:0 as const,retention:'transient_memory_only' as const,
 market_wide:false as const,performance_verified:false as const};
afterEach(()=>{cleanup();post.mockReset();});
it('requires explicit one-point economics and exact returned contract',async()=>{
 post.mockResolvedValue(wait);
 render(<PcrTransientScalp scope={scope} expiry={expiry} symbols={[symbol]}/>);
 fireEvent.click(screen.getByText('Scalp assumptions'));
 const start=screen.getByRole('button',{name:'Evaluate existing stock stream'}) as HTMLButtonElement;
 expect(start.disabled).toBe(true);
 fireEvent.change(screen.getByLabelText('Exact stock-option contract'),{target:{value:symbol}});
 const values={'Capture duration (ms)':'5000','Lots':'1','Round-trip cost (₹)':'120','Net target (points)':'1',
 'Full-debit budget (₹)':'20000','Conditional exit premium':'13.5','Maximum spread (points)':'.5',
 'Maximum source lag (ms)':'1000','Maximum tick gap (ms)':'3000','Minimum entry delay (ms)':'1000',
 'Maximum entry delay (ms)':'2000','Minimum bid velocity':'.4','Minimum bid acceleration':'.1',
 'Net stop reference (points)':'1','Maximum sampled hold (ms)':'3000','Trailing activation (points)':'1','Trailing distance (points)':'1'};
 for(const [label,value] of Object.entries(values))fireEvent.change(screen.getByLabelText(label),{target:{value}});
 expect(start.disabled).toBe(false);
 fireEvent.change(screen.getByLabelText('Net target (points)'),{target:{value:'.5'}});
 expect(start.disabled).toBe(true);
 fireEvent.change(screen.getByLabelText('Net target (points)'),{target:{value:'1'}});
 fireEvent.click(start);
 await screen.findByText('Insufficient aligned streaming observations');
 expect(post.mock.calls[0][1]).toMatchObject({account_id:'a',underlying:'AXISBANK',expiry,symbol,target_points:1});
 expect(post.mock.calls[0][1]).not.toHaveProperty('grant');
});
it('rejects wrong account, wrong contract and fabricated trade outcomes',()=>{
 expect(validTransientScalp(wait,scope,expiry,symbol)).toBe(true);
 expect(validTransientScalp(wait,{...scope,account:'b'},expiry,symbol)).toBe(false);
 expect(validTransientScalp(wait,scope,expiry,'OTHER')).toBe(false);
 expect(validTransientScalp({...wait,live_entry_authorized:true} as unknown as typeof wait,scope,expiry,symbol)).toBe(false);
});
