import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {PullRequestReportPane,reportIsValid,WORKFLOWS_NOTE} from '../PullRequestReportPane';

const mock=vi.hoisted(()=>({get:vi.fn()}));
vi.mock('../../../utils/api',()=>({api:{get:mock.get}}));
const SHA='a'.repeat(40);
const sample={
 repository:'nageshmadaram/sterling',main_sha:SHA,
 fetched_at:'2026-11-03T08:00:00Z',stale:false,
 open_count:2,draft_count:1,ci_complete:true,
 failed_workflows:4,in_progress_workflows:1,
 pull_requests:[
  {number:437,title:'Secure KITE token reveal',draft:true,head_sha:SHA,updated_at:'2026-11-03T08:00:00Z',mergeable:true,mergeable_state:'clean',
   url:'https://github.com/nageshmadaram/sterling/pull/437',
   ci:{status:'failed',failed:4,in_progress:0,total:4}},
  {number:408,title:'Radio and TV media QA',draft:false,head_sha:SHA,updated_at:'2026-11-03T07:00:00Z',mergeable:false,mergeable_state:'dirty',
   url:'https://github.com/nageshmadaram/sterling/pull/408',
   ci:{status:'in_progress',failed:0,in_progress:1,total:1}},
 ]};
let client:QueryClient;
const view=()=>render(<QueryClientProvider client={client}><PullRequestReportPane /></QueryClientProvider>);
beforeEach(()=>{
 client=new QueryClient({defaultOptions:{queries:{retry:false}}});
 mock.get.mockReset();mock.get.mockResolvedValue(sample);
});
afterEach(()=>{cleanup();client.clear();});
it('loads dynamic GitHub data and clearly distinguishes CI workflow conclusions',async()=>{
 view();
 expect(await screen.findByRole('heading',{name:'Pull Request Report'})).toBeInTheDocument();
 await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 expect(mock.get).toHaveBeenCalledWith('/api/v1/ops/pull-request-report');
 expect(screen.getByLabelText('Pull request totals')).toHaveTextContent('4Failed workflows');
 expect(screen.getByText(WORKFLOWS_NOTE,{exact:false})).toBeInTheDocument();
 const link=screen.getByRole('link',{name:'Open PR #437 on GitHub'});
 expect(link).toHaveAttribute('href','https://github.com/nageshmadaram/sterling/pull/437');
 expect(link).toHaveAttribute('rel','noopener noreferrer');
 const rows=screen.getAllByRole('row');
 expect(rows).toHaveLength(3);
 expect(within(rows[1]).getByText('Draft')).toBeInTheDocument();
 expect(within(rows[2]).getByText('1 running/queued')).toBeInTheDocument();
 expect(within(rows[2]).getByText(/Unmerged · Conflicts/)).toBeVisible();
});
it('filters drafts, failed runs and active workflow checks',async()=>{
 view();await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 fireEvent.change(screen.getByRole('combobox',{name:'Filter pull requests'}),{target:{value:'draft'}});
 expect(screen.getByRole('link',{name:'Open PR #437 on GitHub'})).toBeInTheDocument();
 expect(screen.queryByRole('link',{name:'Open PR #408 on GitHub'})).toBeNull();
 fireEvent.change(screen.getByRole('combobox',{name:'Filter pull requests'}),{target:{value:'active'}});
 expect(screen.queryByRole('link',{name:'Open PR #437 on GitHub'})).toBeNull();
 expect(screen.getByRole('link',{name:'Open PR #408 on GitHub'})).toBeInTheDocument();
 fireEvent.change(screen.getByRole('searchbox',{name:'Search pull requests'}),{target:{value:'does-not-exist'}});
 expect(screen.getByText('No pull requests match the selected filters.')).toBeVisible();
});
it('never reports zero failures when CI evidence is incomplete',async()=>{
 mock.get.mockResolvedValue({...sample,ci_complete:false,failed_workflows:null,
  in_progress_workflows:null,pull_requests:sample.pull_requests.map(x=>({...x,ci:{status:'unavailable',failed:null,in_progress:null,total:null}}))});
 view();await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 expect(screen.getByLabelText('Pull request totals')).toHaveTextContent('UnavailableFailed workflows');
 expect(screen.getByText(/aggregate CI counts are withheld/)).toBeVisible();
});
it('shows stale report warning rather than claiming live results',async()=>{
 mock.get.mockResolvedValue({...sample,stale:true});
 view();await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 expect(screen.getByRole('alert')).toHaveTextContent('last verified snapshot');
});
it('shows a bounded failure state without inventing PR counts',async()=>{
 mock.get.mockRejectedValue(new Error('offline'));
 view();
 expect(await screen.findByText(/No zero counts are inferred/)).toHaveAttribute('role','alert');
 expect(screen.queryByLabelText('Pull request totals')).toBeNull();
});
it('rejects repo confusion or malformed payloads',()=>{
 expect(reportIsValid({...sample,repository:'nageshmadaram/sterling-v2'})).toBe(false);
 expect(reportIsValid({...sample,open_count:20})).toBe(false);
 expect(reportIsValid(sample)).toBe(true);
});
it('hides a cached report immediately after GitHub viewing is refused',async()=>{
 client.setQueryData(['sterling-pr-report'],sample);view();await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 mock.get.mockRejectedValue(Object.assign(new Error('GitHub access revoked'),{status:403}));
 await client.invalidateQueries({queryKey:['sterling-pr-report']});
 await waitFor(()=>expect(screen.queryByRole('link',{name:'Open PR #437 on GitHub'})).toBeNull());
 expect(screen.queryByLabelText('Pull request totals')).toBeNull();
});

