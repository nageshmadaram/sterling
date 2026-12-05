import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {PcrStrikeComparison,istInstant} from './PcrStrikeComparison';

const {get,post}=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{get,post}}));
const scope={account:'a',underlying:'NIFTY',venue:'NFO'} as const;
const ids=['1','2','3','4'].map(x=>x.repeat(64));
const t=Date.parse('2026-11-17T10:00:00+05:30');
const index={account_id:'a',underlying:'NIFTY',exchange:'NFO',
  chain:ids.slice(0,3).map((id,i)=>({id,asof_ms:t+i*1000})),
  curve:[{id:ids[3],asof_ms:t+2000}],chain_truncated:false,curve_truncated:false};
const fields:Record<string,string>={
  'Exact expiry':'2026-11-26','Assumed expiry cutoff (IST)':'2026-11-26T15:30',
  'Scenario time (IST)':'2026-11-17T10:10','Lots per leg':'1',
  'Additional round-trip cost (₹)':'10','Net target (₹)':'50','Full-debit loss budget (₹)':'2000',
  'Maximum combined spread (points)':'2','Assumed annual rate (decimal)':'0',
  'Maximum source-time skew (ms)':'2000','Upward forward shock (bps)':'400',
  'Downward forward shock (bps)':'-400','IV shock (percentage points)':'0',
};
beforeEach(()=>{get.mockReset();post.mockReset();get.mockResolvedValue(index);});
afterEach(cleanup);

async function fill(mode='call',overrides:Record<string,string>={}){
  render(<PcrStrikeComparison scope={scope}/>);
  fireEvent.click(screen.getByRole('button',{name:'Load chain and futures archive index'}));
  await screen.findByLabelText('Decision chain');
  fireEvent.change(screen.getByLabelText('Research mode'),{target:{value:mode}});
  fireEvent.change(screen.getByLabelText('Decision chain'),{target:{value:ids[2]}});
  fireEvent.change(screen.getByLabelText('Futures curve'),{target:{value:ids[3]}});
  for(const [label,value] of Object.entries({...fields,...(mode==='continuation'?{
    'Minimum spot move (bps)':'10','Minimum OI imbalance':'.1'}:{}),...overrides})){
    fireEvent.change(screen.getByLabelText(label),{target:{value}});
  }
  return screen.getByRole('button',{name:'Compare archived strikes'}) as HTMLButtonElement;
}
function response(body:Record<string,unknown>){
  const {account_id,underlying,exchange,chain_id,curve_id,expiry,mode,prior_chain_ids,...rules}=body;
  const comparison={version:'pcr-archive-strike-comparison-v1',qualified:false,mode:mode==='continuation'?'call':mode,
    scope:{underlying,exchange,expiry},rows:[
      {strike:100,status:'candidate',reason:null,qualified:false,entry_debit:410,entry_debit_cap:500,full_loss_reference:420,
        planning_worst_net_pnl:100,scenario_return_on_debit:100/420},
      {strike:105,status:'wait',reason:'Missing depth',qualified:false}],
    returned_strikes:2,candidate_count:1,scenario_ranked_strikes:[100],
    aligned_context:{basis:1,future:100,chain_spot:99,receipt_causality_verified:false},
    verified_forward:false,verified_rate:false,verified_expiry_cutoff:false,performance_verified:false,atomic_fill_assumed:false};
  return {account_id,underlying,exchange,chain_id,curve_id,expiry,prior_chain_ids,rules,
    result:mode!=='continuation'?comparison:{
      version:'pcr-continuation-strike-selection-v1',qualified:false,status:'wait',reason:'Original PCR continuation gate failed',
      atm_baseline:{strike:100,side:'call',qualified:false,challenger_candidate:false},comparison:null,rows:[],
      eligible_ranked_strikes:[],selected_strike:null,market_wide:false,receipt_causality_verified:false,performance_verified:false}};
}
it('uses IST explicitly and rejects normalized invalid dates',()=>{
  expect(istInstant('2026-11-17T10:00')).toBe(t);
  expect(istInstant('2026-02-30T10:00')).toBeNull();
});
it('requires explicit cost and shows rejected strikes without zero filling',async()=>{
  const run=await fill('call',{'Additional round-trip cost (₹)':''});
  expect(run.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('Additional round-trip cost (₹)'),{target:{value:'10'}});
  post.mockImplementation(async(_url,body)=>response(body));
  expect(run.disabled).toBe(false);
  fireEvent.click(run);
  await screen.findByText('Missing depth');
  expect(screen.getAllByText('Unavailable').length).toBeGreaterThan(0);
  expect(post.mock.calls[0][0]).toContain('/strike-comparison');
  expect(post.mock.calls[0][1]).toMatchObject({account_id:'a',chain_id:ids[2],curve_id:ids[3],cost_rupees:10});
});
it('preserves the failed ATM gate and sends the immediately preceding captures',async()=>{
  post.mockImplementation(async(_url,body)=>response(body));
  fireEvent.click(await fill('continuation'));
  await screen.findByText(/Original PCR continuation gate failed/);
  expect(post.mock.calls[0][0]).toContain('/continuation-selection');
  expect(post.mock.calls[0][1]).toMatchObject({prior_chain_ids:ids.slice(0,2),mode:'continuation'});
  expect(screen.queryByRole('table')).toBeNull();
});
it('rejects wrong-account responses',async()=>{
  post.mockImplementation(async(_url,body)=>({...response(body),account_id:'b'}));
  fireEvent.click(await fill());
  await screen.findByRole('alert');
  expect(screen.queryByRole('table')).toBeNull();
});
