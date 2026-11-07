import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {StellarDashboard} from '../StellarDashboard';
import {stellarFixtureData,type StellarScenario} from '../../../../e2e/fixtures/stellarFixture';

const mocks=vi.hoisted(()=>({get:vi.fn()}));
vi.mock('../../../utils/api',()=>({api:mocks}));
vi.mock('../../../hooks/useKiteLiveTicks',()=>({registerTokens:()=>()=>{},getTick:()=>undefined,useTokenVersion:()=>0,tickFeedAgeMs:()=>Infinity,subscribeKiteOrderUpdates:()=>()=>{}}));
const clients:QueryClient[]=[];
beforeEach(()=>vi.resetAllMocks());
afterEach(()=>{cleanup();clients.forEach(client=>client.clear());clients.length=0;});
function show(scenario:StellarScenario='verified') {
  mocks.get.mockImplementation(async(url:string)=>{
    const result=stellarFixtureData(new URL(url,'http://fixture').pathname,scenario);
    if(!result || result.status)throw Object.assign(new Error('Fixture unavailable'),{status:result?.status||503});
    return result.json;
  });
  const client=new QueryClient({defaultOptions:{queries:{retry:false,refetchInterval:false}}});clients.push(client);
  render(<QueryClientProvider client={client}><StellarDashboard/></QueryClientProvider>);
  return client;
}
it('shows broker-derived totals and excludes closed positions from open P&L',async()=>{
  show();
  await waitFor(()=>expect(screen.getByRole('region',{name:'HOLDINGS VALUE'})).toHaveTextContent('₹33,080'));
  expect(screen.getByRole('region',{name:'AVAILABLE MARGIN'})).toHaveTextContent('₹2,75,640');
  expect(screen.getByRole('region',{name:'OPEN POSITION P&L'})).toHaveTextContent('₹240');
  expect(screen.getByRole('region',{name:'OPEN POSITION P&L'})).not.toHaveTextContent('9999');
  const allocation=screen.getByRole('region',{name:'Capital allocation'});
  expect(within(allocation).getByRole('meter',{name:'Equity margin used'})).toHaveAttribute('aria-valuenow','8.12');
});
it.each(['offline','failed','partial'] as StellarScenario[])('%s does not invent a zero portfolio value',async scenario=>{
  show(scenario);
  if(scenario==='offline')await screen.findByRole('heading',{name:'Connect to view holdings'});
  if(scenario==='failed')await screen.findByRole('heading',{name:'Holdings unavailable'});
  if(scenario==='partial')await screen.findByRole('table');
  const metric=screen.getByRole('region',{name:'HOLDINGS VALUE'});
  expect(metric.querySelector('strong')).toHaveTextContent('—');expect(metric).not.toHaveTextContent('₹0');
});
it('distinguishes a confirmed empty holdings list from a failed source',async()=>{
  show('empty');await screen.findByRole('heading',{name:'No holdings returned'});
  expect(screen.getByRole('region',{name:'HOLDINGS VALUE'})).toHaveTextContent('₹0');
  expect(screen.queryByRole('heading',{name:'Holdings unavailable'})).toBeNull();
});
it('filters real quoted movers and changes the actual history period',async()=>{
  show();
  const movers=screen.getByRole('region',{name:'Portfolio movers'});
  await waitFor(()=>expect(within(movers).getByText('BETA')).toBeInTheDocument());
  fireEvent.click(within(movers).getByRole('button',{name:'Gainers'}));
  expect(within(movers).queryByText('BETA')).toBeNull();expect(within(movers).getByText('ALPHA')).toBeInTheDocument();
  const chart=screen.getByRole('region',{name:'Market overview'});
  await waitFor(()=>expect(within(chart).getByRole('img')).toHaveAttribute('aria-label',expect.stringContaining('90 daily observations')));
  fireEvent.click(within(chart).getByRole('button',{name:'1M'}));
  expect(within(chart).getByRole('img').getAttribute('aria-label')).not.toContain('90 daily observations');
});
it('retains prior holdings on refresh failure and identifies the snapshot as stale',async()=>{
  const client=show();await waitFor(()=>expect(screen.getByRole('region',{name:'HOLDINGS VALUE'})).toHaveTextContent('₹33,080'));
  mocks.get.mockImplementation(async()=>{throw new Error('Connection interrupted');});
  await client.refetchQueries({queryKey:['kite-holdings']});
  await waitFor(()=>expect(screen.getByRole('region',{name:'HOLDINGS VALUE'})).toHaveTextContent('Stale'));
  expect(screen.getByRole('region',{name:'HOLDINGS VALUE'})).toHaveTextContent('₹33,080');
});

