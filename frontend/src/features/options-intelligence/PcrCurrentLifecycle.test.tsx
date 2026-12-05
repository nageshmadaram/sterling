import {cleanup,render,screen,fireEvent} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {CurrentLifecycleCard,validCurrentLifecycle,type CurrentLifecycle} from './PcrCurrentLifecycle';

const t=1794889800000;
const row:CurrentLifecycle={version:'pcr-foreground-lifecycle-v1',state:'sampled_holding',reason:'Later displayed-depth hypothetical entry',
 underlying:'NIFTY',exchange:'NFO',expiry:'2026-11-26',strike:100,side:'call',symbol:'CALL',quantity:50,
 decision_ms:t,quote_ms:t+2000,available_ms:t+2100,spot_at_signal:100,spot:102,
 entry_reference:8.2,max_entry:9,displayed_buy_vwap:8.2,displayed_sell_vwap:8,
 entry_ms:t+2100,exit_ms:null,entry_debit:410,exit_credit:null,sampled_net_pnl:null,last_mark_net_pnl:-20,
 mfe_rupees:-20,mae_rupees:-20,stop_reference:6.4,target_reference:9.4,trail_reference:null,
 actual_net_pnl:null,qualified:false,live_entry_authorized:false,atomic_fill_verified:false,receipt_causality_verified:false,
 events:[{state:'watching',available_ms:t},{state:'sampled_holding',available_ms:t+2100}]};
afterEach(cleanup);
it('shows explicit sampled state and expanded entry references, never a real fill',()=>{
 expect(validCurrentLifecycle(row,row,t+2200)).toBe(true);
 render(<CurrentLifecycleCard x={row} now={t+2200}/>);
 expect(screen.getByText('100 CE')).toBeTruthy();
 expect(screen.getByText(/sampled holding/)).toBeTruthy();
 fireEvent.click(screen.getByText('100 CE').closest('summary')!);
 expect(screen.getByRole('img',{name:'Hypothetical premium levels'})).toBeTruthy();
 expect(screen.getByText('ENTRY')).toBeTruthy();
 expect(screen.getByText('Actual P&L')).toBeTruthy();
});
it('rejects mismatched scope, actual P&L, premature exits and fake completion',()=>{
 const now=t+2200;
 expect(validCurrentLifecycle(row,{...row,underlying:'OTHER'},now)).toBe(false);
 expect(validCurrentLifecycle({...row,actual_net_pnl:10} as unknown as CurrentLifecycle,row,now)).toBe(false);
 expect(validCurrentLifecycle({...row,state:'sampled_closed'},row,now)).toBe(false);
 expect(validCurrentLifecycle({...row,sampled_net_pnl:10},row,now)).toBe(false);
});
