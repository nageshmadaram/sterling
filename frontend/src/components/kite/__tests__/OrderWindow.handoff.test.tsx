import React from 'react';
import {beforeEach,afterEach,expect,it,vi} from 'vitest';
import {act,fireEvent,render,screen} from '@testing-library/react';
import {OrderWindow} from '../OrderWindow';
import type {OrderWindowOptions} from '../../../store/useOrderWindowStore';
const mocks=vi.hoisted(()=>({place:vi.fn(),margin:vi.fn(),charges:vi.fn(),quotes:{},instruments:[] as any[],isPaper:true as boolean|undefined}));
vi.mock('../../../hooks/useKite',()=>({
 usePlaceKiteOrder:()=>({mutate:mocks.place,isPending:false}),
 useKiteOrderMargins:()=>({mutate:mocks.margin,isPending:false}),
 useKiteOrderCharges:()=>({mutate:mocks.charges}),
 useKiteMargins:()=>({data:{},refetch:vi.fn()}),
 useKiteInstrumentSearch:()=>({data:{instruments:mocks.instruments}}),
 useKiteQuote:()=>({data:mocks.quotes}),
 useKiteAccounts:()=>({data:{active_id:'a1',accounts:[{id:'a1',is_paper:mocks.isPaper}]}}),
}));
vi.mock('../../../hooks/useSterlingKiteEngine',()=>({useEngineActivity:()=>({data:{market_open:true}})}));
vi.mock('../../../hooks/useMobileBackLayer',()=>({useMobileBackLayer:()=>{}}));
vi.mock('../../../hooks/useWorkspaceOverlayBounds',()=>({useWorkspaceOverlayBounds:()=>({top:52,bottom:80})}));
const close=vi.fn();
beforeEach(()=>{vi.clearAllMocks();mocks.instruments=[];mocks.isPaper=true;});
afterEach(()=>vi.useRealTimers());
it('replaces the same contract ticket with the newly selected signal price and quantity',()=>{
 const options:OrderWindowOptions={symbol:'TESTCE',exchange:'NFO',initialSide:'BUY',initialQty:50,lotSize:50,lastPrice:100,fromSignal:true,planStop:80};
 const view=render(<OrderWindow options={options} onClose={close}/>);
 expect(screen.getByRole('button',{name:/^Buy$/})).toBeEnabled();
 view.rerender(<OrderWindow options={{...options,lastPrice:150,initialQty:100,planStop:120}} onClose={close}/>);
 const buy=screen.getByRole('button',{name:/^Buy$/});
 expect(buy).toBeEnabled();
 fireEvent.click(buy);
 expect(mocks.place.mock.calls[0][0]).toMatchObject({tradingsymbol:'TESTCE',price:150,quantity:100,order_type:'LIMIT'});
});
it('loads the new cash ticket bracket presets instead of discarding them on instrument change',()=>{
 const options:OrderWindowOptions={symbol:'INFY',exchange:'NSE',initialSide:'BUY',lastPrice:100,initialSlPct:-5,initialTgtPct:10};
 const view=render(<OrderWindow options={options} onClose={close}/>);
 expect(screen.getByDisplayValue('-5')).toBeEnabled();
 view.rerender(<OrderWindow options={{...options,symbol:'TCS',lastPrice:200,initialSlPct:-2,initialTgtPct:20}} onClose={close}/>);
 expect(screen.getByDisplayValue('-2')).toBeEnabled();
 expect(screen.getByDisplayValue('20')).toBeEnabled();
 expect(mocks.place).not.toHaveBeenCalled();
});

it('ignores an old margin response after selecting a different ticket',()=>{
 vi.useFakeTimers();
 const options:OrderWindowOptions={symbol:'INFY',exchange:'NSE',initialSide:'BUY',lastPrice:100};
 const view=render(<OrderWindow options={options} onClose={close}/>);
 act(()=>vi.advanceTimersByTime(400));
 const stale=mocks.margin.mock.calls[0][1];
 view.rerender(<OrderWindow options={{...options,symbol:'TCS',lastPrice:200}} onClose={close}/>);
 act(()=>stale.onSuccess([{total:77777,charges:{total:0}}]));
 expect(screen.queryByText(/77,777/)).toBeNull();
 expect(mocks.place).not.toHaveBeenCalled();
});

