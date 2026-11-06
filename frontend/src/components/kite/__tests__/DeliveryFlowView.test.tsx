import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {DeliveryFlowView,deliveryStages,validDelivery,type DeliverySnapshot} from '../DeliveryFlowView';

const mock=vi.hoisted(()=>({get:vi.fn(),post:vi.fn(),put:vi.fn(),delete:vi.fn()}));
vi.mock('../../../utils/api',()=>({api:mock}));
const SHA='a'.repeat(40),HEAD='b'.repeat(40);
let client:QueryClient;
export function sampleDelivery():DeliverySnapshot{
 return {repository:'nageshmadaram/sterling',connection:{connected:true,configured:true,needs_reconnect:false,error:null},github_error:null,
  github:{inventory:{main_sha:SHA,pull_requests:[{number:541,title:'Live delivery view',head_sha:HEAD,url:'https://github.com/nageshmadaram/sterling/pull/541'}]},
   recent:[{number:540,title:'Compatible frontend publication',head_sha:HEAD,merge_sha:SHA,merged_at:'2026-11-06T10:00:00Z',state:'merged',url:'https://github.com/nageshmadaram/sterling/pull/540'}],
   checks:{[SHA]:[{name:'Travis CI - Pull Request',provider:'travis-ci',status:'queued',conclusion:null,execution:'unknown',url:'https://app.travis-ci.com/github/nageshmadaram/sterling/builds/1'}]},
   fetched_at:new Date().toISOString(),stale:false,required_checks:[],policy_scope:'branch protection only'},
  runtime:{observed_at:new Date().toISOString(),supervisor_fresh:true,target_sha:SHA,build_ready:true,update_pending:false,blocker:null,backend_sha:'c'.repeat(40),dev_mode:'published_alias',
   sites:[{id:'local',url:'http://127.0.0.1:5180',sha:SHA,verified:true},{id:'dev',url:'http://127.0.0.1:5174',sha:SHA,verified:true},{id:'cloudflare',url:'https://current-tunnel.trycloudflare.com',sha:SHA,verified:true}]}};
}
const view=()=>render(<QueryClientProvider client={client}><DeliveryFlowView/></QueryClientProvider>);
beforeEach(()=>{
 localStorage.clear();client=new QueryClient({defaultOptions:{queries:{retry:false}}});
 mock.get.mockReset();mock.post.mockReset();mock.put.mockReset();mock.delete.mockReset();
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/delivery-view')?sampleDelivery():{connected:true,configured:true,can_configure:true,error:null}));
});
afterEach(()=>{cleanup();client.clear();vi.restoreAllMocks();});

it('shows independently observed running locations and persists both layout choices',async()=>{
 view();await screen.findByText('All 3 verified');
 expect(screen.getByText('current-tunnel.trycloudflare.com ↗')).toHaveAttribute('href','https://current-tunnel.trycloudflare.com');
 expect(screen.getByText('Alias → local app')).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'↕ Vertical'}));
 expect(screen.getByRole('button',{name:'↕ Vertical'})).toHaveAttribute('aria-pressed','true');
 expect(localStorage.getItem('sterling.delivery-layout')).toBe('vertical');
 expect(screen.getByLabelText('Vertical delivery diagram')).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'↔ Horizontal'}));
 expect(screen.getByLabelText('Horizontal delivery diagram; scroll to see all stages')).toBeVisible();
});

it('never attributes the published main build to an open PR with a different head',async()=>{
 view();await screen.findByText('All 3 verified');
 fireEvent.change(screen.getByRole('combobox',{name:'Follow'}),{target:{value:'541'}});
 expect(screen.getByText('Awaiting merge')).toBeVisible();
 expect(screen.queryByText('All 3 verified')).toBeNull();
 expect(screen.getByText('No matching build')).toBeVisible();
 const nodes=screen.getByRole('list',{name:'Delivery stages'});
 expect(within(nodes).getByText('Not verified')).toBeVisible();
});

it('keeps queued checks stationary and only animates reported running work',()=>{
 const data=sampleDelivery();
 expect(deliveryStages(data,'main').find(n=>n.id==='ci')?.status).toBe('pending');
 data.github!.checks[SHA]![0].status='in_progress';
 expect(deliveryStages(data,'main').find(n=>n.id==='ci')?.status).toBe('active');
 data.github!.stale=true;
 expect(deliveryStages(data,'main').find(n=>n.id==='ci')?.status).toBe('unknown');
});

it('shows startup failure and scope of advisory checks without inventing test failures',async()=>{
 const data=sampleDelivery();data.github!.checks[SHA]=[{name:'Work record',provider:'github-actions',status:'completed',conclusion:'failure',execution:'not_started',url:null}];
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/delivery-view')?data:{connected:true,configured:true}));
 view();await screen.findByText('Failures recorded');
 fireEvent.click(screen.getByText('Checks, policy and what is not observed'));
 expect(screen.getByText('Runner did not start')).toBeVisible();
 expect(screen.getByText(/additional repository rulesets may still apply/)).toBeVisible();
});

