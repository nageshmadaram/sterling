import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {PcrSavedOpportunities} from './PcrSavedOpportunities';
const {get,post}=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{get,post}}));
const contract=(text:string)=>(_content:string,element:Element|null)=>element?.tagName==='STRONG'&&element.textContent===text;
const t=1794889800000;
const request={account_id:'a',underlying:'NIFTY',exchange:'NFO',expiry:'2026-11-26',mode:'continuation',cost_rupees:10};
const row={id:'a'.repeat(64),created_ms:t,strategy:'Intraday',subtype:'continuation',instrument_class:'unknown',
 underlying:'NIFTY',exchange:'NFO',expiry:'2026-11-26',status:'candidate',qualified:false,live:false,request,
 later_snapshot_ids:[],result:{version:'pcr-continuation-lifecycle-v1',qualified:false,live_entry_authorized:false,
 receipt_causality_verified:false,performance_verified:false,setup_state:'RESEARCH_CANDIDATE',sampled_state:'incomplete',
 reason:'Archive ended',events:[],actual_net_pnl:null,sampled_net_pnl:null,last_mark_net_pnl:null,mfe_rupees:null,
 mae_rupees:null,entry_ms:null,exit_ms:null,entry_debit:null,exit_credit:null,
 card:{underlying:'NIFTY',exchange:'NFO',expiry:'2026-11-26',strike:100,side:'call',symbol:'FIXTURECE',
 quantity:50,signal_ms:t,quote_ms:t,spot_at_signal:99,spot_at_last_observation:99,ltp:8,bid:8,ask:8.2,
 entry_reference:8.2,max_entry:12,entry_vwap:null,exit_vwap:null,cost_rupees:10,
 stop_reference:null,target_reference:null,trail_reference:null}}};
const waiting={...row,id:'b'.repeat(64),status:'wait',result:{...row.result,card:null,setup_state:'INVALIDATED',
 sampled_state:'not_entered',reason:'Original gate failed'}};
const historyMeta={as_of_ms:t+1,archive_count:2,candidate_count:1,wait_count:0,history_policy:'observed_signal_time_else_explicit_saved_time_no_backfill'};
const index={account_id:'a',rows:[row,waiting],truncated:false,coverage:'saved_historical_results_only',
 qualified_count:0,connected_strategies:['Intraday','Scalp','BTST','Expiry','Dual'],market_wide:false};
beforeEach(()=>{get.mockReset();post.mockReset();get.mockResolvedValue(index);});
afterEach(cleanup);

it('filters actual archived results without labeling unknown classes as stocks or indices',async()=>{
 const {rerender}=render(<PcrSavedOpportunities account="a" strategy="All"/>);
 fireEvent.click(screen.getByRole('button',{name:'Load saved opportunities'}));
 await screen.findByText(/1 matching \/ 2 loaded/);
 expect(screen.getByText(contract('NIFTY NOV 100 CE'))).toBeTruthy();
 fireEvent.click(screen.getByLabelText('Include WAIT'));
 expect(screen.getByText(/2 matching \/ 2 loaded/)).toBeTruthy();
 expect(screen.getByText(/WAIT · Original gate failed/)).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Stocks'}));
 expect(screen.getByText(/0 matching \/ 2 loaded/)).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Unknown class'}));
 expect(screen.getByText(/2 matching \/ 2 loaded/)).toBeTruthy();
 rerender(<PcrSavedOpportunities account="a" strategy="BTST"/>);
 expect(screen.getByText('No matching saved research outcomes.')).toBeTruthy();
 expect(screen.getByText(/0 matching \/ 2 loaded/)).toBeTruthy();
});
it('rejects mixed account evidence and qualified or live records',async()=>{
 get.mockResolvedValue({...index,rows:[{...row,request:{...request,account_id:'b'}}]});
 render(<PcrSavedOpportunities account="a" strategy="All"/>);
 fireEvent.click(screen.getByRole('button',{name:'Load saved opportunities'}));
 await screen.findByRole('alert');
 expect(screen.queryByText(contract('NIFTY NOV 100 CE'))).toBeNull();
 get.mockResolvedValue({...index,rows:[{...row,live:true}]});
 fireEvent.click(screen.getByRole('button',{name:'Load saved opportunities'}));
 await screen.findByRole('alert');
 expect(screen.queryByText(contract('NIFTY NOV 100 CE'))).toBeNull();
});


