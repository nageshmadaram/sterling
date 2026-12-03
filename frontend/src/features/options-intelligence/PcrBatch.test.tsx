import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {PcrBatch} from './PcrBatch';

const {post}=vi.hoisted(()=>({post:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{post}}));
const scope={account:'a',underlying:'NIFTY',venue:'NFO'} as const;
const fields:Record<string,string>={
  'From date':'2026-11-17','To date':'2026-11-17','Batch expiry':'2026-11-26',
  'Captures per window':'5','Minimum spot move (bps)':'10','Minimum OI imbalance (0–1)':'0.2',
  'Lots per leg':'1','Additional round-trip cost (₹)':'0','Net target (₹)':'100',
  'Net stop loss (₹)':'100','Maximum observation gap (ms)':'60000',
  'Minimum entry delay (ms)':'1000','Maximum entry delay (ms)':'30000',
};
const emptyArm={candidates:0,completed:0,incomplete:0,wins:0,losses:0,breakeven:0,
  observed_net_pnl:null,observed_mean_pnl:null,observed_win_rate:null,observed_profit_factor:null,all_candidate_net_pnl:null};
function emptyReply(body:Record<string,unknown>){
  const {account_id,underlying,exchange,from_date,to_date,...rules}=body;
  return {account_id,underlying,exchange,from_date,to_date,rules,snapshot_ids:[],
    calendar_policy:'fixture',limitations:['Not a portfolio backtest'],
    result:{version:'pcr-continuation-batch-v1',qualified:false,captures:0,unused_tail_captures:0,
      context_rejected:0,no_candidate:0,baseline:emptyArm,challenger:emptyArm,windows:[],sessions:[],
      matched_observed_delta:null,matched_completed_windows:0,complete_comparison:false}};
}
function fill(overrides:Record<string,string>={}){
  render(<PcrBatch scope={scope}/>);
  for(const [label,value] of Object.entries({...fields,...overrides})){
    fireEvent.change(screen.getByLabelText(label),{target:{value}});
  }
  return screen.getByRole('button',{name:'Run chronological batch'}) as HTMLButtonElement;
}
// Vitest treats a returned function as a hook cleanup callback.
// mockReset returns the mock; do not return it from this hook.
beforeEach(()=>{post.mockReset();});
afterEach(cleanup);
describe('PCR chronological batch',()=>{
  it('requires explicit assumptions and refuses invalid chronology',()=>{
    const run=fill({'Additional round-trip cost (₹)':'','To date':'2026-11-16'});
    expect(run.disabled).toBe(true);
    fireEvent.click(run);
    expect(post).not.toHaveBeenCalled();
  });
  it('uses scope/date/rules, never handpicked IDs, and preserves an empty outcome',async()=>{
    post.mockImplementation(async(_url,body)=>emptyReply(body));
    const run=fill();
    expect(run.disabled).toBe(false);
    fireEvent.click(run);
    await screen.findByText('No saved observations in this range. No outcome can be estimated.');
    expect(post).toHaveBeenCalledTimes(1);
    const [url,body]=post.mock.calls[0];
    expect(url).toBe('/api/v1/kite/research-workspace/pcr/continuation-batch');
    expect(body).toMatchObject({account_id:'a',underlying:'NIFTY',exchange:'NFO',from_date:'2026-11-17',
      to_date:'2026-11-17',expiry:'2026-11-26',window_size:5,cost_rupees:0,min_spot_bps:10,min_imbalance:.2});
    expect(body).not.toHaveProperty('snapshot_ids');
    expect(screen.getAllByText('Unavailable').length).toBeGreaterThan(0);
  });
  it('rejects a response for a different account',async()=>{
    post.mockImplementation(async(_url,body)=>({...emptyReply(body),account_id:'other'}));
    fireEvent.click(fill());
    await waitFor(()=>expect(screen.getByRole('alert').textContent).toContain('scope, rules or coverage'));
    expect(screen.queryByText('Batch results — unqualified research')).toBeNull();
  });
  it('does not turn censored or rejected windows into zero-return trades',async()=>{
    post.mockImplementation(async(_url,body)=>{
      const reply=emptyReply(body);
      const t=1794889800000;
      return {...reply,snapshot_ids:Array.from({length:11},(_,i)=>i.toString(16).padStart(64,'0')),
        result:{...reply.result,captures:11,unused_tail_captures:1,context_rejected:1,
          baseline:{...emptyArm,candidates:1,incomplete:1},challenger:{...emptyArm,candidates:1,incomplete:1},
          sessions:[{date:'2026-11-17',captures:11,windows:2,unused_tail_captures:1}],
          windows:[
            {session:'2026-11-17',first_ms:t,last_ms:t+4000,baseline:true,challenger:true,status:'incomplete',reason:'Quote gap',net_pnl:null},
            {session:'2026-11-17',first_ms:t+5000,last_ms:t+9000,baseline:null,challenger:null,status:'context_rejected',reason:'Missing source',net_pnl:null}
          ]}};
    });
    fireEvent.click(fill());
    await screen.findByText(/11 saved captures/);
    expect(screen.getByText(/1 rejected contexts/)).toBeTruthy();
    expect(screen.getByText(/Incomplete; unknown outcomes are not imputed/)).toBeTruthy();
    expect(screen.getAllByText('Unavailable').length).toBeGreaterThan(0);
  });
});