it('displays the full proposed GitHub changelog without treating the release as installed',async()=>{
 const body='## Broker Accounts Studio\n\n- Owner-scoped default Kite login\n- Not deployed\n\n## Security\n- Revoked Telegram grant';
 mock.get.mockResolvedValue({...sample,pull_requests:sample.pull_requests.map((p,i)=>i===0?{...p,body,body_truncated:false}:p)});
 view();
 await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 const toggle=screen.getByText('Full PR changelog');
 fireEvent.click(toggle);
 const text=screen.getByText(/Owner-scoped default Kite login/);
 expect(text).toBeInTheDocument();
 expect(text).toHaveTextContent('Not deployed');
 expect(screen.getByText(/proposed changes, not proof of deployment/)).toBeVisible();
});

it('searches PR changelog contents while preserving the exact GitHub PR link',async()=>{
 mock.get.mockResolvedValue({...sample,pull_requests:sample.pull_requests.map((p,i)=>i===0?{...p,body:'Unique Telegram owner lease\nNOT DEPLOYED'}:p)});
 view();await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 fireEvent.change(screen.getByRole('searchbox',{name:'Search pull requests'}),{target:{value:'Unique Telegram owner lease'}});
 expect(screen.getByRole('link',{name:'Open PR #437 on GitHub'})).toBeVisible();
 expect(screen.queryByRole('link',{name:'Open PR #408 on GitHub'})).toBeNull();
});

it('escapes malicious PR body content and warns when GitHub description is truncated',async()=>{
 const body='<img src=x onerror=alert(1)>\n## Release not deployed';
 mock.get.mockResolvedValue({...sample,pull_requests:sample.pull_requests.map((p,i)=>i===0?{...p,body,body_truncated:true}:p)});
 const {container}=view();
 await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 fireEvent.click(screen.getByText('Full PR changelog'));
 expect(screen.getByText(/GitHub description exceeded the display limit/)).toHaveAttribute('role','status');
 expect(screen.getByText(/<img src=x onerror=alert/)).toBeVisible();
 expect(container.querySelector('img')).toBeNull();
});

it('rejects fabricated PR-body types and oversized descriptions',()=>{
 const inflated={...sample,pull_requests:sample.pull_requests.map((p,i)=>i===0?{...p,body:'x'.repeat(65_537)}:p)};
 expect(reportIsValid(inflated)).toBe(false);
 const injected={...sample,pull_requests:sample.pull_requests.map((p,i)=>i===0?{...p,body:{html:'bad'}}:p)};
 expect(reportIsValid(injected)).toBe(false);
});