it('shows saved scalp outcomes under the stock filter and retains missing P&L',async()=>{
 const scalp={...row,id:'c'.repeat(64),strategy:'Scalp',subtype:'stock_stream',instrument_class:'stock',
  underlying:'AXISBANK',request:{account_id:'a',underlying:'AXISBANK',exchange:'NFO',expiry:'2026-11-26',
   mode:'stock_stream',window_policy:'first_three_then_later',capture_id:'a'.repeat(32),capture_digest:'c'.repeat(64),
   recording_state:'stopped',rules:{lots:1},contract:{account:'a',provider:'kite',instrument_kind:'stock_option',
   underlying:'AXISBANK',venue:'NFO',expiry:'2026-11-26',symbol:'AXIS-FIXTURE-CE',token:123,lot_size:1200,tick_size:.05,side:'call'}},
  result:{version:'pcr-scalp-archive-outcome-v1',qualified:false,live_entry_authorized:false,actual_net_pnl:null,
   status:'candidate',reason:'Insufficient later observations for replay',exchange_sequence_verified:false,
   performance_verified:false,signal:{source_ms:t,callback_ms:t+100,spot:100,bid:10,ask:10.1,entry_cap:12,quantity:1200},replay:null}};
 get.mockResolvedValue({...index,rows:[row,scalp]});
 render(<PcrSavedOpportunities account="a" strategy="Scalp"/>);
 fireEvent.click(screen.getByRole('button',{name:'Load saved opportunities'}));
 await screen.findByText(/AXIS-FIXTURE-CE · Expiry/);
 fireEvent.click(screen.getByRole('button',{name:'Stocks'}));
 expect(screen.getByText(/1 matching \/ 2 loaded/)).toBeTruthy();
 expect(screen.getByText('Insufficient later observations for replay')).toBeTruthy();
 expect(screen.getByText('Actual P&L')).toBeTruthy();
 expect(screen.queryByText(contract('NIFTY NOV 100 CE'))).toBeNull();
});


it('renders contextual dual outcomes separately from live or actual P&L',async()=>{
 const ids=['1','2','3','4','5'].map(v=>v.repeat(64));
 const dual={...row,id:'d'.repeat(64),strategy:'Dual',subtype:'context_dual',
  request:{account_id:'a',underlying:'NIFTY',exchange:'NFO',expiry:'2026-11-26',mode:'dual',
    start_ms:t,end_ms:t+4000,rules:{lots:1},decision_ids:ids.slice(0,3),
    receipt_evidence:ids.map(id=>({id,receipt:{ready_ms:t}}))},
  later_snapshot_ids:ids.slice(3),result:{version:'pcr-contextual-archive-outcome-v1',
    qualified:false,live_entry_authorized:false,actual_net_pnl:null,status:'candidate',reason:'net_target',
    performance_verified:false,receipt_causality_verified:false,context_authority_verified:false,
    selection:{strike:100,side:'dual'},outcome:{qualified:false,status:'completed',reason:'net_target',
      entry_ms:t+3000,exit_ms:t+4000,entry_debit:1100,exit_credit:1300,net_pnl:190}}};
 get.mockResolvedValue({...index,rows:[row,dual]});
 render(<PcrSavedOpportunities account="a" strategy="Dual"/>);
 fireEvent.click(screen.getByRole('button',{name:'Load saved opportunities'}));
 await screen.findByText(contract('NIFTY NOV 100 CE + PE'));
 expect(screen.getByText('190')).toBeTruthy();
 expect(screen.getByText('Actual P&L')).toBeTruthy();
 expect(screen.queryByText(contract('NIFTY NOV 100 CE'))).toBeNull();
});

