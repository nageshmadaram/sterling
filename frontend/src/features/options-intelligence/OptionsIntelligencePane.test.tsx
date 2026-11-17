import {act,cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {DEFAULT_KITE_EXCHANGES,writeKiteExchanges} from '../../utils/kiteExchanges';
const state=vi.hoisted(()=>({account:'broker-a',connected:true,get:vi.fn(),options:{
  featureVersions:{fno:'enhanced',pcr:'enhanced',chain:'enhanced'},
  commercialUseEnabled:false,extendedVersionEnabled:true,
}}));
vi.mock('../../utils/api',()=>({api:{get:state.get}}));
vi.mock('../../hooks/useKite',()=>({useKiteStatus:()=>({data:{account_id:state.account,connected:state.connected}})}));
vi.mock('../../store/useViewStore',()=>({useView:()=> 'live'}));
vi.mock('../../store/useExperienceOptions',()=>({useExperienceOptions:(select:(s:unknown)=>unknown)=>select({options:state.options})}));
import {OptionsIntelligencePane} from './OptionsIntelligencePane';
let client:QueryClient;
const master=(exchange:string)=>({account_id:'broker-a',exchange,
  source:'authenticated_broker_instrument_master',listing_scope:'all_rows_in_returned_broker_master',
  count:1,master_rows:1,instruments:[{exchange,segment:exchange+'-FUT',instrument_type:'FUT',
    name:exchange==='NFO'?'NIFTY':'SENSEX',tradingsymbol:exchange==='NFO'?'NIFTYNOV':'SENSEXNOV',expiry:'2099-11-26'}]});
beforeEach(()=>{
  state.account='broker-a';state.connected=true;state.get.mockReset();
  state.options.extendedVersionEnabled=true;
  client=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}});
  for(const exchange of ['NFO','BFO'])client.setQueryData(['kite-options-intelligence','broker-a','instruments',exchange],master(exchange));
  state.get.mockImplementation(async(path:string)=>{
    const url=new URL(path,'https://test');
    if(url.pathname.endsWith('research-futures'))return {...master(url.searchParams.get('exchange')!),account_id:url.searchParams.get('account_id')};
    return {account_id:url.searchParams.get('account_id'),quotes:{}};
  });
});
afterEach(()=>{cleanup();client.clear();vi.useRealTimers();vi.restoreAllMocks();writeKiteExchanges(DEFAULT_KITE_EXCHANGES);});
const renderPane=()=>render(<QueryClientProvider client={client}><OptionsIntelligencePane/></QueryClientProvider>);
it('reacts while mounted, excludes disabled cached exchanges, and refreshes only enabled requests',async()=>{
  renderPane();
  fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  expect(await screen.findByRole('button',{name:/SENSEX/})).toBeTruthy();
  act(()=>{writeKiteExchanges(['NSE','NFO']);});
  expect(screen.queryByRole('button',{name:/SENSEX/})).toBeNull();
  expect(screen.getByRole('button',{name:/NIFTY/})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Refresh universe'}));
  await waitFor(()=>expect(state.get).toHaveBeenCalledTimes(1));
  expect(state.get.mock.calls[0][0]).toContain('exchange=NFO');
  await waitFor(()=>expect(screen.getByRole('button',{name:'Refresh universe'})).toBeEnabled());
  act(()=>{writeKiteExchanges(['NSE']);});
  expect(screen.queryByRole('button',{name:/NIFTY/})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Refresh universe'}));
  expect(state.get).toHaveBeenCalledTimes(1);
});
it('remounts account-local selection and manual load state on account change',async()=>{
  const view=renderPane();
  fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  expect(await screen.findByRole('button',{name:/SENSEX/})).toBeTruthy();
  state.account='broker-b';
  view.rerender(<QueryClientProvider client={client}><OptionsIntelligencePane/></QueryClientProvider>);
  expect(screen.getByRole('button',{name:'Load All F&O'})).toBeTruthy();
  expect(screen.queryByRole('button',{name:/SENSEX/})).toBeNull();
  expect(state.get).not.toHaveBeenCalled();
});
it('does not fetch any new research when Extended is OFF',()=>{
  state.options.extendedVersionEnabled=false;
  renderPane();
  expect(screen.getByText(/Extended Version is disabled/)).toBeTruthy();
  expect(state.get).not.toHaveBeenCalled();
});

it('hides a cached chain and disables manual refresh immediately when its venue is disabled',()=>{
  const now=Date.now();
  client.setQueryData(['kite-research-option-chain','broker-a','SENSEX'],{
    account_id:'broker-a',underlying:'SENSEX',option_exchange:'BFO',research_adapter_version:1,
    oldest_quote_timestamp_ms:now,spot:80000,atm_strike:80000,strike_step:100,
    expiries:[{date:'2099-11-26',label:'26 Nov',dte:1}],
    chain:{'2099-11-26':[{strike:80000,call:{oi:100},put:{oi:200}}]},
  });
  render(<QueryClientProvider client={client}><OptionsIntelligencePane initialScreen="chain" initialSymbol="SENSEX"/></QueryClientProvider>);
  expect(screen.getByText('2.000')).toBeTruthy();
  act(()=>{writeKiteExchanges(['NSE','NFO']);});
  expect(screen.queryByText('2.000')).toBeNull();
  expect(screen.getByRole('button',{name:'Refresh source-timestamped research'})).toBeDisabled();
  expect(state.get).not.toHaveBeenCalled();
});

it('expires cached observations immediately when returning after the research clock was paused',()=>{
  const now=Date.now();
  client.setQueryData(['kite-research-option-chain','broker-a','SENSEX'],{
    account_id:'broker-a',underlying:'SENSEX',option_exchange:'BFO',research_adapter_version:1,
    oldest_quote_timestamp_ms:now,spot:80000,atm_strike:80000,strike_step:100,
    expiries:[{date:'2099-11-26',label:'26 Nov',dte:1}],
    chain:{'2099-11-26':[{strike:80000,call:{oi:100},put:{oi:200}}]},
  });
  render(<QueryClientProvider client={client}><OptionsIntelligencePane initialScreen="chain" initialSymbol="SENSEX"/></QueryClientProvider>);
  expect(screen.getByText('2.000')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'All F&O'}));
  vi.spyOn(Date,'now').mockReturnValue(now+10*60_000);
  fireEvent.click(screen.getByRole('button',{name:'Chain & OI'}));
  expect(screen.queryByText('2.000')).toBeNull();
  expect(screen.getByText(/oldest returned quote timestamp is absent or expired/)).toBeTruthy();
});


