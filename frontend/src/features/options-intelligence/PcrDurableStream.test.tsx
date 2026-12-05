import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {PcrDurableStream,validStreamCycle} from './PcrDurableStream';
const {post}=vi.hoisted(()=>({post:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{post}}));
const reply={version:'pcr-durable-stream-cycle-v1',account_id:'a',capture_id:'a'.repeat(32),state:'completed' as const,
 enrolled:2,saved:2,results:[{id:'a'.repeat(64),underlying:'AXISBANK',expiry:'2026-12-29',status:'candidate' as const},
 {id:'b'.repeat(64),underlying:'AXISBANK',expiry:'2026-12-29',status:'wait' as const}],
 qualified:false as const,live_entry_authorized:false as const,actual_net_pnl:null,provider_entitlement_verified:false as const,
 market_wide:false as const,new_subscriptions:0 as const,exchange_sequence_verified:false as const,automatic_restart:false as const};
afterEach(()=>{cleanup();post.mockReset();});
it('requests approved capture and refreshes saved cards after a complete scoped reply',async()=>{
 post.mockResolvedValue(reply);const refresh=vi.fn();
 render(<PcrDurableStream account="a" onSaved={refresh}/>);
 fireEvent.click(screen.getByRole('button',{name:'Run approved durable stream cycle'}));
 await screen.findByText(/2\/2 saved research results/);
 expect(post).toHaveBeenCalledWith('/api/v1/kite/research-workspace/pcr/durable-stream-cycle',{account_id:'a'});
 expect(refresh).toHaveBeenCalledTimes(1);
});
it('rejects account mismatch, partial coverage, duplicate IDs and false qualification',()=>{
 expect(validStreamCycle(reply,'a')).toBe(true);
 expect(validStreamCycle(reply,'b')).toBe(false);
 expect(validStreamCycle({...reply,saved:1},'a')).toBe(false);
 expect(validStreamCycle({...reply,results:[reply.results[0],reply.results[0]]},'a')).toBe(false);
 expect(validStreamCycle({...reply,qualified:true} as unknown as typeof reply,'a')).toBe(false);
});