it('shows unknown repository stages when GitHub is not connected, keeping runtime evidence separate',async()=>{
 const data=sampleDelivery();data.github=null;data.connection.connected=false;
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/delivery-view')?data:{connected:false,configured:false,can_configure:true}));
 view();await screen.findByText('GitHub not connected · repository stages unknown');
 expect(screen.queryByText('All 3 verified')).toBeNull();
 expect(screen.getByRole('button',{name:'Connect GitHub ↗'})).toBeDisabled();
 fireEvent.click(screen.getByText('Need to create a GitHub App?'));
 expect(screen.getByRole('link',{name:'Create a GitHub App ↗'})).toHaveAttribute('href','https://github.com/settings/apps/new');
 expect(screen.getByLabelText('GitHub App client ID')).toBeVisible();
});

it('opens the fixed GitHub approval page and shows only the user code',async()=>{
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/delivery-view')?sampleDelivery():{connected:false,configured:true,can_configure:false}));
 mock.post.mockResolvedValue({state:'pending',user_code:'ABCD-EFGH',verification_uri:'https://github.com/login/device',interval:5,expires_at:Date.now()/1000+900});
 const opened=vi.spyOn(window,'open').mockReturnValue(null);
 view();await screen.findByRole('button',{name:'Connect GitHub ↗'});
 await waitFor(()=>expect(screen.getByRole('button',{name:'Connect GitHub ↗'})).toBeEnabled());
 fireEvent.click(screen.getByRole('button',{name:'Connect GitHub ↗'}));
 expect(await screen.findByText('ABCD-EFGH')).toBeVisible();
 expect(opened).toHaveBeenCalledWith('https://github.com/login/device','_blank','noopener,noreferrer');
 expect(mock.post).toHaveBeenCalledWith('/api/v1/ops/github-connection/start');
 expect(document.querySelector('input[type=password]')).toBeNull();
});

it('does not present an old snapshot as currently verified publication',async()=>{
 const data=sampleDelivery();data.runtime.observed_at=new Date(Date.now()-120_000).toISOString();
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/delivery-view')?data:{connected:true,configured:true}));
 view();await screen.findByText(/last snapshot, refresh unavailable/);
 expect(screen.queryByText('All 3 verified')).toBeNull();
 expect(screen.getAllByText('Not currently verified')).toHaveLength(3);
});

it('rejects external/local address confusion and malformed check data',()=>{
 const data=sampleDelivery();expect(validDelivery(data)).toBe(true);
 data.runtime.sites[2].url='https://invalid.test';expect(validDelivery(data)).toBe(false);
 data.runtime.sites[2].url='http://127.0.0.1:8000';expect(validDelivery(data)).toBe(false);
 const bad=sampleDelivery();bad.github!.checks[SHA]='wrong' as never;expect(validDelivery(bad)).toBe(false);
});


it('requires exact publisher proof for compatibility instead of inferring it from matching sites',()=>{
 const data=sampleDelivery();
 const gate=()=>deliveryStages(data,'main').find(n=>n.id==='gate');
 expect(gate()?.status).toBe('unknown');
 data.runtime.compatibility_proof={status:'verified',method:'immutable_source',frontend_sha:SHA,backend_sha:data.runtime.backend_sha!,verified_at_ms:Date.now()};
 expect(validDelivery(data)).toBe(true);
 expect(gate()?.status).toBe('verified');
 expect(deliveryStages(data,'541').find(n=>n.id==='gate')?.status).toBe('unknown');
 data.runtime.backend_sha=HEAD;expect(gate()?.status).toBe('unknown');
 data.runtime.compatibility_proof.method='unverified';expect(validDelivery(data)).toBe(false);
});


it('lets a delegated user save their own public Client ID and then connect',async()=>{
 let configured=false;
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/delivery-view')?sampleDelivery():{connected:false,configured,can_configure:true,access_allowed:true}));
 mock.put.mockImplementation(async()=>{configured=true;return {configured:true};});
 view();const input=await screen.findByLabelText('GitHub App client ID');
 fireEvent.change(input,{target:{value:'Iv1.syntheticClient'}});
 fireEvent.click(screen.getByRole('button',{name:'Save client ID'}));
 expect(await screen.findByText(/Client ID saved for your account/)).toBeVisible();
 expect(mock.put).toHaveBeenCalledWith('/api/v1/ops/github-connection/config',{client_id:'Iv1.syntheticClient'});
 await waitFor(()=>expect(screen.getByRole('button',{name:'Connect GitHub ↗'})).toBeEnabled());
});

it('shows revoked access without exposing a configuration form or sign-in action',async()=>{
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/delivery-view')?sampleDelivery():{connected:false,configured:false,can_configure:false,access_allowed:false}));
 view();await screen.findByText(/GitHub connection access is not enabled/);
 expect(screen.queryByLabelText('GitHub App client ID')).toBeNull();
 expect(screen.queryByRole('button',{name:'Connect GitHub ↗'})).toBeNull();
});


it('places manual continuation inside the CI step in both flow orientations',async()=>{
 view();await screen.findByText('All 3 verified');
 fireEvent.change(screen.getByRole('combobox',{name:'Follow'}),{target:{value:'541'}});
 const ci=screen.getByText('CI checks').closest('li')!;
 const continuation=within(ci).getByText('Continue manually');
 expect(continuation.closest('details')).toHaveClass('delivery-ci-action');
 expect(screen.getByRole('list',{name:'Delivery stages'})).toContainElement(continuation);
 fireEvent.click(continuation);
 expect(within(ci).getByText(/requires the administrator/)).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'↕ Vertical'}));
 expect(screen.getByLabelText('Vertical delivery diagram')).toContainElement(continuation);
});
