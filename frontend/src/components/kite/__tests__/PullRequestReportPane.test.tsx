import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {PullRequestReportPane,reportIsValid,WORKFLOWS_NOTE,safeReportTarget} from '../PullRequestReportPane';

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
 window.history.replaceState({},'', '/github');
 mock.get.mockReset();mock.get.mockResolvedValue(sample);
});
afterEach(()=>{cleanup();client.clear();window.history.replaceState({},'','/');});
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
 const rows=within(document.querySelector('.pr-report-table') as HTMLElement).getAllByRole('row');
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
 expect(screen.getAllByRole('alert').some(a=>a.textContent?.includes('last verified snapshot'))).toBe(true);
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

it('shows merged PR #644 with its full changelog after it disappears from open GitHub PRs',async()=>{
 const merged={...sample.pull_requests[0],number:644,title:'Integrated Telegram and Broker Studio',draft:false,
  state:'merged' as const,merged_at:'2026-11-13T00:20:00Z',
  url:'https://github.com/nageshmadaram/sterling/pull/644',
  body:'## Complete changelog\n\n- Broker Accounts Studio\n- Telegram tenant isolation\n- Production deployment pending',
  ci:{status:'not_checked',failed:null,in_progress:null,total:null}};
 mock.get.mockResolvedValue({...sample,recent_merged_count:1,merged_history_available:true,
  pull_requests:[...sample.pull_requests,merged]});
 view();
 const link=await screen.findByRole('link',{name:'Open PR #644 on GitHub'});
 expect(link).toHaveAttribute('href','https://github.com/nageshmadaram/sterling/pull/644');
 expect(screen.getByLabelText('Pull request totals')).toHaveTextContent('1Recent merged PRs');
 const row=link.closest('tr') as HTMLTableRowElement;
 expect(within(row).getByText('Merged')).toBeVisible();
 expect(within(row).getByText(/deployment unverified/)).toBeVisible();
 fireEvent.click(within(row).getByText('Full PR changelog'));
 expect(within(row).getByText(/Telegram tenant isolation/)).toBeVisible();
 fireEvent.change(screen.getByRole('combobox',{name:'Filter pull requests'}),{target:{value:'merged'}});
 expect(screen.getByRole('link',{name:'Open PR #644 on GitHub'})).toBeVisible();
 expect(screen.queryByRole('link',{name:'Open PR #437 on GitHub'})).toBeNull();
 fireEvent.change(screen.getByRole('combobox',{name:'Filter pull requests'}),{target:{value:'open'}});
 expect(screen.queryByRole('link',{name:'Open PR #644 on GitHub'})).toBeNull();
});

it('distinguishes unavailable merged history from a count of zero',async()=>{
 mock.get.mockResolvedValue({...sample,recent_merged_count:null,merged_history_available:false});
 view();await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 expect(screen.getByLabelText('Pull request totals')).toHaveTextContent('UnavailableRecent merged PRs');
});

it('rejects merged items with invalid GitHub merge timestamps',()=>{
 const fake={...sample.pull_requests[0],state:'merged' as const,
  merged_at:'invalid',draft:false};
 expect(reportIsValid({...sample,recent_merged_count:1,pull_requests:[...sample.pull_requests,fake]})).toBe(false);
});