it('expires successful cached control observations without changing their values or execution state',async()=>{
  const client=show();
  const safeguards=screen.getByRole('region',{name:'Execution safeguards'});
  await waitFor(()=>expect(safeguards).toHaveTextContent('Status received'));
  const saved=client.getQueryData(['ops-live-status']);
  const activity=client.getQueryData(['kite-engine-activity']);
  await act(async()=>{
    client.setQueryData(['ops-live-status'],saved,{updatedAt:Date.now()-35_001});
    client.setQueryData(['kite-engine-activity'],activity,{updatedAt:Date.now()-35_001});
  });
  await waitFor(()=>expect(safeguards).toHaveTextContent('Stale snapshot'));
  expect(within(safeguards).getAllByText('Unknown')).toHaveLength(5);
  expect(screen.getByRole('region',{name:'Market calendar'})).toHaveTextContent('State unknown');
  expect(client.getQueryData(['ops-live-status'])).toBe(saved);
  expect(client.getQueryState(['ops-live-status'])?.status).toBe('success');
  await act(async()=>{client.setQueryData(['ops-live-status'],saved,{updatedAt:Date.now()});});
  await waitFor(()=>expect(safeguards).toHaveTextContent('Status received'));
  expect(within(safeguards).getByText('Off')).toBeInTheDocument();
});

it('marks aged balances stale and retains cached figures when polling has not produced an error',async()=>{
  const client=show();
  const holdings=screen.getByRole('region',{name:'HOLDINGS VALUE'});
  await waitFor(()=>expect(holdings).toHaveTextContent('₹33,080'));
  const saved=client.getQueryData(['kite-holdings']);
  await act(async()=>{
    for (const key of ['kite-holdings','kite-positions','kite-margins']) {
      client.setQueryData([key],client.getQueryData([key]),{updatedAt:Date.now()-65_001});
    }
  });
  await waitFor(()=>expect(holdings).toHaveTextContent('Stale'));
  expect(holdings).toHaveTextContent('₹33,080');
  expect(screen.getByRole('region',{name:'AVAILABLE MARGIN'})).toHaveTextContent('Stale');
  expect(screen.getByRole('region',{name:'OPEN POSITION P&L'})).toHaveTextContent('₹240');
  expect(screen.getByRole('region',{name:'OPEN POSITION P&L'})).toHaveTextContent('Stale');
  expect(client.getQueryData(['kite-holdings'])).toBe(saved);
  expect(client.getQueryState(['kite-holdings'])?.status).toBe('success');
  await act(async()=>{client.setQueryData(['kite-holdings'],saved,{updatedAt:Date.now()});});
  await waitFor(()=>expect(holdings).not.toHaveTextContent('Stale'));
});

it('keeps an unsupported safeguard endpoint unverified instead of claiming an expired snapshot',async()=>{
  const client=show();
  const safeguards=screen.getByRole('region',{name:'Execution safeguards'});
  await waitFor(()=>expect(safeguards).toHaveTextContent('Status received'));
  await act(async()=>{client.setQueryData(['ops-live-status'],{available:false,status:null},{updatedAt:Date.now()-70_000});});
  await waitFor(()=>expect(safeguards).toHaveTextContent('Unverified'));
  expect(safeguards).not.toHaveTextContent('Stale snapshot');
  expect(within(safeguards).getAllByText('Unknown')).toHaveLength(5);
});

it('does not present a cached broker connection or exchange calendar as freshly confirmed',async()=>{
  const client=show();
  await waitFor(()=>expect(screen.getByRole('region',{name:'HOLDINGS VALUE'})).toHaveTextContent('₹33,080'));
  await act(async()=>{
    client.setQueryData(['kite-status'],client.getQueryData(['kite-status']),{updatedAt:Date.now()-65_001});
  });
  await screen.findByText('Broker connection unverified');
  expect(screen.getByRole('region',{name:'HOLDINGS VALUE'})).toHaveTextContent('Stale');
  expect(screen.getByRole('region',{name:'Market calendar'})).toHaveTextContent('This snapshot is no longer confirmed fresh');
  expect(client.getQueryState(['kite-status'])?.status).toBe('success');
});
