import React from 'react';
import {beforeEach,expect,it,vi} from 'vitest';
import {fireEvent,render,screen} from '@testing-library/react';
import {OrderWindow} from '../OrderWindow';
// QA L4: paper orders go to the virtual exchange (regular variety, DAY/IOC only), so a
// paper ticket must never offer AMO or TTL.
const mocks=vi.hoisted(()=>({place:vi.fn(),isPaper:true as boolean,marketOpen:false}));
vi.mock('../../../hooks/useKite',()=>({
 usePlaceKiteOrder:()=>({mutate:mocks.place,isPending:false}),
 useKiteOrderMargins:()=>({mutate:vi.fn(),isPending:false}),
 useKiteOrderCharges:()=>({mutate:vi.fn()}),
 useKiteMargins:()=>({data:{},refetch:vi.fn()}),
 useKiteInstrumentSearch:()=>({data:{instruments:[]}}),
 useKiteQuote:()=>({data:{}}),
 useKiteAccounts:()=>({data:{active_id:'a1',accounts:[{id:'a1',is_paper:mocks.isPaper}]}}),
}));
vi.mock('../../../hooks/useSterlingKiteEngine',()=>({useEngineActivity:()=>({data:{market_open:mocks.marketOpen}})}));
vi.mock('../../../hooks/useMobileBackLayer',()=>({useMobileBackLayer:()=>{}}));
vi.mock('../../../hooks/useWorkspaceOverlayBounds',()=>({useWorkspaceOverlayBounds:()=>({top:52,bottom:80})}));
beforeEach(()=>{vi.clearAllMocks();mocks.isPaper=true;mocks.marketOpen=false;});

it('paper ticket with the market closed offers no AMO and says why',()=>{
 render(<OrderWindow options={{symbol:'INFY',exchange:'NSE',initialSide:'BUY',lastPrice:100}} onClose={vi.fn()}/>);
 expect(screen.queryByText(/After Market Order/)).toBeNull();
 expect(screen.getByText(/Paper orders are simulated only during the trading session/)).toBeTruthy();
});

it('paper ticket never shows the TTL (Minutes) validity',()=>{
 mocks.marketOpen=true;
 render(<OrderWindow options={{symbol:'INFY',exchange:'NSE',initialSide:'BUY',lastPrice:100,initialSlPct:-5}} onClose={vi.fn()}/>);
 const advanced=screen.queryAllByText(/Advanced|More options/i);
 if(advanced[0])fireEvent.click(advanced[0]);
 expect(screen.queryByText('Minutes')).toBeNull();
});
