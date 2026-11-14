// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {act,cleanup,renderHook,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import type {ReactNode} from 'react';

const get=vi.hoisted(()=>vi.fn());
vi.mock('../utils/api',()=>({api:{get}}));
import {useKiteResearchOptionChain} from './useKiteResearchOptionChain';

describe('independent Sterling research-only chain hook',()=>{
  let client:QueryClient;
  beforeEach(()=>{
    get.mockReset();
    get.mockImplementation((path:string)=>Promise.resolve({account_id:new URL(path,'https://test').searchParams.get('account_id'),underlying:'SENSEX',option_exchange:'BFO',
      research_adapter_version:1,spot:80000,atm_strike:80000,strike_step:100,
      expiries:[],chain:{}}));
    client=new QueryClient({defaultOptions:{queries:{retry:false,gcTime:0}}});
  });
  afterEach(()=>{cleanup();client.clear();});
  const wrapper=({children}:{children:ReactNode})=>
    <QueryClientProvider client={client}>{children}</QueryClientProvider>;

  it('does not request a disabled Extended research path',()=>{
    renderHook(()=>useKiteResearchOptionChain('SENSEX',false,'broker-a'),{wrapper});
    expect(get).not.toHaveBeenCalled();
  });

  it('uses only the dedicated GET, with separate account-scoped cache keys',async()=>{
    const view=renderHook(
      ({accountId}:{accountId:string})=>
        useKiteResearchOptionChain('SENSEX',true,accountId),
      {initialProps:{accountId:'broker-a'},wrapper},
    );
    await waitFor(()=>expect(view.result.current.isSuccess).toBe(true));
    expect(get).toHaveBeenCalledTimes(1);
    expect(get.mock.calls[0][0]).toBe(
      '/api/v1/kite/research-option-chain?underlying=SENSEX&account_id=broker-a',
    );
    expect(client.getQueryData(['kite-research-option-chain','broker-a','SENSEX']))
      .toBeTruthy();
    view.rerender({accountId:'broker-b'});
    await waitFor(()=>expect(get).toHaveBeenCalledTimes(2));
    expect(client.getQueryData(['kite-research-option-chain','broker-b','SENSEX']))
      .toBeTruthy();
  });

  it('rejects responses without matching backend account attestation',async()=>{
    get.mockResolvedValue({account_id:'broker-b'});
    const view=renderHook(()=>useKiteResearchOptionChain('SENSEX',true,'broker-a'),{wrapper});
    await waitFor(()=>expect(view.result.current.isError).toBe(true));
    expect(view.result.current.data).toBeUndefined();
  });

  it('does not publish delayed A data into the B observer',async()=>{
    let finishA!:(value:unknown)=>void;
    get.mockImplementationOnce(()=>new Promise(resolve=>{finishA=resolve;}))
      .mockResolvedValueOnce({account_id:'broker-b',underlying:'SENSEX'});
    const view=renderHook(({accountId})=>useKiteResearchOptionChain('SENSEX',true,accountId),
      {initialProps:{accountId:'broker-a'},wrapper});
    view.rerender({accountId:'broker-b'});
    await waitFor(()=>expect(view.result.current.data?.account_id).toBe('broker-b'));
    await act(async()=>{finishA({account_id:'broker-a',underlying:'A-only'});});
    expect(view.result.current.data?.account_id).toBe('broker-b');
    expect(view.result.current.data?.underlying).toBe('SENSEX');
  });

  it('requires an identified current broker account before fetching',()=>{
    renderHook(()=>useKiteResearchOptionChain('SENSEX',true,''),{wrapper});
    expect(get).not.toHaveBeenCalled();
  });
});
