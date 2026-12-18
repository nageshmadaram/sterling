import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen,waitFor,within} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {StellarDashboard} from '../StellarDashboard';
import {useEditionStore} from '../../../studio/editionStore';
import {stellarFixtureData,type StellarScenario} from '../../../../e2e/fixtures/stellarFixture';

const mocks=vi.hoisted(()=>({get:vi.fn()}));
vi.mock('../../../utils/api',()=>({api:mocks}));
vi.mock('../../../hooks/useKiteLiveTicks',()=>({registerTokens:()=>()=>{},getTick:()=>undefined,useTokenVersion:()=>0,tickFeedAgeMs:()=>Infinity,subscribeKiteOrderUpdates:()=>()=>{}}));
const clients:QueryClient[]=[];
beforeEach(()=>vi.resetAllMocks());
afterEach(()=>{useEditionStore.getState().clear();cleanup();clients.forEach(client=>client.clear());clients.length=0;});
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
function showMore() {
  fireEvent.click(screen.getByText('More account and market data'));
}
it('shows broker-derived totals and excludes closed positions from open P&L',async()=>{
  show();
  await waitFor(()=>expect(screen.getByRole('region',{name:'Holdings value'})).toHaveTextContent('₹33,080'));
  expect(screen.getByRole('region',{name:'Available margin'})).toHaveTextContent('₹2,75,640');
  expect(screen.getByRole('region',{name:'Open position P&L'})).toHaveTextContent('₹240');
  expect(screen.getByRole('region',{name:'Open position P&L'})).not.toHaveTextContent('9999');
  showMore();
  const allocation=screen.getByRole('region',{name:'Capital allocation'});
  expect(within(allocation).getByRole('meter',{name:'Equity margin used'})).toHaveAttribute('aria-valuenow','8.12');
});
it('keeps execution state visible and reveals secondary account data on demand',async()=>{
  show();
  await screen.findByRole('region',{name:'Execution safeguards'});
  expect(screen.getByText('More account and market data').closest('details')).not.toHaveAttribute('open');
  showMore();
  expect(screen.getByRole('region',{name:'Portfolio movers'})).toBeInTheDocument();
  expect(screen.getByRole('region',{name:'Market calendar'})).toBeInTheDocument();
});
it.each(['offline','failed','partial'] as StellarScenario[])('%s does not invent a zero portfolio value',async scenario=>{
  show(scenario);
  if(scenario==='offline')await screen.findByRole('heading',{name:'Connect to see holdings'});
  if(scenario==='failed')await screen.findByRole('heading',{name:'Holdings unavailable'});
  if(scenario==='partial')await screen.findByRole('table');
  const metric=screen.getByRole('region',{name:'Holdings value'});
  expect(metric.querySelector('strong')).toHaveTextContent('—');expect(metric).not.toHaveTextContent('₹0');
});
it('distinguishes a confirmed empty holdings list from a failed source',async()=>{
  show('empty');await screen.findByRole('heading',{name:'No holdings returned'});
  expect(screen.getByRole('region',{name:'Holdings value'})).toHaveTextContent('₹0');
  expect(screen.queryByRole('heading',{name:'Holdings unavailable'})).toBeNull();
});
it('filters real quoted movers and changes the actual history period',async()=>{
  show();
  showMore();
  const movers=screen.getByRole('region',{name:'Portfolio movers'});
  await waitFor(()=>expect(within(movers).getByText('BETA')).toBeInTheDocument());
  fireEvent.change(within(movers).getByLabelText('Mover direction'),{target:{value:'positive'}});
  expect(within(movers).queryByText('BETA')).toBeNull();expect(within(movers).getByText('ALPHA')).toBeInTheDocument();
  const chart=screen.getByRole('region',{name:'NIFTY 50'});
  await waitFor(()=>expect(within(chart).getByRole('img')).toHaveAttribute('aria-label',expect.stringContaining('90 daily observations')));
  fireEvent.change(within(chart).getByLabelText('Chart period'),{target:{value:'1m'}});
  expect(within(chart).getByRole('img').getAttribute('aria-label')).not.toContain('90 daily observations');
});
it('retains prior holdings on refresh failure and identifies the snapshot as stale',async()=>{
  const client=show();await waitFor(()=>expect(screen.getByRole('region',{name:'Holdings value'})).toHaveTextContent('₹33,080'));
  mocks.get.mockImplementation(async()=>{throw new Error('Connection interrupted');});
  await client.refetchQueries({queryKey:['kite-holdings']});
  await waitFor(()=>expect(screen.getByRole('region',{name:'Holdings value'})).toHaveTextContent('Stale'));
  expect(screen.getByRole('region',{name:'Holdings value'})).toHaveTextContent('₹33,080');
});

