import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {GitHubMergePanel} from '../GitHubMergePanel';
const mock=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../../utils/api',()=>({api:mock}));
vi.mock('../ConfirmDialog',()=>({ConfirmDialog:({open,onConfirm,onCancel}:{open:boolean;onConfirm:()=>void;onCancel:()=>void})=>open?<div role="dialog"><button onClick={onConfirm}>Confirm merge</button><button onClick={onCancel}>Cancel</button></div>:null}));
const SHA='a'.repeat(40);
let client:QueryClient;
let review:{number:number;title:string;head_sha:string;can_merge:boolean;blockers:string[];requires_manual_ci:boolean;last_decision:null};
beforeEach(()=>{
 client=new QueryClient({defaultOptions:{queries:{retry:false}}});
 review={number:542,title:'GitHub controls',head_sha:SHA,can_merge:true,blockers:[],requires_manual_ci:true,last_decision:null};
 mock.get.mockReset();mock.post.mockReset();
 mock.get.mockImplementation((path:string)=>Promise.resolve(path.endsWith('/github-connection')?{connected:true,can_merge:true}:review));
 mock.post.mockResolvedValue({status:'merged',head_sha:SHA,merge_sha:'b'.repeat(40),manual_ci:true,reason:'CI account billing is unavailable'});
});
afterEach(()=>{cleanup();client.clear();});
const show=()=>render(<QueryClientProvider client={client}><GitHubMergePanel number={542} headSha={SHA}/></QueryClientProvider>);
it('requires explicit manual reason and confirmation, then submits the reviewed head exactly once',async()=>{
 show();fireEvent.click(await screen.findByRole('button',{name:'Review merge readiness'}));
 const submit=await screen.findByRole('button',{name:'Merge PR #542'});expect(submit).toBeDisabled();
 fireEvent.click(screen.getByRole('checkbox',{name:'Continue without passing advisory CI'}));
 fireEvent.change(screen.getByRole('textbox',{name:'Reason for manual continuation'}),{target:{value:'CI account billing is unavailable'}});
 expect(submit).toBeEnabled();fireEvent.click(submit);expect(mock.post).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Confirm merge'}));
 await waitFor(()=>expect(mock.post).toHaveBeenCalledTimes(1));
 expect(mock.post).toHaveBeenCalledWith('/api/v1/ops/github-merge/542',{expected_head_sha:SHA,manual_ci:true,reason:'CI account billing is unavailable'});
 expect(await screen.findByText(/Merged and verified/)).toBeVisible();
});
it('keeps required-check blockers in place despite manual selection',async()=>{
 review.can_merge=false;review.blockers=['Required check is not satisfied: Security'];show();
 fireEvent.click(await screen.findByRole('button',{name:'Review merge readiness'}));await screen.findByText(/Required check is not satisfied/);
 fireEvent.click(screen.getByRole('checkbox'));fireEvent.change(screen.getByRole('textbox'),{target:{value:'A long manual reason'}});
 expect(screen.getByRole('button',{name:'Merge PR #542'})).toBeDisabled();expect(mock.post).not.toHaveBeenCalled();
});
it('requires fresh review when the observed commit differs from the selected head',async()=>{
 review.head_sha='c'.repeat(40);show();fireEvent.click(await screen.findByRole('button',{name:'Review merge readiness'}));
 expect(await screen.findByText(/The commit changed/)).toBeVisible();expect(screen.getByRole('button',{name:'Merge PR #542'})).toBeDisabled();
});
it('never reports a failed or unknown outcome as merged',async()=>{
 review.requires_manual_ci=false;mock.post.mockRejectedValue(Error('unknown outcome'));show();
 fireEvent.click(await screen.findByRole('button',{name:'Review merge readiness'}));fireEvent.click(await screen.findByRole('button',{name:'Merge PR #542'}));
 fireEvent.click(screen.getByRole('button',{name:'Confirm merge'}));expect(await screen.findByText(/Merge was not verified/)).toBeVisible();
 expect(screen.queryByText(/Merged and verified/)).toBeNull();expect(mock.post).toHaveBeenCalledTimes(1);
});
it('does not offer merge actions without the separate grant',async()=>{
 mock.get.mockResolvedValue({connected:true,can_merge:false});show();
 await screen.findByText(/requires the administrator/);expect(screen.queryByRole('button')).toBeNull();
});
