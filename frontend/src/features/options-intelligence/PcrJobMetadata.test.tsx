import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {PcrJobMetadata,validJobMetadata,type JobMetadata} from './PcrJobMetadata';
const {get}=vi.hoisted(()=>({get:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{get}}));
afterEach(()=>{cleanup();get.mockReset();});
const t=1794889800000;
const m:JobMetadata={version:'pcr-job-metadata-v1',account_id:'a',kind:'universe_sweep',job_id:'a'.repeat(32),
 started_ms:t,updated_ms:t+120001,planned:33,checkpointed:4,state:'interrupted',ended_ms:t+120001,
 automatic_restart:false,contains_market_data:false};
it('renders recovered counts without current signal cards',async()=>{
 get.mockResolvedValue({account_id:'a',kind:'universe_sweep',metadata:m});
 render(<PcrJobMetadata account="a" kind="universe_sweep"/>);
 fireEvent.click(screen.getByRole('button',{name:'Check saved scan progress'}));
 await screen.findByText(/4\/33 checkpointed scopes/);
 expect(screen.getByText(/uncheckpointed work is unknown/)).toBeTruthy();
 expect(get).toHaveBeenCalledWith('/api/v1/kite/research-workspace/pcr/job-metadata?account_id=a&kind=universe_sweep');
});
it('rejects wrong scope, impossible progress or auto-resume claim',()=>{
 expect(validJobMetadata(m,'a','universe_sweep')).toBe(true);
 expect(validJobMetadata(m,'b','universe_sweep')).toBe(false);
 expect(validJobMetadata(m,'a','stream_repeat')).toBe(false);
 expect(validJobMetadata({...m,state:'completed'},'a','universe_sweep')).toBe(false);
 expect(validJobMetadata({...m,checkpointed:34},'a','universe_sweep')).toBe(false);
 expect(validJobMetadata({...m,automatic_restart:true} as unknown as JobMetadata,'a','universe_sweep')).toBe(false);
});
