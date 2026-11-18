import {act,cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {ResearchWorkspace} from './ResearchWorkspace';
import {validWorkspace,type Workspace} from './types';
const mocks=vi.hoisted(()=>({get:vi.fn(),post:vi.fn(),delete:vi.fn(),exchanges:['NFO','BFO']}));
vi.mock('../../utils/api',()=>({api:{get:mocks.get,post:mocks.post,delete:mocks.delete}}));
vi.mock('../../hooks/useKiteExchanges',()=>({useKiteExchanges:()=>mocks.exchanges}));
let client:QueryClient;
let data:Workspace;
const snapshot=(id:string,asof_ms:number)=>({id,asof_ms,kind:'chain' as const,underlying:'NIFTY',exchange:'NFO' as const,source:'authenticated_broker_research_chain',coverage:'returned_strikes_only',spot:100,expiries:[{expiry:'2099-11-26',call_oi:100,put_oi:200,pcr:2,rows:[{strike:100,call_oi:100,put_oi:200,call_iv:20,put_iv:null}]}]});
beforeEach(()=>{
  client=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}});
  data={account_id:'a',underlying:'NIFTY',snapshots:[snapshot('one',Date.now()-10000),snapshot('two',Date.now())],snapshot_count:2,returned_limit:200,coverage:'captured_observations_only_no_backfill_or_interpolation'};
  mocks.get.mockReset().mockImplementation(async()=>structuredClone(data));mocks.post.mockReset().mockResolvedValue({account_id:'a'});mocks.delete.mockReset().mockResolvedValue({account_id:'a'});mocks.exchanges=['NFO','BFO'];
});
afterEach(()=>{cleanup();client.clear();vi.useRealTimers();vi.restoreAllMocks();});
const mount=(accountId='a')=>render(<QueryClientProvider client={client}><ResearchWorkspace accountId={accountId}/></QueryClientProvider>);
async function load(){fireEvent.click(screen.getByRole('button',{name:'Load saved research'}));await screen.findByText(/2 stored observations/);}
it('does not read or capture automatically and replays without provider calls',async()=>{
  mount();expect(mocks.get).not.toHaveBeenCalled();expect(mocks.post).not.toHaveBeenCalled();await load();
  fireEvent.click(screen.getByRole('button',{name:'Previous observation'}));
  expect(screen.getByLabelText('Observation')).toHaveValue('one');
  fireEvent.click(screen.getByRole('button',{name:'Next observation'}));expect(screen.getByLabelText('Observation')).toHaveValue('two');
  fireEvent.change(screen.getByLabelText('History measure'),{target:{value:'put_iv'}});
  expect(screen.getByText(/At least two valid same-expiry observations/)).toBeTruthy();
  expect(mocks.get).toHaveBeenCalledTimes(1);expect(mocks.post).not.toHaveBeenCalled();
});
it('captures from server using only scope, never posts browser snapshot values',async()=>{
  mount();fireEvent.click(screen.getByRole('button',{name:'Capture OI / IV observation'}));
  await screen.findByText(/Verified observation saved/);
  expect(mocks.post).toHaveBeenCalledWith('/api/v1/kite/research-workspace/capture',{account_id:'a',underlying:'NIFTY',exchange:'NFO',kind:'chain'});
});
it('account changes reject late capture results and clear the old history',async()=>{
  let resolve!:(v:unknown)=>void;mocks.post.mockImplementation(()=>new Promise(done=>{resolve=done;}));
  const view=mount();fireEvent.click(screen.getByRole('button',{name:'Capture OI / IV observation'}));
  view.rerender(<QueryClientProvider client={client}><ResearchWorkspace accountId="b"/></QueryClientProvider>);
  await act(async()=>resolve({account_id:'a'}));
  expect(screen.queryByText('Verified observation saved.')).toBeNull();expect(mocks.get).not.toHaveBeenCalled();
});
it('refuses another account in network and cached envelopes',async()=>{
  data.account_id='b';mount();fireEvent.click(screen.getByRole('button',{name:'Load saved research'}));
  await screen.findByRole('alert');expect(screen.queryByLabelText('Observation')).toBeNull();
  expect(validWorkspace(data,'a','NIFTY')).toBe(false);
});
it('disables new provider captures when venue is disabled but allows saved research',async()=>{
  mocks.exchanges=['BFO'];mount();
  expect(screen.getByRole('button',{name:'Capture futures curve'})).toBeDisabled();await load();
  expect(screen.getByLabelText('Observation')).toBeTruthy();expect(mocks.post).not.toHaveBeenCalled();
});
it('preserves missing reported IV as unavailable',async()=>{mount();await load();expect(screen.getAllByText('Unavailable').length).toBeGreaterThan(0);});
it('rejects malformed or negative-IV cached observations without rendering derived studies',()=>{
  const malformed=structuredClone(data);(malformed.snapshots[0] as typeof malformed.snapshots[0]&{expiries:{rows:{call_iv:number}[]}[]}).expiries[0].rows[0].call_iv=-1;
  expect(validWorkspace(malformed,'a','NIFTY')).toBe(false);
  expect(validWorkspace({...data,snapshots:[null]},'a','NIFTY')).toBe(false);
});
it('inspects the exact owned screener record even when it is older than the displayed page',async()=>{
  const archived=snapshot('archived',Date.now()-100000);
  mocks.get.mockImplementation(async(path:string)=>path.includes('/screen?')?{account_id:'a',rows:[{...archived,expiries:archived.expiries}]}:path.includes('/observation/archived?')?{account_id:'a',snapshot:archived}:structuredClone(data));
  mount();await load();fireEvent.click(screen.getByRole('button',{name:'Load saved F&O screener'}));
  fireEvent.click(await screen.findByRole('button',{name:'Inspect NIFTY 2099-11-26'}));
  await waitFor(()=>expect(screen.getByLabelText('Observation')).toHaveValue('archived'));
  expect(screen.getByText(/selected recorded observation is shown alongside/)).toBeTruthy();
  expect(mocks.post).not.toHaveBeenCalled();
});
