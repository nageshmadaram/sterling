import {useEditionStore} from '../../../studio/editionStore';
import React from 'react';
import {it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {KiteActionButtons} from '../KiteActionButtons';
afterEach(()=>{cleanup();useEditionStore.getState().clear();});
it('offers a direct ticker action without opening an order',()=>{
 const pin=vi.fn(),buy=vi.fn();render(<KiteActionButtons onTicker={pin} onBuy={buy}/>);
 fireEvent.click(screen.getByRole('button',{name:'Add to ticker'}));
 expect(pin).toHaveBeenCalledOnce();expect(buy).not.toHaveBeenCalled();
});
it('shows the current pin and offers removal',()=>{
 render(<KiteActionButtons onTicker={()=>{}} tickerPinned/>);
 expect(screen.getByRole('button',{name:'Remove from ticker'}).getAttribute('aria-pressed')).toBe('true');
});

it('uses readable Studio labels and retains disabled-action guards',()=>{
 useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));const buy=vi.fn(),sell=vi.fn();render(<KiteActionButtons onBuy={buy} onSell={sell} buyDisabled/>);
 const unavailable=screen.getByRole('button',{name:'Buy'});expect(unavailable).toBeDisabled();fireEvent.click(unavailable);expect(buy).not.toHaveBeenCalled();fireEvent.click(screen.getByRole('button',{name:'Sell'}));expect(sell).toHaveBeenCalledOnce();
});