it('opens the manual payoff workbench without fetching broker data and resets it on account switch',async()=>{
  const view=renderPane();
  fireEvent.click(screen.getByRole('button',{name:'Expiry payoff'}));
  expect(await screen.findByRole('heading',{name:'Expiry payoff laboratory'})).toBeTruthy();
  expect(state.get).not.toHaveBeenCalled();
  expect(screen.getByRole('button',{name:'Expiry payoff'})).toHaveAttribute('aria-current','page');
  const underlying=screen.getByLabelText('Strategy underlying');
  fireEvent.change(underlying,{target:{value:'NIFTY'}});
  fireEvent.change(screen.getByLabelText('Stress reference price'),{target:{value:'100'}});
  fireEvent.change(screen.getByLabelText('Stress percentage changes'),{target:{value:'-10,0,10'}});
  fireEvent.click(screen.getByRole('button',{name:'All F&O'}));
  fireEvent.click(screen.getByRole('button',{name:'Expiry payoff'}));
  expect(screen.getByLabelText('Strategy underlying')).toHaveValue('NIFTY');
  expect(screen.getByLabelText('Stress reference price')).toHaveValue('100');
  fireEvent.change(screen.getByLabelText('Model spot price (₹/unit)'),{target:{value:'100'}});
  for(const [label,value]of [['Model option type','call'],['Model strike (₹)','100'],['Remaining calendar days','365'],['Annual continuously compounded rate (%)','0'],['Annual continuous yield (%)','0'],['Annual volatility (%)','20']])
    fireEvent.change(screen.getByLabelText(label),{target:{value}});
  fireEvent.click(screen.getByRole('button',{name:'Calculate manual model'}));
  expect(screen.getByRole('region',{name:'Manual model results'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'All F&O'}));
  fireEvent.click(screen.getByRole('button',{name:'Expiry payoff'}));
  expect(screen.getByLabelText('Strategy underlying')).toHaveValue('NIFTY');
  expect(screen.getByLabelText('Model spot price (₹/unit)')).toHaveValue('100');
  expect(screen.getByRole('region',{name:'Manual model results'})).toBeTruthy();
  state.account='broker-b';
  view.rerender(<QueryClientProvider client={client}><OptionsIntelligencePane/></QueryClientProvider>);
  expect(screen.queryByRole('heading',{name:'Expiry payoff laboratory'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Expiry payoff'}));
  expect(await screen.findByLabelText('Strategy underlying')).toHaveValue('');
  expect(screen.getByLabelText('Stress reference price')).toHaveValue('');
  expect(screen.getByLabelText('Stress percentage changes')).toHaveValue('');
  expect(screen.getByLabelText('Model spot price (₹/unit)')).toHaveValue('');
  expect(screen.queryByRole('region',{name:'Manual model results'})).toBeNull();
  expect(state.get).not.toHaveBeenCalled();
});
it('keeps the payoff entry hidden when Extended is disabled',()=>{
  state.options.extendedVersionEnabled=false;renderPane();
  expect(screen.queryByRole('button',{name:'Expiry payoff'})).toBeNull();
  expect(screen.queryByRole('heading',{name:'Expiry payoff laboratory'})).toBeNull();
  expect(state.get).not.toHaveBeenCalled();
});

it('requires the existing verified account gate before admitting manual payoff',()=>{
  state.connected=false;render(<QueryClientProvider client={client}><OptionsIntelligencePane initialScreen="payoff"/></QueryClientProvider>);
  expect(screen.getByRole('heading',{name:'Broker connection not verified'})).toBeTruthy();
  expect(screen.queryByRole('heading',{name:'Expiry payoff laboratory'})).toBeNull();
  expect(state.get).not.toHaveBeenCalled();
});

it('excludes cached and late BFO results under quota failure and preserves account isolation',async()=>{
  const view=renderPane();fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  expect(await screen.findByRole('button',{name:/SENSEX/})).toBeTruthy();
  vi.spyOn(Storage.prototype,'setItem').mockImplementation(()=>{throw new DOMException('Quota','QuotaExceededError');});
  act(()=>{writeKiteExchanges(['NSE','NFO']);});
  expect(screen.queryByRole('button',{name:/SENSEX/})).toBeNull();
  act(()=>{client.setQueryData(['kite-options-intelligence','broker-a','instruments','BFO'],master('BFO'));});
  expect(screen.queryByRole('button',{name:/SENSEX/})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Refresh universe'}));
  await waitFor(()=>expect(state.get).toHaveBeenCalledTimes(1));
  expect(state.get.mock.calls[0][0]).toContain('exchange=NFO');
  state.account='broker-b';view.rerender(<QueryClientProvider client={client}><OptionsIntelligencePane/></QueryClientProvider>);
  expect(screen.queryByRole('button',{name:/NIFTY|SENSEX/})).toBeNull();
  expect(screen.getByRole('button',{name:'Load All F&O'})).toBeTruthy();expect(state.get).toHaveBeenCalledTimes(1);
});

it('rejects a cached futures master whose payload belongs to another account',async()=>{
  client.setQueryData(['kite-options-intelligence','broker-a','instruments','NFO'],{...master('NFO'),account_id:'broker-b'});
  renderPane();fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  expect(await screen.findByRole('button',{name:/SENSEX/})).toBeTruthy();
  expect(screen.queryByRole('button',{name:/NIFTY/})).toBeNull();
  expect(screen.queryByText(/\(broker-master listings enumerated\)/)).toBeNull();
});
it('removes failed-refresh cached instruments and coverage from the active research scope',async()=>{
  renderPane();fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  expect(await screen.findByRole('button',{name:/NIFTY/})).toBeTruthy();
  state.get.mockImplementation(async(path:string)=>{
    if(path.includes('exchange=NFO'))throw new Error('Synthetic account validation failure');
    return master('BFO');
  });
  fireEvent.click(screen.getByRole('button',{name:'Refresh universe'}));
  await screen.findByRole('alert');
  expect(screen.queryByRole('button',{name:/NIFTY/})).toBeNull();
  expect(screen.queryByText(/\(broker-master listings enumerated\)/)).toBeNull();
  expect(screen.getByRole('button',{name:/SENSEX/})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Futures Flow'}));
  expect(screen.getByText(/Universe incomplete or not verified/)).toBeTruthy();
});
it('rejects cached chain metrics carrying another account identity',()=>{
  const now=Date.now();
  client.setQueryData(['kite-research-option-chain','broker-a','SENSEX'],{
    account_id:'broker-b',underlying:'SENSEX',option_exchange:'BFO',research_adapter_version:1,
    oldest_quote_timestamp_ms:now,spot:80000,atm_strike:80000,strike_step:100,
    expiries:[{date:'2099-11-26',label:'26 Nov',dte:1}],
    chain:{'2099-11-26':[{strike:80000,call:{oi:100},put:{oi:200}}]},
  });
  render(<QueryClientProvider client={client}><OptionsIntelligencePane initialScreen="chain" initialSymbol="SENSEX"/></QueryClientProvider>);
  expect(screen.queryByText('2.000')).toBeNull();
  expect(state.get).not.toHaveBeenCalled();
});

it('rejects invalid network source metadata and restores coverage only after a confirmed retry',async()=>{
  renderPane();fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  expect(await screen.findByRole('button',{name:/NIFTY/})).toBeTruthy();
  state.get.mockImplementation(async(path:string)=>path.includes('exchange=NFO')?{...master('NFO'),source:'unverified'}:master('BFO'));
  fireEvent.click(screen.getByRole('button',{name:'Refresh universe'}));
  await screen.findByRole('alert');expect(screen.queryByRole('button',{name:/NIFTY/})).toBeNull();
  state.get.mockImplementation(async(path:string)=>master(path.includes('exchange=NFO')?'NFO':'BFO'));
  fireEvent.click(screen.getByRole('button',{name:'Refresh universe'}));
  expect(await screen.findByRole('button',{name:/NIFTY/})).toBeTruthy();
  await waitFor(()=>expect(screen.queryByRole('alert')).toBeNull());
  expect(screen.getByText(/\(broker-master listings enumerated\)/)).toBeTruthy();
});
it('ignores the late successful master response after account A switches to B',async()=>{
  let resolve!: (data:unknown)=>void;
  state.get.mockImplementation(()=>new Promise(done=>{resolve=done;}));
  const view=renderPane();fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  await screen.findByRole('button',{name:/NIFTY/});
  act(()=>{writeKiteExchanges(['NSE','NFO']);});
  fireEvent.click(screen.getByRole('button',{name:'Refresh universe'}));
  await waitFor(()=>expect(state.get).toHaveBeenCalledTimes(1));
  state.account='broker-b';view.rerender(<QueryClientProvider client={client}><OptionsIntelligencePane/></QueryClientProvider>);
  await act(async()=>{resolve(master('NFO'));});
  expect(screen.queryByRole('button',{name:/NIFTY|SENSEX/})).toBeNull();
  expect(screen.getByRole('button',{name:'Load All F&O'})).toBeTruthy();
  expect(state.get).toHaveBeenCalledTimes(1);
});
it('discards an in-flight Flow capture when its master admission is revoked',async()=>{
  let resolve!: (data:unknown)=>void;
  state.get.mockImplementation(()=>new Promise(done=>{resolve=done;}));
  renderPane();fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  await screen.findByRole('button',{name:/NIFTY/});fireEvent.click(screen.getByRole('button',{name:'Futures Flow'}));
  fireEvent.click(await screen.findByRole('button',{name:'Capture baseline'}));
  await waitFor(()=>expect(state.get).toHaveBeenCalledTimes(1));
  act(()=>{client.getQueryCache().find({queryKey:['kite-options-intelligence','broker-a','instruments','NFO']})!.setState({status:'error',error:new Error('Fixture source rejected')});});
  await waitFor(()=>expect(screen.getByRole('button',{name:'Capture baseline'})).toBeEnabled());
  await act(async()=>{resolve({account_id:'broker-a',quotes:{'NFO:NIFTYNOV':{last_price:100,oi:1000,timestamp:new Date().toISOString()}}});});
  expect(screen.getByRole('button',{name:'Capture baseline'})).toBeTruthy();
  expect(screen.queryByText(/Last sample request/)).toBeNull();
  expect(screen.getByText(/Universe incomplete or not verified/)).toBeTruthy();
});


// India midnight is 18:30 UTC, regardless of the browser machine timezone.
function seedRolloverMasters() {
  for(const exchange of ['NFO','BFO']) {
    const source=master(exchange);
    const near={...source.instruments[0],expiry:'2099-11-26'};
    const far={...near,tradingsymbol:exchange==='NFO'?'NIFTYDEC':'SENSEXDEC',expiry:'2099-12-31'};
    const data={...source,count:2,master_rows:2,instruments:[near,far]};
    client.setQueryData(['kite-options-intelligence','broker-a','instruments',exchange],data);
    state.get.mockImplementationOnce(async()=>structuredClone(data));
  }
}

it('rolls nearest futures on a structurally shared refresh after India midnight',async()=>{
  vi.useFakeTimers({toFake:['Date']});
  vi.setSystemTime(new Date('2099-11-26T18:29:59Z'));
  seedRolloverMasters();
  renderPane();
  fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  expect(await screen.findByRole('button',{name:/NIFTY NFO · nearest future 2099-11-26/})).toBeTruthy();
  const previous=client.getQueryData(['kite-options-intelligence','broker-a','instruments','NFO']);
  vi.setSystemTime(new Date('2099-11-26T18:30:01Z'));
  fireEvent.click(screen.getByRole('button',{name:'Refresh universe'}));
  await waitFor(()=>expect(state.get).toHaveBeenCalledTimes(2));
  await waitFor(()=>expect(screen.getByRole('button',{name:'Refresh universe'})).toBeEnabled());
  expect(client.getQueryData(['kite-options-intelligence','broker-a','instruments','NFO'])).toBe(previous);
  expect(screen.queryByRole('button',{name:/NIFTY NFO · nearest future 2099-11-26/})).toBeNull();
  expect(screen.getByRole('button',{name:/NIFTY NFO · nearest future 2099-12-31/})).toBeTruthy();
});

it('rolls a mounted universe without requests and handles a sleeping browser on focus',async()=>{
  vi.useFakeTimers({toFake:['Date','setInterval','clearInterval']});
  vi.setSystemTime(new Date('2099-11-26T18:29:59Z'));
  seedRolloverMasters();
  renderPane();
  fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  expect(await screen.findByRole('button',{name:/NIFTY NFO · nearest future 2099-11-26/})).toBeTruthy();
  act(()=>vi.advanceTimersByTime(30_000));
  expect(screen.queryByRole('button',{name:/NIFTY NFO · nearest future 2099-11-26/})).toBeNull();
  expect(screen.getByRole('button',{name:/NIFTY NFO · nearest future 2099-12-31/})).toBeTruthy();
  // No interval can run while the browser is suspended; focus must catch up.
  vi.setSystemTime(new Date('2100-01-01T04:30:00Z'));
  fireEvent.focus(window);
  expect(screen.queryByRole('button',{name:/NIFTY NFO · nearest future 2099-12-31/})).toBeNull();
  expect(state.get).not.toHaveBeenCalled();
});


it('revokes an in-flight Flow baseline when the India market day changes',async()=>{
  vi.useFakeTimers({toFake:['Date','setInterval','clearInterval']});
  vi.setSystemTime(new Date('2099-11-26T18:29:59Z'));
  seedRolloverMasters();
  state.get.mockReset();
  let resolve!:(reply:unknown)=>void;
  state.get.mockImplementation(()=>new Promise(done=>{resolve=done;}));
  renderPane();
  fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  fireEvent.click(screen.getByRole('button',{name:'Futures Flow'}));
  fireEvent.click(screen.getByRole('button',{name:'Capture baseline'}));
  expect(screen.getByRole('button',{name:'Capturing…'})).toBeTruthy();
  act(()=>vi.advanceTimersByTime(30_000));
  expect(screen.getByRole('button',{name:'Capture baseline'})).toBeEnabled();
  await act(async()=>resolve({account_id:'broker-a',quotes:{
    'NFO:NIFTYNOV':{last_price:100,oi:100,timestamp:new Date().toISOString()},
    'BFO:SENSEXNOV':{last_price:100,oi:100,timestamp:new Date().toISOString()},
  }}));
  expect(screen.queryByRole('button',{name:'Capture next snapshot'})).toBeNull();
  expect(screen.queryByText(/Last sample request/)).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Capture baseline'}));
  const request=state.get.mock.calls.at(-1)![0];
  expect(request).toContain('NIFTYDEC');
  expect(request).not.toContain('NIFTYNOV');
});

it('updates eligibility when returning from the paused manual payoff view',async()=>{
  vi.useFakeTimers({toFake:['Date']});
  vi.setSystemTime(new Date('2099-11-26T18:29:59Z'));
  seedRolloverMasters();renderPane();
  fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  expect(await screen.findByRole('button',{name:/NIFTY NFO · nearest future 2099-11-26/})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Expiry payoff'}));
  vi.setSystemTime(new Date('2099-11-26T18:30:01Z'));
  fireEvent.click(screen.getByRole('button',{name:'All F&O'}));
  expect(screen.queryByRole('button',{name:/NIFTY NFO · nearest future 2099-11-26/})).toBeNull();
  expect(screen.getByRole('button',{name:/NIFTY NFO · nearest future 2099-12-31/})).toBeTruthy();
  expect(state.get).not.toHaveBeenCalled();
});


it('discards a pending breadth batch on visibility resume into the next India day',async()=>{
  vi.useFakeTimers({toFake:['Date']});
  vi.setSystemTime(new Date('2099-11-26T18:29:59Z'));
  seedRolloverMasters();state.get.mockReset();
  let resolve!:(reply:unknown)=>void;
  state.get.mockImplementation(()=>new Promise(done=>{resolve=done;}));
  renderPane();fireEvent.click(screen.getByRole('button',{name:'Load All F&O'}));
  fireEvent.click(await screen.findByRole('button',{name:'Scan next 2'}));
  expect(screen.getByRole('button',{name:'Reading KITE quotes…'})).toBeTruthy();
  vi.setSystemTime(new Date('2099-11-26T18:30:01Z'));
  fireEvent(document,new Event('visibilitychange'));
  expect(screen.getByRole('button',{name:'Scan next 2'})).toBeEnabled();
  await act(async()=>resolve({account_id:'broker-a',quotes:{}}));
  expect(screen.queryByRole('button',{name:'All batches attempted'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Scan next 2'}));
  expect(state.get.mock.calls.at(-1)![0]).toContain('NIFTYDEC');
});