it('automatically loads seven-day historical signals and labels the observed timestamp',async()=>{
 get.mockResolvedValue({...index,...historyMeta,rows:[{...row,history_ms:t,history_time_basis:'signal_observation'}],history_days:7,
  from_ms:t+1-7*86400000,until_ms:t+1,strategy:'All',matching_count:1,next_cursor:null});
 render(<PcrSavedOpportunities account="a" strategy="All" historyDays={7} autoLoad/>);
 expect(await screen.findByText(contract('NIFTY NOV 100 CE'))).toBeTruthy();
 expect(screen.getByText('Historical signals · last 7 days')).toBeTruthy();
 expect(get.mock.calls[0][0]).toContain('/opportunities/history?');
 expect(screen.getByText(/Signal observation:/)).toBeTruthy();
});

it('rejects a history reply outside the seven-day request instead of showing old cards',async()=>{
 get.mockResolvedValue({...index,...historyMeta,rows:[{...row,history_ms:t-8*86400000,history_time_basis:'signal_observation'}],history_days:7,
  from_ms:t+1-7*86400000,until_ms:t+1,strategy:'All',matching_count:1,next_cursor:null});
 render(<PcrSavedOpportunities account="a" strategy="All" historyDays={7} autoLoad/>);
 await screen.findByRole('alert');expect(screen.queryByText(contract('NIFTY NOV 100 CE'))).toBeNull();
});

it('opens 15 days and extends the range by seven nonoverlapping days even after an empty response',async()=>{
 const until=t+1,from=until-15*86400000;
 get.mockResolvedValueOnce({...index,...historyMeta,rows:[],history_days:15,from_ms:from,until_ms:until,
  strategy:'All',matching_count:0,candidate_count:0,next_cursor:null});
 const older={...row,created_ms:from-1,history_ms:from-1,history_time_basis:'signal_observation',
  result:{...row.result,card:{...row.result.card,signal_ms:from-1,quote_ms:from-1}}};
 get.mockResolvedValueOnce({...index,...historyMeta,rows:[older],history_days:7,from_ms:from-7*86400000,
  until_ms:from,strategy:'All',matching_count:1,next_cursor:null});
 render(<PcrSavedOpportunities account="a" strategy="All" historyDays={15} autoLoad/>);
 await screen.findByText('No recorded signals match this date range and filters.');
 fireEvent.click(screen.getByRole('button',{name:'Load earlier 7 days'}));
 await screen.findByText(contract('NIFTY NOV 100 CE'));
 expect(get.mock.calls[0][0]).toContain('days=15');
 expect(get.mock.calls[1][0]).toContain('days=7');
 expect(get.mock.calls[1][0]).toContain('until_ms='+from);
 expect(get.mock.calls[1][0]).toContain('as_of_ms='+(t+1));
});


it('renders saved automatic candidate observations with the approved card and recorded status',async()=>{
 const auto={...row,id:'e'.repeat(64),subtype:'automatic_observation',
  request:{...request,job_id:'1'.repeat(32),plan_sha256:'2'.repeat(64),observations:3,evaluation_ordinal:1},
  result:{version:'pcr-automatic-history-v1',qualified:false,live_entry_authorized:false,actual_net_pnl:null,
    performance_verified:false,status:'candidate',reason:null,evaluated_ms:t,
    card:{underlying:'NIFTY',exchange:'NFO',expiry:row.expiry,mode:'continuation',side:'call',strike:100,
      symbol:'FIXTURECE',spot:99,ltp:8,max_entry:12,entry_reference:8.2,quantity:50,quote_ms:t-100,signal_ms:t,
      full_loss_reference:410}}};
 get.mockResolvedValue({...index,rows:[auto]});
 render(<PcrSavedOpportunities account="a" strategy="All" autoLoad/>);
 await screen.findByText(contract('NIFTY NOV 100 CE'));
 expect(screen.getByText('Historical · Recorded research')).toBeTruthy();
});


