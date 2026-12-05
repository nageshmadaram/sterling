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

it('uses discovered page identity and displays unscanned coverage',async()=>{
 const u={universe_id:'c'.repeat(64),market_date:'2026-11-17',listed_families:3,eligible_families:2,excluded_families:1,
  unidentified_option_rows:0,page_index:0,page_count:2,page_size:1,selected_families:1,not_enrolled_this_job:1,
  market_wide:false as const,provider_capacity_verified:false as const,
  excluded:[{underlying:'OTHER',exchange:'NFO',instrument_class:'stock',reason:'Outside approved registry'}]};
 const first={...job,universe_coverage:u};
 expect(validAutomaticJob(first,'a')).toBe(true);
 expect(validAutomaticJob({...first,universe_coverage:{...u,not_enrolled_this_job:0}},'a')).toBe(false);
 post.mockResolvedValueOnce(first).mockResolvedValueOnce({...job,universe_coverage:{...u,page_index:1}});
 render(<PcrAutomaticScan account="a"/>);
 fireEvent.click(screen.getByRole('button',{name:'Discover and scan first approved page'}));
 await screen.findByText(/outside this page: 1/);
 fireEvent.click(screen.getByRole('button',{name:'Scan next discovered page'}));
 expect(post.mock.calls[1][1]).toEqual({account_id:'a',page_index:1,expected_universe_id:u.universe_id});
});


it("blocks immediate next-page requests during the server cooldown",async()=>{
 const now=Date.now();
 const u={universe_id:"c".repeat(64),market_date:"2026-11-17",listed_families:2,eligible_families:2,excluded_families:0,
  unidentified_option_rows:0,page_index:0,page_count:2,page_size:1,selected_families:1,not_enrolled_this_job:1,
  market_wide:false as const,provider_capacity_verified:false as const,excluded:[]};
 post.mockResolvedValue({...job,started_ms:now-1000,ended_ms:now,universe_coverage:u});
 render(<PcrAutomaticScan account="a"/>);
 fireEvent.click(screen.getByRole("button",{name:"Discover and scan first approved page"}));
 await screen.findByText(/Next scan available in/);
 const next=screen.getByRole("button",{name:"Scan next discovered page"}) as HTMLButtonElement;
 expect(next.disabled).toBe(true);
 fireEvent.click(next);
 expect(post).toHaveBeenCalledTimes(1);
});

it('starts one server sweep and displays cumulative coverage beyond one page',async()=>{
 const rows=Array.from({length:33},(_,i)=>({...job.rows[0],underlying:'STOCK'+i}));
 const coverage={universe_id:'d'.repeat(64),market_date:'2026-11-17',listed_families:34,eligible_families:33,
  excluded_families:1,unidentified_option_rows:0,selected_families:33,market_wide:false as const,
  provider_capacity_verified:false as const,excluded:[{underlying:'OTHER',exchange:'NFO',instrument_class:'stock',reason:'No paired expiry'}]};
 const sweep={...job,enrolled:33,rows,sweep_coverage:coverage};
 expect(validAutomaticJob(sweep,'a')).toBe(true);
 expect(validAutomaticJob({...sweep,sweep_coverage:{...coverage,selected_families:32}},'a')).toBe(false);
 expect(validAutomaticJob({...sweep,sweep_coverage:null},'a')).toBe(false);
 expect(validAutomaticJob({...sweep,rows:[{...rows[0],state:'incomplete'},...rows.slice(1)]} as unknown as typeof sweep,'a')).toBe(false);
 post.mockResolvedValue(sweep);
 render(<PcrAutomaticScan account="a"/>);
 fireEvent.click(screen.getByRole('button',{name:'Scan all eligible scopes on server'}));
 await screen.findByText(/Evaluated 33\/33 eligible scopes/);
 expect(post).toHaveBeenCalledWith('/api/v1/kite/research-workspace/pcr/universe-scan',{account_id:'a',scan_all:true});
 expect((screen.getByRole('button',{name:'Scan next discovered page'}) as HTMLButtonElement).disabled).toBe(true);
});
