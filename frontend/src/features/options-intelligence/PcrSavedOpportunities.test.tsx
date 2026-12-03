import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {PcrSavedOpportunities} from './PcrSavedOpportunities';
const {get}=vi.hoisted(()=>({get:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{get}}));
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
const index={account_id:'a',rows:[row,waiting],truncated:false,coverage:'saved_historical_results_only',
 qualified_count:0,connected_strategies:['Intraday'],market_wide:false};
beforeEach(()=>{get.mockReset();get.mockResolvedValue(index);});
afterEach(cleanup);

it('filters actual archived results without labeling unknown classes as stocks or indices',async()=>{
 const {rerender}=render(<PcrSavedOpportunities account="a" strategy="All"/>);
 fireEvent.click(screen.getByRole('button',{name:'Load saved opportunities'}));
 await screen.findByText(/1 matching \/ 2 loaded/);
 expect(screen.getByText('100 CE')).toBeTruthy();
 fireEvent.click(screen.getByLabelText('Include WAIT'));
 expect(screen.getByText(/2 matching \/ 2 loaded/)).toBeTruthy();
 expect(screen.getByText(/WAIT · Original gate failed/)).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Stocks'}));
 expect(screen.getByText(/0 matching \/ 2 loaded/)).toBeTruthy();
 fireEvent.click(screen.getByRole('button',{name:'Unknown class'}));
 expect(screen.getByText(/2 matching \/ 2 loaded/)).toBeTruthy();
 rerender(<PcrSavedOpportunities account="a" strategy="BTST"/>);
 expect(screen.getByText('BTST publication adapter not connected.')).toBeTruthy();
 expect(screen.getByText(/0 matching \/ 2 loaded/)).toBeTruthy();
});
it('rejects mixed account evidence and qualified or live records',async()=>{
 get.mockResolvedValue({...index,rows:[{...row,request:{...request,account_id:'b'}}]});
 render(<PcrSavedOpportunities account="a" strategy="All"/>);
 fireEvent.click(screen.getByRole('button',{name:'Load saved opportunities'}));
 await screen.findByRole('alert');
 expect(screen.queryByText('100 CE')).toBeNull();
 get.mockResolvedValue({...index,rows:[{...row,live:true}]});
 fireEvent.click(screen.getByRole('button',{name:'Load saved opportunities'}));
 await screen.findByRole('alert');
 expect(screen.queryByText('100 CE')).toBeNull();
});
