import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {PcrFrozenStudy,parseStudyPlan,validStudy} from './PcrFrozenStudy';

const {get,post}=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{get,post}}));
const scope={account:'a',underlying:'NIFTY',venue:'NFO'} as const;
const studyId='a'.repeat(64);
const values:Record<string,string>={
  'train from':'2026-11-17','train to':'2026-11-17',
  'validation from':'2026-11-19','validation to':'2026-11-19',
  'test from':'2026-11-23','test to':'2026-11-23','Study expiry':'2026-11-26',
  'Embargo days':'1','Captures per window':'5','Minimum spot move (bps)':'10',
  'Minimum OI imbalance (0–1)':'.2','Lots per leg':'1','Additional round-trip cost (₹)':'10',
  'Net target (₹)':'50','Net stop loss (₹)':'50','Maximum observation gap (ms)':'60000',
  'Minimum entry delay (ms)':'1000','Maximum entry delay (ms)':'30000',
};
beforeEach(()=>{get.mockReset();post.mockReset();});
afterEach(cleanup);

function registered(body:Record<string,unknown>){
  const {account_id,...plan}=body;
  return {id:studyId,account_id,qualified:false,state:'registered',created_ms:1,completed_ms:null,
    manifest:{qualified:false,plan,implementation:{version:'pcr-frozen-continuation-study-v1',
      calendar_policy:'fixture',module_sha256:{fixture:'b'.repeat(64)}}},result:null};
}
function complete(s:ReturnType<typeof registered>){
  const arm={candidates:0,completed:0,incomplete:0,wins:0,losses:0,breakeven:0,observed_net_pnl:null,
    observed_mean_pnl:null,observed_win_rate:null,observed_profit_factor:null,all_candidate_net_pnl:null};
  const batch={version:'pcr-continuation-batch-v1',qualified:false,captures:0,unused_tail_captures:0,
    context_rejected:0,no_candidate:0,baseline:arm,challenger:arm,windows:[],sessions:[],
    matched_observed_delta:null,matched_completed_windows:0,complete_comparison:false};
  const fold=(name:string)=>({from_date:s.manifest.plan[name+'_from'],to_date:s.manifest.plan[name+'_to'],snapshot_ids:[],result:batch});
  return {...s,state:'completed',completed_ms:2,result:{version:'pcr-frozen-continuation-study-v1',
    qualified:false,folds:{train:fold('train'),validation:fold('validation'),test:fold('test')},
    capture_count:0,embargo_snapshot_ids:[],observations:[],limitations:['Fixture only'],
    receipt_causality_verified:false,walk_forward_verified:false,unseen_test_verified:false,performance_verified:false}};
}
function fill(overrides:Record<string,string>={}){
  render(<PcrFrozenStudy scope={scope}/>);
  for(const [label,value] of Object.entries({...values,...overrides})){
    fireEvent.change(screen.getByLabelText(label),{target:{value}});
  }
  return screen.getByRole('button',{name:'Register frozen study'}) as HTMLButtonElement;
}
it('requires explicit parameters and a genuine date embargo',()=>{
  const button=fill({'validation from':'2026-11-18','validation to':'2026-11-18'});
  expect(button.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText('validation to'),{target:{value:'2026-11-19'}});
  fireEvent.change(screen.getByLabelText('validation from'),{target:{value:'2026-11-19'}});
  expect(button.disabled).toBe(false);
  fireEvent.change(screen.getByLabelText('Additional round-trip cost (₹)'),{target:{value:''}});
  expect(button.disabled).toBe(true);
});
it('registers before evaluation, then preserves unknown outcomes and reload identity',async()=>{
  let s:ReturnType<typeof registered>;
  post.mockImplementation(async(url,body)=>{
    if(url.endsWith('/run'))return complete(s);
    s=registered(body);return s;
  });
  fireEvent.click(fill());
  await screen.findByText('Registered — not evaluated');
  expect(post.mock.calls).toHaveLength(1);
  fireEvent.click(screen.getByRole('button',{name:'Evaluate frozen study'}));
  await screen.findByText('Completed — unqualified research');
  expect(post.mock.calls[1][1]).toEqual({account_id:'a',study_id:studyId});
  expect(screen.getAllByText('Unavailable')).toHaveLength(6);
  get.mockImplementation(async()=>complete(s));
  fireEvent.click(screen.getByRole('button',{name:'Load saved study'}));
  await screen.findByText('Completed — unqualified research');
  expect(get.mock.calls[0][0]).toContain(studyId);
});
it('rejects a response from another account',async()=>{
  post.mockImplementation(async(_url,body)=>({...registered(body),account_id:'b'}));
  fireEvent.click(fill());
  await screen.findByRole('alert');
  expect(screen.queryByRole('button',{name:'Evaluate frozen study'})).toBeNull();
});


