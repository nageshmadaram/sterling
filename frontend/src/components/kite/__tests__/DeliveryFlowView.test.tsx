import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen,within,waitFor} from '@testing-library/react';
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

it('prepares admin setup without a fixed URL or a reader Kite requirement',async()=>{
 view();await screen.findByLabelText('GitHub App client ID');
 fireEvent.click(screen.getByText('Registration and installation checklist'));
 expect(screen.getByText(/A fixed Cloudflare URL is not needed/)).toBeVisible();
 expect(screen.getByText(/Readers can open the GitHub reports page without Kite access/)).toBeVisible();
 expect(screen.getByRole('button',{name:'Test & save shared connection'})).toBeDisabled();
 expect(mock.put).not.toHaveBeenCalled();
});

it.each(['success','failure'])('ignores an older file read after a new selection (%s)',async outcome=>{
 let finish!:(value:string)=>void,fail!:(reason:Error)=>void;
 const slow=new Promise<string>((resolve,reject)=>{finish=resolve;fail=reject;});
 mock.put.mockResolvedValue({configured:true});view();
 fireEvent.change(await screen.findByLabelText('GitHub App client ID'),{target:{value:'Iv1.syntheticClient'}});
 const file=screen.getByLabelText('GitHub App private-key file (.pem)');
 fireEvent.change(file,{target:{files:[{name:'old.pem',size:10,text:()=>slow}]}});
 fireEvent.change(file,{target:{files:[{name:'new.pem',size:10,text:async()=>'new-synthetic-key'}]}});
 const save=screen.getByRole('button',{name:'Test & save shared connection'});
 await waitFor(()=>expect(save).toBeEnabled());
 await act(async()=>{if(outcome==='success')finish('old-synthetic-key');else fail(Error('Old file read failed'));});
 expect(screen.queryByRole('alert')).toBeNull();fireEvent.click(save);
 await waitFor(()=>expect(mock.put).toHaveBeenCalledWith('/api/v1/ops/github-connection/config',{client_id:'Iv1.syntheticClient',private_key:'new-synthetic-key'}));
});

it('keeps both setup inputs fixed while the server tests the connection',async()=>{
 let finish!:(value:unknown)=>void;mock.put.mockImplementation(()=>new Promise(resolve=>{finish=resolve;}));
 view();const input=await screen.findByLabelText('GitHub App client ID');
 fireEvent.change(input,{target:{value:'Iv1.syntheticClient'}});
 const file=screen.getByLabelText('GitHub App private-key file (.pem)');
 fireEvent.change(file,{target:{files:[{name:'synthetic.pem',size:10,text:async()=>'synthetic-key'}]}});
 const save=screen.getByRole('button',{name:'Test & save shared connection'});
 await waitFor(()=>expect(save).toBeEnabled());fireEvent.click(save);
 expect(input).toBeDisabled();expect(file).toBeDisabled();
 await act(async()=>finish({configured:true}));
 expect(input).toBeEnabled();expect(screen.getByRole('button',{name:'Test & save shared connection'})).toBeDisabled();
});

it('rejects an empty key file without contacting GitHub',async()=>{
 view();await screen.findByLabelText('GitHub App client ID');
 fireEvent.change(screen.getByLabelText('GitHub App private-key file (.pem)'),{target:{files:[{name:'empty.pem',size:1,text:async()=>' '}]}});
 expect(await screen.findByRole('alert')).toHaveTextContent('The selected file is empty');
 expect(screen.getByRole('button',{name:'Test & save shared connection'})).toBeDisabled();expect(mock.put).not.toHaveBeenCalled();
});

it('discards an unfinished key read when setup permission is revoked',async()=>{
 let finish!:(value:string)=>void;const pending=new Promise<string>(resolve=>{finish=resolve;});
 view();await screen.findByLabelText('GitHub App client ID');
 fireEvent.change(screen.getByLabelText('GitHub App private-key file (.pem)'),{target:{files:[{name:'synthetic.pem',size:10,text:()=>pending}]}});
 await act(async()=>{client.setQueryData(['sterling-github-connection'],{connected:false,configured:false,can_configure:false,access_allowed:false});});
 await screen.findByText(/Ask your administrator to enable/);
 await act(async()=>finish('stale-synthetic-key'));
 await act(async()=>{client.setQueryData(['sterling-github-connection'],{connected:false,configured:false,can_configure:true,access_allowed:true});});
 fireEvent.change(await screen.findByLabelText('GitHub App client ID'),{target:{value:'Iv1.syntheticClient'}});
 expect(screen.getByRole('button',{name:'Test & save shared connection'})).toBeDisabled();expect(mock.put).not.toHaveBeenCalled();
});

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
 fireEvent.change(screen.getByRole('combobox',{name:'Follow PR delivery'}),{target:{value:'541'}});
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
 expect(screen.getByRole('button',{name:'Test & save shared connection'})).toBeDisabled();
 expect(screen.getByRole('link',{name:'Register a GitHub App ↗'})).toHaveAttribute('href','https://github.com/settings/apps/new');
 expect(screen.getByLabelText('GitHub App client ID')).toBeVisible();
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


it('gives readers shared evidence without sign-in or configuration controls',async()=>{
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/delivery-view')?sampleDelivery():{connected:true,configured:true,can_configure:false,can_merge:false,access_allowed:true}));
 view();await screen.findByText('GitHub connected · managed by admin');
 expect(screen.queryByLabelText('GitHub App client ID')).toBeNull();
 expect(screen.queryByRole('link',{name:'Register a GitHub App ↗'})).toBeNull();
 expect(screen.queryByRole('button',{name:/Connect GitHub/})).toBeNull();
 expect(mock.post).not.toHaveBeenCalled();
});

