import React from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {MarketDataPane} from '../MarketDataPane';
import {useEditionStore} from '../../../studio/editionStore';

const hooks=vi.hoisted(()=>({historical:vi.fn(),quote:vi.fn(),add:vi.fn()}));
vi.mock('../../../hooks/useKite',()=>({
 useKiteInstrumentSearch:()=>({data:{instruments:[{exchange:'NSE',tradingsymbol:'ALPHA',instrument_token:123,name:'Alpha'}]}}),
 useKiteQuote:(...args:unknown[])=>{hooks.quote(...args);return {};},
 useKiteOhlc:()=>({}),
 useKiteHistorical:(...args:unknown[])=>{hooks.historical(...args);return {};},
 useKiteWatchlist:()=>({items:[],add:hooks.add}),
}));
beforeEach(()=>{vi.clearAllMocks();useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));});
afterEach(cleanup);
it('preserves native Historical drafts across edition changes and submits the original request shape only on Fetch',()=>{
 render(<MarketDataPane/>);fireEvent.click(screen.getByRole('tab',{name:'Historical'}));
 const token=screen.getByLabelText('Token'),from=screen.getByLabelText('From'),to=screen.getByLabelText('To');
 fireEvent.change(token,{target:{value:'123'}});fireEvent.change(from,{target:{value:'2026-12-01 09:15:00'}});fireEvent.change(to,{target:{value:'2026-12-02 15:30:00'}});fireEvent.change(screen.getByLabelText('Interval'),{target:{value:'5minute'}});fireEvent.click(screen.getByLabelText('Continuous'));fireEvent.click(screen.getByLabelText('OI'));
 expect(hooks.historical.mock.calls.every(call=>call[1]===false)).toBe(true);
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));
 expect(screen.getByLabelText('Token')).toBe(token);expect(from).toHaveValue('2026-12-01 09:15:00');
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
 expect(screen.getByLabelText('Interval')).toHaveValue('5minute');expect(screen.getByLabelText('Continuous')).toBeChecked();expect(screen.getByLabelText('OI')).toBeChecked();
 fireEvent.click(screen.getByRole('button',{name:'Fetch'}));
 expect(hooks.historical).toHaveBeenLastCalledWith({token:123,interval:'5minute',from:'2026-12-01 09:15:00',to:'2026-12-02 15:30:00',continuous:true,oi:true},true);
});
it('exposes instrument selection as a pressed button without adding a watchlist entry',()=>{
 render(<MarketDataPane/>);fireEvent.change(screen.getByRole('textbox',{name:'Search market instruments'}),{target:{value:'ALPHA'}});
 const select=screen.getByRole('button',{name:'Select NSE:ALPHA'});expect(select).toHaveAttribute('aria-pressed','false');fireEvent.click(select);
 expect(screen.getByRole('button',{name:'Deselect NSE:ALPHA'})).toHaveAttribute('aria-pressed','true');expect(hooks.quote.mock.calls.at(-1)?.[0]).toEqual(['NSE:ALPHA']);expect(hooks.add).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Remove NSE:ALPHA'}));expect(screen.getByRole('button',{name:'Select NSE:ALPHA'})).toHaveAttribute('aria-pressed','false');
});