it('constructs a complete numeric plan only after validation and preserves explicit zero costs',()=>{
  const draft={train_from:'2026-11-17',train_to:'2026-11-17',
    validation_from:'2026-11-19',validation_to:'2026-11-19',
    test_from:'2026-11-23',test_to:'2026-11-23',expiry:'2026-11-26',
    embargo_days:'1',window_size:'5',min_spot_bps:'10',min_imbalance:'0',
    lots:'1',cost_rupees:'0',target_rupees:'50',stop_rupees:'50',
    max_gap_ms:'60000',min_delay_ms:'1000',max_entry_delay_ms:'30000'};
  expect(parseStudyPlan(draft,scope)).toEqual({
    underlying:'NIFTY',exchange:'NFO',expiry:'2026-11-26',
    train_from:'2026-11-17',train_to:'2026-11-17',
    validation_from:'2026-11-19',validation_to:'2026-11-19',
    test_from:'2026-11-23',test_to:'2026-11-23',
    embargo_days:1,window_size:5,min_spot_bps:10,min_imbalance:0,lots:1,cost_rupees:0,
    target_rupees:50,stop_rupees:50,max_gap_ms:60000,min_delay_ms:1000,max_entry_delay_ms:30000,
  });
  for(const key of Object.keys(draft)){
    expect(parseStudyPlan({...draft,[key]:''},scope)).toBeNull();
  }
  expect(parseStudyPlan({...draft,lots:'1.5'},scope)).toBeNull();
});
it('rejects a completed response that alters the registered rules',async()=>{
  let s:ReturnType<typeof registered>;
  post.mockImplementation(async(url,body)=>{
    if(url.endsWith('/run')){
      const r=complete(s);
      return {...r,manifest:{...r.manifest,plan:{...r.manifest.plan,cost_rupees:999}}};
    }
    s=registered(body);return s;
  });
  fireEvent.click(fill());
  await screen.findByText('Registered — not evaluated');
  fireEvent.click(screen.getByRole('button',{name:'Evaluate frozen study'}));
  await screen.findByRole('alert');
  expect(screen.queryByText('Completed — unqualified research')).toBeNull();
});

it('requires both explicit cost bounds and freezes them in the study plan',async()=>{
 const button=fill({'Low round-trip cost sensitivity (optional, ₹)':'5'});
 expect(button.disabled).toBe(true);
 fireEvent.change(screen.getByLabelText('High round-trip cost sensitivity (optional, ₹)'),{target:{value:'9'}});
 expect(button.disabled).toBe(true);
 fireEvent.change(screen.getByLabelText('High round-trip cost sensitivity (optional, ₹)'),{target:{value:'20'}});
 expect(button.disabled).toBe(false);
 post.mockImplementation(async(_url,body)=>registered(body));
 fireEvent.click(button);
 await screen.findByText('Registered — not evaluated');
 expect(post.mock.calls[0][1]).toMatchObject({cost_low_rupees:5,cost_rupees:10,cost_high_rupees:20});
});

it('uses the actual IST midnight boundary for prospective registration',()=>{
 vi.useFakeTimers({toFake:['Date']});
 try{
  vi.setSystemTime(new Date('2026-11-22T18:29:59.999Z'));
  const button=fill();
  fireEvent.click(screen.getByLabelText('Require registration before the test period'));
  expect(button.disabled).toBe(false);
  vi.setSystemTime(new Date('2026-11-22T18:30:00Z'));
  // Trigger validation after IST midnight, while the UTC date is still Nov 22.
  fireEvent.change(screen.getByLabelText('Net target (₹)'),{target:{value:'51'}});
  expect(button.disabled).toBe(true);
 }finally{vi.useRealTimers();}
});

it('validates prospective evidence, retains legacy studies and rejects forged claims',()=>{
 let request:Record<string,unknown>={underlying:'NIFTY',exchange:'NFO',expiry:'2026-11-26',
  train_from:'2026-11-17',train_to:'2026-11-17',validation_from:'2026-11-19',validation_to:'2026-11-19',
  test_from:'2026-11-23',test_to:'2026-11-23',embargo_days:1,window_size:5,min_spot_bps:10,min_imbalance:.2,
  lots:1,cost_rupees:10,target_rupees:50,stop_rupees:50,max_gap_ms:60000,min_delay_ms:1000,max_entry_delay_ms:30000};
 const legacy=complete(registered({account_id:'a',...request}));
 expect(validStudy(legacy as never,scope)).toBe(true);
 request={...request,require_prospective_test:true};
 const start=Date.parse('2026-11-22T18:30:00Z');
 const saved={...registered({account_id:'a',...request}),created_ms:start-1};
 const completeStudy={...complete(saved),completed_ms:start+86400000};
 const evidence={version:'pcr-prospective-registration-v1',required:true,registered_ms:start-1,test_start_ms:start,
  test_observations:0,receipt_checked_observations:0,status:'no_test_observations',independent_unseen_test_verified:false,performance_verified:false};
 const result={...completeStudy,result:{...completeStudy.result,prospective_registration:evidence}};
 expect(validStudy(result as never,scope)).toBe(true);
 expect(validStudy(completeStudy as never,scope)).toBe(false);
 for(const change of [{test_start_ms:start+19800000},{registered_ms:start},{receipt_checked_observations:1},
  {status:'registration_and_receipts_checked'},{performance_verified:true},{independent_unseen_test_verified:true}]){
  expect(validStudy({...result,result:{...result.result,prospective_registration:{...evidence,...change}}} as never,scope)).toBe(false);
 }
});
