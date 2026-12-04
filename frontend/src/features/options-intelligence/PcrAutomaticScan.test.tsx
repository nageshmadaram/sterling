import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {PcrAutomaticScan,validAutomaticJob} from './PcrAutomaticScan';
const {post,get}=vi.hoisted(()=>({post:vi.fn(),get:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{post,get}}));
const t=1794889800000;
const job={version:'pcr-automatic-scan-v1',account_id:'a',job_id:'a'.repeat(32),state:'completed' as const,reason:null,
 started_ms:t,ended_ms:t+100, enrolled:1,rows:[{underlying:'NIFTY',exchange:'NFO',expiry:'2026-11-26',mode:'continuation',
 observations:3,state:'wait' as const,reason:'No eligible candidate',card:null,evaluated_ms:t+100}],
 market_wide:false as const,qualified:false as const,live_entry_authorized:false as const,provider_capacity_verified:false as const,
 performance_verified:false as const,retention:'transient_memory_only' as const,automatic_restart:false as const};
afterEach(()=>{cleanup();post.mockReset();get.mockReset();});
it('starts only approved account plans and renders explicit coverage',async()=>{
 post.mockResolvedValue(job);
 render(<PcrAutomaticScan account="a"/>);
 fireEvent.click(screen.getByRole('button',{name:'Start approved scan'}));
 await screen.findByText('No eligible candidate');
 expect(post).toHaveBeenCalledWith('/api/v1/kite/research-workspace/pcr/automatic-scan',{account_id:'a'});
 expect(screen.getByText(/1 enrolled plans/)).toBeTruthy();
});
it('rejects wrong account and unsafe results',()=>{
 expect(validAutomaticJob(job,'a')).toBe(true);
 expect(validAutomaticJob(job,'b')).toBe(false);
 expect(validAutomaticJob({...job,market_wide:true} as unknown as typeof job,'a')).toBe(false);
 expect(validAutomaticJob({...job,rows:[{...job.rows[0],state:'candidate'}]} as unknown as typeof job,'a')).toBe(false);
});
