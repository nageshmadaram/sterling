import {act,cleanup,render,waitFor} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {QueryClient,QueryClientProvider} from '@tanstack/react-query';
import {PortfolioPane} from '../../components/kite/PortfolioPane';
import {stellarFixtureData} from '../../../e2e/fixtures/stellarFixture';
import {useEditionStore} from '../editionStore';
const mocks=vi.hoisted(()=>({get:vi.fn()}));
vi.mock('../../utils/api',()=>({api:mocks}));
vi.mock('../../hooks/useKiteLiveTicks',()=>({registerTokens:()=>()=>{},getTick:()=>undefined,useTokenVersion:()=>0,tickFeedAgeMs:()=>Infinity,subscribeKiteOrderUpdates:()=>()=>{}}));
const clients:QueryClient[]=[];
afterEach(()=>{cleanup();useEditionStore.getState().clear();for(const client of clients)client.clear();clients.length=0;vi.resetAllMocks();});
it('distinguishes missing holding figures from confirmed zero and retains rows across editions',async()=>{
 mocks.get.mockImplementation(async(url:string)=>{
  const path=new URL(url,'http://fixture').pathname;
  if(path==='/api/v1/kite/holdings')return [{tradingsymbol:'ALPHA',exchange:'NSE',quantity:20,average_price:1200},{tradingsymbol:'BETA',exchange:'NSE',quantity:10,average_price:840,last_price:0,pnl:0,day_change_percentage:0,day_change:0}];
  const result=stellarFixtureData(path);if(!result||result.status)throw Error('Isolated source unavailable');return result.json;
 });
 useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));
 const client=new QueryClient({defaultOptions:{queries:{retry:false,refetchInterval:false}}});clients.push(client);
 const view=render(<QueryClientProvider client={client}><PortfolioPane view="holdings"/></QueryClientProvider>);
 await waitFor(()=>expect(view.container.querySelectorAll('.su-holdings-row')).toHaveLength(2));
 const [alpha,beta]=view.container.querySelectorAll('.su-holdings-row');
 expect(alpha.querySelector('[data-label="LTP"]')).toHaveTextContent('—');expect(alpha.querySelector('[data-label="Current value"]')).toHaveTextContent('—');expect(alpha.querySelector('[data-label="P&L"]')).toHaveTextContent('—');
 expect(beta.querySelector('[data-label="LTP"]')).toHaveTextContent('0.00');expect(beta.querySelector('[data-label="P&L"]')).not.toHaveTextContent('—');expect(beta.querySelector('[data-label="Day change"]')).toHaveTextContent('0.00%');
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));
 expect(view.container.querySelectorAll('.su-holdings-row')[0]).toBe(alpha);expect(alpha.querySelector('[data-label="LTP"]')).toHaveTextContent('0.00');
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
 expect(view.container.querySelectorAll('.su-holdings-row')[0]).toBe(alpha);expect(alpha.querySelector('[data-label="LTP"]')).toHaveTextContent('—');
});