it('places manual continuation inside the CI step in both flow orientations',async()=>{
 view();await screen.findByText('All 3 verified');
 fireEvent.change(screen.getByRole('combobox',{name:'Follow PR delivery'}),{target:{value:'541'}});
 const ci=screen.getByText('CI checks').closest('li')!;
 const continuation=within(ci).getByText('Continue manually');
 expect(continuation.closest('details')).toHaveClass('delivery-ci-action');
 expect(screen.getByRole('list',{name:'Delivery stages'})).toContainElement(continuation);
 fireEvent.click(continuation);
 expect(within(ci).getByText(/only to the designated/)).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'↕ Vertical'}));
 expect(screen.getByLabelText('Vertical delivery diagram')).toContainElement(continuation);
});


it('shows revoked access without inviting users to register or configure GitHub',async()=>{
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/delivery-view')?sampleDelivery():{connected:false,configured:false,access_allowed:false,can_configure:false}));
 view();await screen.findByText(/Ask your administrator to enable/);
 expect(screen.queryByRole('link',{name:'Register a GitHub App ↗'})).toBeNull();
 expect(screen.queryByLabelText('GitHub App client ID')).toBeNull();
});

it('requires an admin Client ID and PEM, clears the file after failure, and shows retry',async()=>{
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/delivery-view')?sampleDelivery():{connected:false,configured:false,access_allowed:true,can_configure:true}));
 mock.put.mockRejectedValue(Error('Install this GitHub App on nageshmadaram/sterling'));
 view();const input=await screen.findByLabelText('GitHub App client ID');
 fireEvent.change(input,{target:{value:'123456'}});
 const save=screen.getByRole('button',{name:'Test & save shared connection'});
 expect(save).toBeDisabled();expect(screen.getByText(/Use the public Client ID beginning/)).toBeVisible();
 fireEvent.change(input,{target:{value:'Iv1.syntheticClient'}});
 fireEvent.change(screen.getByLabelText('GitHub App private-key file (.pem)'),{target:{files:[{name:'synthetic.pem',size:100,text:async()=>'synthetic-pem'}]}});
 await waitFor(()=>expect(save).toBeEnabled());fireEvent.click(save);
 expect(await screen.findByRole('alert')).toHaveTextContent('Install this GitHub App');
 expect(mock.put).toHaveBeenCalledWith('/api/v1/ops/github-connection/config',{client_id:'Iv1.syntheticClient',private_key:'synthetic-pem'});
 expect(input).toHaveValue('Iv1.syntheticClient');expect(save).toBeDisabled();
 expect(localStorage.getItem('private_key')).toBeNull();
});

it('lets the admin verify and save a shared connection without device approval',async()=>{
 mock.put.mockResolvedValue({configured:true});
 view();const input=await screen.findByLabelText('GitHub App client ID');
 fireEvent.change(input,{target:{value:'Iv1.syntheticClient'}});
 fireEvent.change(screen.getByLabelText('GitHub App private-key file (.pem)'),{target:{files:[{name:'synthetic.pem',size:100,text:async()=>'synthetic-pem'}]}});
 const save=screen.getByRole('button',{name:'Test & save shared connection'});
 await waitFor(()=>expect(save).toBeEnabled());fireEvent.click(save);
 expect(await screen.findByText(/Shared GitHub connection verified and saved/)).toBeVisible();
 expect(mock.post).not.toHaveBeenCalled();expect(input).toHaveValue('');expect(save).toBeDisabled();
});

it('shows retry when the connection API fails',async()=>{
 mock.get.mockImplementation((path:string)=>path.endsWith('/delivery-view')?Promise.resolve(sampleDelivery()):Promise.reject(Error('Connection storage is unavailable')));
 view();await screen.findByRole('button',{name:'Retry connection'});
 expect(screen.getByRole('alert')).toHaveTextContent('Connection storage is unavailable');
 expect(screen.queryByLabelText('GitHub App client ID')).toBeNull();
});
it('removes cached deployment locations after viewing permission is revoked',async()=>{
 client.setQueryData(['sterling-delivery-view'],sampleDelivery());view();await screen.findByText('All 3 verified');
 mock.get.mockImplementation((path:string)=>path.endsWith('/delivery-view')?Promise.reject(Object.assign(new Error('GitHub access revoked'),{status:403})):Promise.resolve({connected:false,configured:false,access_allowed:false,can_configure:false}));
 await client.invalidateQueries({queryKey:['sterling-delivery-view']});
 await waitFor(()=>expect(screen.queryByText('All 3 verified')).toBeNull());
 expect(screen.queryByText('current-tunnel.trycloudflare.com ↗')).toBeNull();
});


it('accepts only the exact SterlingHQ named Cloudflare hostname as a verified public site',()=>{
 const data=sampleDelivery();
 data.runtime.sites[2].url='https://www.sterlinghq.me';
 expect(validDelivery(data)).toBe(true);
 data.runtime.sites[2].url='https://www.sterlinghq.me.evil.invalid';
 expect(validDelivery(data)).toBe(false);
 data.runtime.sites[2].url='https://www.sterlinghq.me/path';
 expect(validDelivery(data)).toBe(false);
 data.runtime.sites[2].url='https://www.sterlinghq.me?token=abc';
 expect(validDelivery(data)).toBe(false);
});
