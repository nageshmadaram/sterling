import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {PcrDurableStream,validStreamCycle,validStreamJob} from './PcrDurableStream';
const {post,get}=vi.hoisted(()=>({post:vi.fn(),get:vi.fn()}));
vi.mock('../../utils/api',()=>({api:{post,get}}));
const reply={version:'pcr-durable-stream-cycle-v1',account_id:'a',capture_id:'a'.repeat(32),state:'completed' as const,
 enrolled:2,saved:2,results:[{id:'a'.repeat(64),underlying:'AXISBANK',expiry:'2026-12-29',status:'candidate' as const},
 {id:'b'.repeat(64),underlying:'AXISBANK',expiry:'2026-12-29',status:'wait' as const}],
 qualified:false as const,live_entry_authorized:false as const,actual_net_pnl:null,provider_entitlement_verified:false as const,
 market_wide:false as const,new_subscriptions:0 as const,exchange_sequence_verified:false as const,automatic_restart:false as const};
afterEach(()=>{cleanup();post.mockReset();get.mockReset();});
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

const repeat={version:'pcr-stream-job-v1',account_id:'a',job_id:'b'.repeat(32),state:'running' as const,
 reason:null,planned:2,completed:0,captures:[],stop_requested:false,qualified:false as const,
 live_entry_authorized:false as const,market_wide:false as const,automatic_restart:false as const,status_retention:'process_local' as const};
it('starts a server-side repeat and requests cooperative stop for the same job',async()=>{
 post.mockResolvedValueOnce(repeat).mockResolvedValueOnce({...repeat,stop_requested:true});
 render(<PcrDurableStream account="a" onSaved={vi.fn()}/>);
 fireEvent.click(screen.getByRole('button',{name:'Start approved stream repeat'}));
 await screen.findByText(/0\/2 cycles/);
 fireEvent.click(screen.getByRole('button',{name:'Stop after current capture'}));
 await screen.findByText(/stop requested/);
 expect(post.mock.calls[0]).toEqual(['/api/v1/kite/research-workspace/pcr/durable-stream-job',{account_id:'a'}]);
 expect(post.mock.calls[1]).toEqual(['/api/v1/kite/research-workspace/pcr/durable-stream-job-stop',{account_id:'a',job_id:repeat.job_id}]);
});
it('reconnects to completed captures and rejects invalid coverage',async()=>{
 const done={...repeat,state:'completed' as const,completed:2,captures:[{capture_id:'1'.repeat(32),saved:2},{capture_id:'2'.repeat(32),saved:2}]};
 expect(validStreamJob(done,'a')).toBe(true);
 expect(validStreamJob(done,'b')).toBe(false);
 expect(validStreamJob({...done,completed:1},'a')).toBe(false);
 expect(validStreamJob({...done,captures:[done.captures[0],done.captures[0]]},'a')).toBe(false);
 const refresh=vi.fn();get.mockResolvedValue({account_id:'a',job:done});
 render(<PcrDurableStream account="a" onSaved={refresh}/>);
 fireEvent.click(screen.getByRole('button',{name:'Refresh stream repeat'}));
 await screen.findByText(/2\/2 cycles/);
 expect(refresh).toHaveBeenCalledTimes(1);
});

it('prevents new acquisitions when the landing scope is not authorized',()=>{
 render(<PcrDurableStream account="a" onSaved={vi.fn()} canStart={false} canRepeat={false}/>);
 const capture=screen.getByRole('button',{name:'Run approved durable stream cycle'});
 const repeat=screen.getByRole('button',{name:'Start approved stream repeat'});
 expect((capture as HTMLButtonElement).disabled).toBe(true);
 expect((repeat as HTMLButtonElement).disabled).toBe(true);
 fireEvent.click(capture);fireEvent.click(repeat);
 expect(post).not.toHaveBeenCalled();
});

it('reconnects to an existing Scalp job when the landing tab is opened',async()=>{
 get.mockResolvedValue({account_id:'a',job:{...repeat,completed:1,captures:[{capture_id:'1'.repeat(32),saved:2}]}});
 const refresh=vi.fn();
 render(<PcrDurableStream account="a" onSaved={refresh} autoReconnect/>);
 await screen.findByText(/1\/2 cycles/);
 expect(get).toHaveBeenCalledWith('/api/v1/kite/research-workspace/pcr/durable-stream-job?account_id=a');
 expect(refresh).toHaveBeenCalledTimes(1);
 expect(post).not.toHaveBeenCalled();
});