it('does not apply the source signal stop to a different instrument selected in search',()=>{
 mocks.instruments=[{tradingsymbol:'TCS',exchange:'NSE',last_price:50,lot_size:1,name:'TCS'}];
 render(<OrderWindow options={{symbol:'TESTCE',exchange:'NFO',initialSide:'BUY',lotSize:50,lastPrice:100,fromSignal:true,planStop:80}} onClose={close}/>);
 fireEvent.click(screen.getByTitle('Search instrument'));
 fireEvent.click(screen.getByText('TCS',{exact:true}));
 expect(screen.getByRole('button',{name:/^Buy$/})).toBeEnabled();
 expect(screen.queryByText(/This plan's stop/)).toBeNull();
 expect(mocks.place).not.toHaveBeenCalled();
});

it('live ticket offers only what the backend accepts and links to Kite for the rest',()=>{
 mocks.isPaper=false;
 render(<OrderWindow options={{symbol:'NIFTY26DEC25000CE',exchange:'NFO',initialSide:'BUY',lotSize:75,lastPrice:100,fromSignal:true,planStop:80}} onClose={close}/>);
 expect(screen.queryByLabelText('Intraday')).toBeNull();
 fireEvent.click(screen.getByText('regular'));
 expect(screen.queryByText('SL')).toBeNull();
 expect(screen.queryByText('SL-M')).toBeNull();
 expect(screen.queryByText('Intraday')).toBeNull();
 expect(screen.getByText('Limit')).toBeInTheDocument();
 fireEvent.click(screen.getByText(/Advanced/));
 expect(screen.queryByText('Minutes')).toBeNull();
 expect(screen.queryByText('Disclosed qty.')).toBeNull();
 const link=screen.getByRole('link',{name:'Open in Kite'});
 expect(link).toHaveAttribute('href','https://kite.zerodha.com/');
 expect(screen.getByRole('button',{name:/^Buy$/})).toBeEnabled();
});
it('live exit is market-only, whole-position, with no limit or GTT',()=>{
 mocks.isPaper=false;
 render(<OrderWindow options={{symbol:'NIFTY26DEC25000CE',exchange:'NFO',initialSide:'SELL',initialQty:150,lotSize:75,lastPrice:100,product:'NRML'}} onClose={close}/>);
 expect(screen.getByText('Market price')).toBeInTheDocument();
 expect(screen.queryByTitle('Set a limit price')).toBeNull();
 expect(screen.getByDisplayValue('150')).toBeDisabled();
 expect(screen.queryByText('Stoploss')).toBeNull();
 fireEvent.click(screen.getByRole('button',{name:/^Sell$/}));
 expect(mocks.place.mock.calls[0][0]).toMatchObject({transaction_type:'SELL',order_type:'MARKET',quantity:150,product:'NRML',validity:'DAY'});
});
it('live account blocks equity tickets with an explanation instead of sending a refused order',()=>{
 mocks.isPaper=false;
 render(<OrderWindow options={{symbol:'INFY',exchange:'NSE',initialSide:'BUY',lastPrice:100}} onClose={close}/>);
 expect(screen.getByRole('button',{name:/^Buy$/})).toBeDisabled();
 expect(screen.getAllByText(/limited to NFO\/BFO options/).length).toBeGreaterThan(0);
 expect(mocks.place).not.toHaveBeenCalled();
});
it('rejects an off-tick limit price before sending',()=>{
 render(<OrderWindow options={{symbol:'NIFTY26DEC25000CE',exchange:'NFO',initialSide:'BUY',lotSize:75,lastPrice:100.03}} onClose={close}/>);
 fireEvent.click(screen.getByRole('button',{name:/^Buy$/}));
 expect(mocks.place).not.toHaveBeenCalled();
 expect(screen.getByText(/tick size 0.05/)).toBeInTheDocument();
});
