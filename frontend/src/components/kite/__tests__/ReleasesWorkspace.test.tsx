import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {ReleasesWorkspace,safeReleasesView} from '../ReleasesWorkspace';

const mock=vi.hoisted(()=>({get:vi.fn(),capabilities:vi.fn()}));
vi.mock('../../../utils/api',()=>({api:{get:mock.get}}));
vi.mock('../../../hooks/useConfigurationCapabilities',()=>({
 useConfigurationCapabilities:()=>({data:mock.capabilities(),isLoading:false,isError:false}),
 configurationAllowed:(value:{sections?:Record<string,{visible:boolean}>}|undefined,section:string)=>
  value?.sections?.[section]?.visible===true,
}));
vi.mock('../../github/GitHubAccountConnection',()=>({GitHubAccountConnection:()=> <div data-testid="single-github-setup">Personal GitHub authorization</div>}));
vi.mock('../PullRequestReportPane',()=>({PullRequestReportPane:({compact}:{compact?:boolean})=><div data-testid="pr-list">Pull requests {compact?'compact':'full'}</div>}));
vi.mock('../ReleaseTrackerPane',()=>({ReleaseTrackerPane:()=> <div data-testid="tracker">Tracker body</div>}));
vi.mock('../ReleaseControlPanel',()=>({ReleaseControlPanel:()=> <div data-testid="release-control">Control body</div>}));

let client:QueryClient;
function show(kiteAllowed=false){return render(<QueryClientProvider client={client}><ReleasesWorkspace kiteAllowed={kiteAllowed}/></QueryClientProvider>);}
beforeEach(()=>{
 client=new QueryClient({defaultOptions:{queries:{retry:false}}});
 mock.get.mockReset();
 mock.capabilities.mockReset();
 mock.capabilities.mockReturnValue({sections:{integrations:{visible:true},releases:{visible:true}}});
 window.history.replaceState({},'','/github');
});
afterEach(()=>{cleanup();client.clear();window.history.replaceState({},'','/');sessionStorage.removeItem('sterling.page.workspace.nav');});

it('shows personal GitHub authorization instead of an empty PR list when disconnected',async()=>{
 mock.get.mockResolvedValue({connected:false,configured:true,can_connect:true,access_allowed:true});
 show(true);
 expect(await screen.findByRole('heading',{name:'Connect GitHub'})).toBeVisible();
 expect(screen.getByRole('button',{name:'Connection'})).toHaveAttribute('aria-current','page');
 expect(screen.getByTestId('single-github-setup')).toBeInTheDocument();
 expect(screen.queryByTestId('pr-list')).toBeNull();
 const navigate=vi.fn((_event:Event)=>{});
 window.addEventListener('sterling-navigate',navigate,{once:true});
 fireEvent.click(screen.getByRole('button',{name:'Release notes'}));
 expect(sessionStorage.getItem('sterling.page.workspace.nav')).toBe(JSON.stringify('changelog'));
 expect(navigate).toHaveBeenCalledTimes(1);
 expect((navigate.mock.calls[0][0] as CustomEvent).detail).toBe('kite');
 expect(mock.get).toHaveBeenCalledWith('/api/v1/ops/github-connection');
});

it('does not offer KITE release notes to a Releases-only viewer',async()=>{
 mock.get.mockResolvedValue({connected:false,configured:true,can_connect:true,access_allowed:true});
 show(false);
 expect(await screen.findByRole('heading',{name:'Connect GitHub'})).toBeVisible();
 expect(screen.queryByRole('button',{name:'Release notes'})).toBeNull();
 expect(screen.queryByRole('link',{name:'Release notes'})).toBeNull();
});
it('explains that each viewer authorizes their own account without shared administrator credentials',async()=>{
 mock.get.mockResolvedValue({connected:false,configured:false,can_configure:false,access_allowed:true});
 show();
 expect(await screen.findByText(/Link your own GitHub account/)).toBeVisible();
 expect(screen.queryByTestId('pr-list')).toBeNull();
});
it('keeps partial tracker evidence available with explicit caveat when GitHub is disconnected',async()=>{
 mock.get.mockResolvedValue({connected:false,configured:false,access_allowed:true,can_configure:true});
 window.history.replaceState({},'','/github?view=tracker');
 show();
 expect(await screen.findByTestId('tracker')).toBeVisible();
 expect(screen.getByText(/Private GitHub tracking is unavailable until you authorize your GitHub account/)).toBeVisible();
 expect(screen.queryByTestId('pr-list')).toBeNull();
});
it('keeps PRs, Tracker and Release Control in one workspace with stable tab deep links',async()=>{
 mock.get.mockResolvedValue({connected:true,configured:true,can_configure:true,access_allowed:true});
 show();expect(await screen.findByTestId('pr-list')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Tracker'}));
 expect(await screen.findByTestId('tracker')).toBeVisible();
 expect(new URLSearchParams(location.search).get('view')).toBe('tracker');
 expect(screen.queryByTestId('pr-list')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Release control'}));
 expect(await screen.findByTestId('release-control')).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'Connection'}));
 expect(screen.getByTestId('single-github-setup')).toBeInTheDocument();
 fireEvent.click(screen.getByRole('button',{name:'Pull requests'}));
 expect(await screen.findByTestId('pr-list')).toBeVisible();
 expect(new URLSearchParams(location.search).has('view')).toBe(false);
});
it('allows a release-control viewer to connect their own GitHub account when the page is granted',async()=>{
 mock.capabilities.mockReturnValue({sections:{integrations:{visible:false},releases:{visible:true}}});
 mock.get.mockResolvedValue({connected:false,configured:true,access_allowed:true,can_connect:true});
 window.history.replaceState({},'','/github?view=control');
 show();
 expect(await screen.findByTestId('release-control')).toBeVisible();
 expect(screen.queryByTestId('pr-list')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:'Pull requests'}));
 expect(await screen.findByRole('heading',{name:'Connect GitHub'})).toBeVisible();
});
it('separates connection errors from facts and supports retry',async()=>{
 mock.get.mockRejectedValueOnce(new Error('offline')).mockResolvedValue({connected:true,access_allowed:true,can_configure:false});
 show();
 expect(await screen.findByText('Connection status unavailable')).toBeVisible();
 fireEvent.click(screen.getByRole('button',{name:'Retry connection'}));
 await waitFor(()=>expect(screen.getByTestId('pr-list')).toBeVisible());
});
it('renders an accessible Back control and delegates exit without altering GitHub tokens',async()=>{
 mock.get.mockResolvedValue({connected:false,configured:false,can_configure:false,access_allowed:true});
 const onBack=vi.fn();
 render(<QueryClientProvider client={client}><ReleasesWorkspace onBack={onBack}/></QueryClientProvider>);
 await screen.findByRole('heading',{name:'Connect GitHub'});
 fireEvent.click(screen.getByRole('button',{name:'Back from Releases'}));
 expect(onBack).toHaveBeenCalledTimes(1);
 expect(mock.get).toHaveBeenCalledWith('/api/v1/ops/github-connection');
});
it('normalizes unknown or injected tab destinations',()=>{
 expect(safeReleasesView('tracker')).toBe('tracker');
 expect(safeReleasesView('control')).toBe('control');
 expect(safeReleasesView('setup')).toBe('setup');
 expect(safeReleasesView('javascript:alert(1)')).toBe('prs');
 expect(safeReleasesView(null)).toBe('prs');
});
