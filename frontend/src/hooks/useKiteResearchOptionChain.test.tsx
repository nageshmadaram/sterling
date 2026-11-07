// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,renderHook,waitFor} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import type {ReactNode} from 'react';

const get=vi.hoisted(()=>vi.fn());
vi.mock('../utils/api',()=>({api:{get}}));
import {useKiteResearchOptionChain} from './useKiteResearchOptionChain';

describe('independent Sterling research-only chain hook',()=>{
  let client:QueryClient;
  beforeEach(()=>{
    get.mockReset();
    get.mockResolvedValue({underlying:'SENSEX',option_exchange:'BFO',
      research_source_verified:true,spot:80000,atm_strike:80000,strike_step:100,
      expiries:[],chain:{}});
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
      '/api/v1/kite/research-option-chain?underlying=SENSEX',
    );
    expect(client.getQueryData(['kite-research-option-chain','broker-a','SENSEX']))
      .toBeTruthy();
    view.rerender({accountId:'broker-b'});
    await waitFor(()=>expect(get).toHaveBeenCalledTimes(2));
    expect(client.getQueryData(['kite-research-option-chain','broker-b','SENSEX']))
      .toBeTruthy();
  });

  it('requires an identified current broker account before fetching',()=>{
    renderHook(()=>useKiteResearchOptionChain('SENSEX',true,''),{wrapper});
    expect(get).not.toHaveBeenCalled();
  });
});