it('expires successful cached control observations without changing their values or execution state',async()=>{
  const client=show();
  const safeguards=screen.getByRole('region',{name:'Execution safeguards'});
  await waitFor(()=>expect(safeguards).toHaveTextContent('Observed'));
  const saved=client.getQueryData(['ops-live-status']);
  const activity=client.getQueryData(['kite-engine-activity']);
  await act(async()=>{
    client.setQueryData(['ops-live-status'],saved,{updatedAt:Date.now()-35_001});
    client.setQueryData(['kite-engine-activity'],activity,{updatedAt:Date.now()-35_001});
  });
  await waitFor(()=>expect(safeguards).toHaveTextContent('Stale'));
  expect(within(safeguards).getAllByText('Unknown')).toHaveLength(5);
  showMore();
  expect(screen.getByRole('region',{name:'Market calendar'})).toHaveTextContent('State unknown');
  expect(client.getQueryData(['ops-live-status'])).toBe(saved);
  expect(client.getQueryState(['ops-live-status'])?.status).toBe('success');
  await act(async()=>{client.setQueryData(['ops-live-status'],saved,{updatedAt:Date.now()});});
  await waitFor(()=>expect(safeguards).toHaveTextContent('Observed'));
  expect(within(safeguards).getByText('Off')).toBeInTheDocument();
});

it('marks aged balances stale and retains cached figures when polling has not produced an error',async()=>{
  const client=show();
  const holdings=screen.getByRole('region',{name:'Holdings value'});
  await waitFor(()=>expect(holdings).toHaveTextContent('₹33,080'));
  const saved=client.getQueryData(['kite-holdings']);
  await act(async()=>{
    for (const key of ['kite-holdings','kite-positions','kite-margins']) {
      client.setQueryData([key],client.getQueryData([key]),{updatedAt:Date.now()-65_001});
    }
  });
  await waitFor(()=>expect(holdings).toHaveTextContent('Stale'));
  expect(holdings).toHaveTextContent('₹33,080');
  expect(screen.getByRole('region',{name:'Available margin'})).toHaveTextContent('Stale');
  expect(screen.getByRole('region',{name:'Open position P&L'})).toHaveTextContent('₹240');
  expect(screen.getByRole('region',{name:'Open position P&L'})).toHaveTextContent('Stale');
  expect(client.getQueryData(['kite-holdings'])).toBe(saved);
  expect(client.getQueryState(['kite-holdings'])?.status).toBe('success');
  await act(async()=>{client.setQueryData(['kite-holdings'],saved,{updatedAt:Date.now()});});
  await waitFor(()=>expect(holdings).not.toHaveTextContent('Stale'));
});

it('keeps an unsupported safeguard endpoint unverified instead of claiming an expired snapshot',async()=>{
  const client=show();
  const safeguards=screen.getByRole('region',{name:'Execution safeguards'});
  await waitFor(()=>expect(safeguards).toHaveTextContent('Observed'));
  await act(async()=>{client.setQueryData(['ops-live-status'],{available:false,status:null},{updatedAt:Date.now()-70_000});});
  await waitFor(()=>expect(safeguards).toHaveTextContent('Unverified'));
  expect(safeguards).not.toHaveTextContent('Stale snapshot');
  expect(within(safeguards).getAllByText('Unknown')).toHaveLength(5);
});

it('does not present a cached broker connection or exchange calendar as freshly confirmed',async()=>{
  const client=show();
  await waitFor(()=>expect(screen.getByRole('region',{name:'Holdings value'})).toHaveTextContent('₹33,080'));
  showMore();
  await act(async()=>{
    client.setQueryData(['kite-status'],client.getQueryData(['kite-status']),{updatedAt:Date.now()-65_001});
  });
  await screen.findByText('Broker connection unverified');
  expect(screen.getByRole('region',{name:'Holdings value'})).toHaveTextContent('Stale');
  expect(screen.getByRole('region',{name:'Market calendar'})).toHaveTextContent('This snapshot is no longer confirmed fresh');
  expect(client.getQueryState(['kite-status'])?.status).toBe('success');
});

it('Studio labels the supplied opening balance independently of available funds and used margin',async()=>{
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
 const client=show();
 await waitFor(()=>expect(screen.getByRole('button',{name:/Available funds/})).toHaveTextContent('₹2,75,640'));
 await act(async()=>{client.setQueryData(['kite-margins'],{equity:{net:20,utilised:{debits:10},available:{opening_balance:42}}});});
 const funds=screen.getByRole('button',{name:/Available funds/});
 await waitFor(()=>expect(funds).toHaveTextContent('Opening balance₹42'));expect(funds).not.toHaveTextContent('Total balance');
 await act(async()=>{client.setQueryData(['kite-margins'],{equity:{net:20,utilised:{debits:10}}});});
 await waitFor(()=>expect(funds).toHaveTextContent('Opening balance—'));
});