it('labels retrospective research separately and never identifies it as a live recorded signal',async()=>{
 const ids=['1','2','3'].map(x=>x.repeat(64));
 const reconstructed={...row,id:'e'.repeat(64),created_ms:t+500,subtype:'historical_reconstruction',
  request:{...request,reconstruction_id:'4'.repeat(64),plan_sha256:'5'.repeat(64),observations:3,decision_ids:ids,
    forward_method:'parity',curve_id:null,policy:'current_approved_rules_retroactive_nonoverlapping_v1',
    rules:{mode:'continuation'},receipt_evidence:ids.map((id,i)=>({id,receipt:{requested_ms:t-1000+i*100,
      payload_available_ms:t-900+i*100,ready_ms:t-800+i*100,persisted_ms:t-700+i*100}}))},
  result:{version:'pcr-historical-reconstruction-v1',qualified:false,live_entry_authorized:false,actual_net_pnl:null,
    performance_verified:false,status:'candidate',reason:null,evaluated_ms:t,
    card:{underlying:'NIFTY',exchange:'NFO',expiry:row.expiry,mode:'continuation',side:'call',strike:100,
      symbol:'FIXTURECE',spot:99,ltp:8,max_entry:12,entry_reference:8.2,quantity:50,quote_ms:t-100,signal_ms:t,
      full_loss_reference:410}}};
 get.mockResolvedValue({...index,rows:[reconstructed]});
 render(<PcrSavedOpportunities account="a" strategy="All" autoLoad/>);
 await screen.findByText(contract('NIFTY NOV 100 CE'));
 expect(screen.getByText('Reconstructed research · Candidate')).toBeTruthy();
 expect(screen.queryByText('Historical · Recorded research')).toBeNull();
});

it('requests explicit retrospective reconstruction only for the displayed owned period',async()=>{
 const until=t+1,from=until-15*86400000;
 get.mockResolvedValue({...index,...historyMeta,rows:[],history_days:15,from_ms:from,until_ms:until,
  strategy:'All',matching_count:0,candidate_count:0,next_cursor:null,stored_chain_captures:3,
  stored_chain_receipt_count:3,stored_stream_sessions:0,recovery_status:'stored_inputs_require_replay_validation'});
 post.mockResolvedValue({account_id:'a',policy:'current_approved_rules_retroactive_nonoverlapping_v1',
    from_ms:from,until_ms:until,retained_decisions:1,candidates:0,wait:1,skipped_windows:0,windows:1,
    unpaired_captures:0,live_entry_authorized:false,performance_verified:false});
 render(<PcrSavedOpportunities account="a" strategy="All" historyDays={15} autoLoad/>);
 fireEvent.click(await screen.findByRole('button',{name:'Recover continuation from saved inputs'}));
 expect(await screen.findByText(/1 retrospective decisions retained/)).toBeTruthy();
 expect(post).toHaveBeenCalledWith(expect.stringContaining('/opportunities/recover'),{account_id:'a',from_ms:from,until_ms:until});
});

it('shows private scalp decisions without a saved quote or simulated fill',async()=>{
 const signal={...row,strategy:'Scalp',subtype:'transient_decision',underlying:'AXISBANK',instrument_class:'stock',
 request:{account_id:'a',symbol:'AXISBANK100CE',strike:100,side:'call'},
 result:{version:'pcr-transient-decision-v1',evaluated_ms:t,entry_cap:11,quantity:100,
 qualified:false,live_entry_authorized:false,actual_net_pnl:null,performance_verified:false}};
 get.mockResolvedValue({...index,rows:[signal]});
 render(<PcrSavedOpportunities account="a" strategy="Scalp" autoLoad/>);
 expect((await screen.findAllByText(/AXISBANK/)).length).toBeGreaterThan(0);
});