it('uses one PR selector for the delivery view and release-control target',async()=>{
 view();
 await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 const target=screen.getByRole('combobox',{name:'Select PR to visualize'});
 expect(target).toHaveValue('main');
 fireEvent.change(target,{target:{value:'437'}});
 expect(target).toHaveValue('437');
 expect(screen.getByText(/Tracing PR #437/)).toBeVisible();
 await waitFor(()=>expect(mock.get).toHaveBeenCalledWith('/api/v1/ops/release-control?pr_number=437'));
 expect(screen.queryByRole('combobox',{name:'Follow PR delivery'})).toBeNull();
 expect(screen.queryByRole('combobox',{name:'Release control target'})).toBeNull();
 fireEvent.change(screen.getByRole('textbox',{name:'PR number to inspect'}),{target:{value:'408'}});
 fireEvent.click(screen.getByRole('button',{name:'Inspect'}));
 expect(target).toHaveValue('408');
 expect(screen.getByText(/Tracing PR #408/)).toBeVisible();
 await waitFor(()=>expect(mock.get).toHaveBeenCalledWith('/api/v1/ops/release-control?pr_number=408'));
});

it('preserves a PR stage selection as a validated read-only deep link',async()=>{
 window.history.replaceState({},'','/github?pr=437');
 view();
 await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 const selector=screen.getByRole('combobox',{name:'Select PR to visualize'});
 expect(selector).toHaveValue('437');
 expect(screen.getByText(/Tracing PR #437/)).toBeInTheDocument();
 fireEvent.change(selector,{target:{value:'408'}});
 expect(selector).toHaveValue('408');
 expect(new URLSearchParams(window.location.search).get('pr')).toBe('408');
 // One shared selector drives release control too (no separate target dropdown).
 await waitFor(()=>expect(mock.get).toHaveBeenCalledWith('/api/v1/ops/release-control?pr_number=408'));
 expect(screen.queryByRole('combobox',{name:'Release control target'})).toBeNull();
 fireEvent.change(selector,{target:{value:'main'}});
 expect(new URLSearchParams(window.location.search).has('pr')).toBe(false);
 expect(selector).toHaveValue('main');
});

it('rejects malformed and oversized PR selectors without trusting URL parameters',()=>{
 for(const value of ['0','-1','01','abc','720<script>','1234567890','1%2F2']){
  expect(safeReportTarget(value)).toBe('main');
 }
 expect(safeReportTarget('720')).toBe('720');
 expect(safeReportTarget(null)).toBe('main');
});


it('shares selected PR status with the simple deployment planner and never deploys inside the browser',async()=>{
 view();
 await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 const selector=screen.getByRole('combobox',{name:'Select PR to visualize'});
 fireEvent.change(selector,{target:{value:'437'}});
 const section=screen.getByRole('region',{name:'Simple deployment planner'});
 expect(within(section).getByText(/PR #437 · Draft/)).toBeInTheDocument();
 expect(within(section).getByText(/failed/)).toBeInTheDocument();
 fireEvent.change(within(section).getByRole('combobox',{name:'Deployment action'}),{target:{value:'deploy'}});
 expect(within(section).getByText(/This PR is not merged/)).toBeInTheDocument();
 expect(within(section).queryByRole('button',{name:'Copy command'})).toBeNull();
 fireEvent.change(selector,{target:{value:'main'}});
 expect(within(section).getByText(/main HEAD · Main/)).toBeInTheDocument();
 expect(within(section).getByRole('button',{name:'Copy command'})).toBeInTheDocument();
});
it('allows independent operator options but keeps publisher invariants and target SHA explicit',async()=>{
 view();await screen.findByRole('link',{name:'Open PR #437 on GitHub'});
 const region=screen.getByRole('region',{name:'Simple deployment planner'});
 fireEvent.change(within(region).getByRole('combobox',{name:'Deployment source'}),{target:{value:'compatible'}});
 fireEvent.change(within(region).getByRole('textbox',{name:'Compatible release branch'}),{target:{value:'release/frontend-only'}});
 fireEvent.change(within(region).getByRole('textbox',{name:'Expected release SHA'}),{target:{value:'b'.repeat(40)}});
 fireEvent.change(within(region).getByRole('combobox',{name:'CI deployment policy'}),{target:{value:'required'}});
 fireEvent.change(within(region).getByRole('combobox',{name:'Public verification policy'}),{target:{value:'required'}});
 fireEvent.click(within(region).getByRole('button',{name:'Modify additional options'}));
 fireEvent.change(within(region).getByRole('combobox',{name:'Deployment notification policy'}),{target:{value:'off'}});
 const generated=within(region).getByLabelText('Generated deployment command');
 expect(generated).toHaveTextContent('refs/remotes/origin/release/frontend-only');
 expect(generated).toHaveTextContent('--ci required --public required --updates pinned --notify off');
 expect(generated).toHaveTextContent('--sha '+'b'.repeat(40));
 expect(within(region).getByText('Always enforced')).toBeInTheDocument();
 expect(within(region).getByRole('combobox',{name:'Automatic update policy'})).toBeDisabled();
});
