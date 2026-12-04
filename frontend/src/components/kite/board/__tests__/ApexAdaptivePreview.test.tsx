import React from 'react';
import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor,within} from '@testing-library/react';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {ApexAdaptivePreview,type AdaptiveSignal} from '../ApexAdaptivePreview';
const mocks=vi.hoisted(()=>({get:vi.fn(),post:vi.fn()}));
vi.mock('../../../../utils/api',()=>({api:mocks}));
const row:AdaptiveSignal={signal_id:'fixture-adaptive',symbol:'TEST26DEC100CE',underlying:'TEST',token:123,side:'CE',strike:'100',
  expiry:'2026-12-29',entry:'21.55',stop:'19.55',active_stop:'22.70',target:'22.70',
  timestamp_ms:1796028000000,last_quote_ms:1796028001000,spot_at_signal:'100.2',option_ltp:'21.50',
  last_observed_option_ltp:'22.50',option_bid:'22.50',target_reached:1,outcome_state:'TRAIL_OBSERVED',
  exit_reference:'22.50',net_points:'0.80'};
function fixture(scope='fixture'){
  mocks.get.mockResolvedValue({account_scope:scope,session_date:'2026-12-04',state:'RECORDED',
    signals:[row],total:1,policy:'APEX_C5_PREVIEW_V1',execution:'NOT_MODELED'});
  const client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  render(<QueryClientProvider client={client}><ApexAdaptivePreview scope="fixture" day="2026-12-04" enabled currentSession
    options={{'123':{ltp:'23.00',bid:'22.95',quote_ms:1796028010000,exchange_ms:1796028010000}}}
    stocks={{TEST:{ltp:'101.2',quote_ms:1796028010000,exchange_ms:1796028010000}}}/></QueryClientProvider>);
  return client;
}
afterEach(()=>{cleanup();mocks.get.mockReset();mocks.post.mockReset();});
describe('Adaptive quote-only preview',()=>{
  it('renders scoped entry, live prices, initial and protective stops and recorded exit separately',async()=>{
    const client=fixture();
    const card=await screen.findByRole('article',{name:'Adaptive TEST26DEC100CE'});
    const inside=within(card);
    expect(inside.getByText('Entry').nextElementSibling).toHaveTextContent('21.55');
    expect(inside.getByText('Option LTP').nextElementSibling).toHaveTextContent('23.00');
    expect(inside.getByText('Stock LTP').nextElementSibling).toHaveTextContent('101.2');
    expect(inside.getByText('Protective exit observed')).toBeVisible();
    fireEvent.click(inside.getByText('Details'));
    await waitFor(()=>expect(inside.getByText('Initial SL')).toBeVisible());
    expect(inside.getByText('Initial SL').nextElementSibling).toHaveTextContent('19.55');
    expect(inside.getByText('Protective SL').nextElementSibling).toHaveTextContent('22.70');
    expect(inside.getByText('Observed exit bid').nextElementSibling).toHaveTextContent('22.50');
    expect(inside.getByText('Net quote-reference points').nextElementSibling).toHaveTextContent('0.80');
    expect(mocks.post).not.toHaveBeenCalled();
    client.clear();
  });
  it('does not display history from a mismatching account scope',async()=>{
    const client=fixture('foreign');
    await waitFor(()=>expect(mocks.get).toHaveBeenCalled());
    expect(screen.queryByRole('article',{name:/Adaptive TEST/})).toBeNull();
    client.clear();
  });
});
