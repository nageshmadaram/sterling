import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {ReleaseTrackerPane} from './ReleaseTrackerPane';

const mockGet=vi.fn();
vi.mock('../../utils/api',()=>({api:{get:(...args:unknown[])=>mockGet(...args)}}));
const HEAD='a'.repeat(40), observed=()=>new Date().toISOString();
function renderPane(){
 const client=new QueryClient({defaultOptions:{queries:{retry:false,refetchOnWindowFocus:false}}});
 return render(<QueryClientProvider client={client}><ReleaseTrackerPane/></QueryClientProvider>);
}
describe('ReleaseTrackerPane read-only evidence',()=>{
 beforeEach(()=>mockGet.mockReset());
 afterEach(()=>vi.clearAllMocks());
 it('fails closed when all providers are unavailable without mutating trade state',async()=>{
  mockGet.mockResolvedValue(null);
  renderPane();
  expect(screen.getByText(/PRODUCTION NO-GO/)).toBeInTheDocument();
  await waitFor(()=>expect(screen.getByText(/Current exact-head inspection failed/)).toBeInTheDocument());
  expect(screen.getByRole('heading',{name:'Evidence matrix'})).toBeInTheDocument();
  expect(screen.getByText(/No observed HEAD or CI transitions/)).toBeInTheDocument();
  expect(mockGet.mock.calls.every(args=>String(args[0]).startsWith('/api/v1/'))).toBe(true);
  expect(screen.queryByRole('button',{name:/merge|deploy|execute trade|override/i})).toBeNull();
 });
 it('shows a scoped current commit and preserves unverified security gates',async()=>{
  mockGet.mockImplementation((url:string)=>{
   if(url==='/api/v1/ops/release-tracker/index')return Promise.resolve({
    observed_at:observed(),repositories:[
     {repository:'nageshmadaram/sterling',accessible:true,complete:false,
      items:[{repository:'nageshmadaram/sterling',target:'main',head_sha:HEAD,title:'main',draft:false,state:'branch',updated_at:null,url:'https://github.com/nageshmadaram/sterling/tree/main'}]},
    ],
   });
   if(typeof url==='string'&&url.startsWith('/api/v1/ops/release-control?'))return Promise.resolve({
    repository:'nageshmadaram/sterling',target:'main',main_sha:HEAD,head_sha:HEAD,fetched_at:observed(),stale:false,
    complete:false,pr:null,required_checks:null,rulesets_checked:false,ruleset_requires_review:false,merge_queue_required:false,
    workflows:[],check_runs:[],commit_statuses:[],
   });
   return Promise.resolve(null);
  });
  renderPane();
  await waitFor(()=>expect(screen.getAllByText(HEAD).length).toBeGreaterThanOrEqual(2));
  expect(screen.getByText(/Missing heads, checks and permissions/)).toBeInTheDocument();
  expect(screen.queryByText(/Sterling V2/i)).toBeNull();
  expect(screen.queryByRole('combobox',{name:'Repository'})).toBeNull();
  expect(mockGet.mock.calls.every(args=>!String(args[0]).includes('sterling-v2'))).toBe(true);
  expect(screen.getByRole('heading',{name:'Guided validation checklist'})).toBeInTheDocument();
  expect(screen.getByText(/No failed results in the returned evidence/)).toBeInTheDocument();
  expect(screen.queryByRole('button',{name:/merge|deploy|execute trade|override/i})).toBeNull();
 });
 it('rejects a stale mixed-repository index without presenting archived targets',async()=>{
  mockGet.mockImplementation((url:string)=>Promise.resolve(url==='/api/v1/ops/release-tracker/index'?{
   observed_at:observed(),repositories:[
    {repository:'nageshmadaram/sterling',accessible:true,complete:true,items:[]},
    {repository:'nageshmadaram/sterling-v2',accessible:true,complete:true,items:[]},
   ],
  }:null));
  renderPane();
  await waitFor(()=>expect(screen.getByText(/Repository index is unavailable/)).toBeInTheDocument());
  expect(screen.queryByText(/Sterling V2/i)).toBeNull();
  expect(mockGet.mock.calls.every(args=>!String(args[0]).includes('sterling-v2'))).toBe(true);
 });
});
