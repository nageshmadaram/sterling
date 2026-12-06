import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {PcrLifecycleCard,validLifecycle} from './PcrLifecycle';

const t=1794889800000;
const decision={status:'candidate',selected_strike:100};
const result={
 version:'pcr-continuation-lifecycle-v1',qualified:false as const,live_entry_authorized:false as const,
 receipt_causality_verified:false as const,performance_verified:false as const,decision,
 setup_state:'RESEARCH_CANDIDATE' as const,sampled_state:'sampled_closed' as const,reason:'observed_target',
 events:[{state:'sampled_entry',source_ms:t+1000,reason:'Hypothetical entry'}],
 card:{underlying:'NIFTY',exchange:'NFO',expiry:'2026-11-26',strike:100,side:'call' as const,symbol:'FIXTURECE',
 quantity:50,signal_ms:t,quote_ms:t+2000,spot_at_signal:99,spot_at_last_observation:102,
 ltp:10,bid:10,ask:10.2,entry_reference:8.2,max_entry:12,entry_vwap:8.2,exit_vwap:10,cost_rupees:10,
 stop_reference:6.4,target_reference:9.4,trail_reference:null},
 actual_net_pnl:null,sampled_net_pnl:80,last_mark_net_pnl:80,mfe_rupees:80,mae_rupees:-20,
 entry_ms:t+1000,exit_ms:t+2000,entry_debit:410,exit_credit:500,
};
const req={account_id:'a',underlying:'NIFTY',exchange:'NFO',expiry:'2026-11-26',cost_rupees:10};
const ids=['1'.repeat(64),'2'.repeat(64)];
const reply={account_id:'a',underlying:'NIFTY',exchange:'NFO',request:req,later_snapshot_ids:ids,result};
afterEach(cleanup);
it('keeps entry and exit references outside the compact summary',()=>{
 const {container}=render(<PcrLifecycleCard result={result}/>);
 const details=container.querySelector('details')!,summary=details.querySelector('summary')!;
 expect(details.open).toBe(false);
 expect(summary.textContent).toContain('NIFTY');
 expect(summary.textContent).toContain('+1.80');
 expect(summary.textContent).not.toContain('ENTRY');
 expect(summary.textContent).not.toContain('at signal');
 fireEvent.click(summary);
 expect(parseFloat((container.querySelector('[data-entry=true]') as HTMLElement).style.left)).toBeCloseTo(60);
 expect(screen.getAllByText('Observation data unavailable.')).toHaveLength(7);
 expect(screen.getByText('Actual P&L')).toBeTruthy();
 expect(screen.getByText(/T2 unavailable/)).toBeTruthy();
});
it('rejects changed scope, rules, decision and archive range',()=>{
 expect(validLifecycle(reply,req,decision,ids)).toBe(true);
 expect(validLifecycle({...reply,account_id:'b'},req,decision,ids)).toBe(false);
 expect(validLifecycle({...reply,request:{...req,cost_rupees:11}},req,decision,ids)).toBe(false);
 expect(validLifecycle(reply,req,{...decision,selected_strike:105},ids)).toBe(false);
 expect(validLifecycle({...reply,later_snapshot_ids:ids.slice(1)},req,decision,ids)).toBe(false);
});
it('refuses to render a completed outcome without a later exit',()=>{
 expect(validLifecycle({...reply,result:{...result,exit_ms:result.entry_ms}},req,decision,ids)).toBe(false);
 expect(validLifecycle({...reply,result:{...result,sampled_state:'incomplete'}},req,decision,ids)).toBe(false);
});