it('shows compact saved intraday entries without archive diagnostics',async()=>{
 get.mockResolvedValueOnce({...index,...historyMeta,rows:[{...row,history_ms:t,history_time_basis:'signal_observation'}],
  history_days:15,from_ms:t+1-15*86400000,until_ms:t+1,strategy:'Intraday',matching_count:1,next_cursor:null});
 render(<PcrSavedOpportunities account="a" strategy="Intraday" historyDays={15} autoLoad compact/>);
 expect(await screen.findByText('FIXTURECE')).toBeTruthy();
 expect(screen.queryByText(/Outcome coverage|Saved research provenance|Include WAIT/)).toBeNull();
 expect(screen.getByText('Older signals')).toBeTruthy();
});

it('keeps the Scalp cap distinct from an actual entry in compact history',async()=>{
 const signal={...row,strategy:'Scalp',subtype:'transient_decision',underlying:'AXISBANK',instrument_class:'stock',
  history_ms:t,history_time_basis:'signal_observation',
  request:{account_id:'a',symbol:'AXISBANK100CE',strike:100,side:'call'},
  result:{version:'pcr-transient-decision-v1',evaluated_ms:t,entry_cap:11,quantity:100,
   qualified:false,live_entry_authorized:false,actual_net_pnl:null,performance_verified:false}};
 get.mockResolvedValueOnce({...index,...historyMeta,rows:[signal],history_days:15,from_ms:t+1-15*86400000,
  until_ms:t+1,strategy:'Scalp',matching_count:1,next_cursor:null});
 const {container}=render(<PcrSavedOpportunities account="a" strategy="Scalp" historyDays={15} autoLoad compact/>);
 await screen.findByText('AXISBANK100CE');
 expect(container.textContent).toContain('Max ₹11.00');
 expect(container.textContent).not.toContain('Entry ₹');
});

it.each([['Intraday','continuation'],['Expiry','directional'],['Dual','dual'],['BTST','btst'],['Scalp','scalp']])(
 'restores %s hits after remount without live prices',async(strategy,mode)=>{
 const result={qualified:false,live_entry_authorized:false,actual_net_pnl:null,performance_verified:false,evaluated_ms:t};
 const signal={...row,strategy,history_ms:t,history_time_basis:'signal_observation',
  ...(mode==='scalp'?{
   subtype:'transient_decision',instrument_class:'stock',request:{account_id:'a',symbol:'ABC100CE',strike:100,side:'call'},
   result:{...result,version:'pcr-transient-decision-v1',hit:'sl',entry_reference:10,stop_reference:8,target_reference:14,entry_cap:11,quantity:100}
  }:{
   hit:'target',subtype:'automatic_observation',
   request:{...request,mode,job_id:'1'.repeat(32),plan_sha256:'2'.repeat(64),observations:3,evaluation_ordinal:1},
   result:{...result,version:'pcr-automatic-history-v1',status:'candidate',reason:null,
    card:{underlying:'NIFTY',exchange:'NFO',expiry:row.expiry,mode,side:mode==='dual'?'dual':'call',strike:100,
    symbol:mode==='dual'?'C + P':'C',spot:99,ltp:8,max_entry:12,entry_reference:10,quantity:50,
    quote_ms:t-100,signal_ms:t,full_loss_reference:500,dynamic_levels:{stop_reference:8,target_reference:14}}}
  })};
 get.mockResolvedValue({...index,...historyMeta,rows:[signal],history_days:15,from_ms:t+1-15*86400000,
  until_ms:t+1,strategy:'All',matching_count:1,next_cursor:null});
 for(let i=0;i<2;i++){
  const page=render(<PcrSavedOpportunities account="a" strategy="All" historyDays={15} autoLoad compact/>);
  await screen.findByText(mode==='scalp'?'SL hit':'Target hit');
  page.unmount();
 }
});
