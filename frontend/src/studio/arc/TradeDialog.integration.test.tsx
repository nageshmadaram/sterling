import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {StellarTradeDialog} from '../../components/stellar/StellarTradeDialog';
import {DEFAULT_APPEARANCE,useAppearance} from '../../appearance/store';
import {useEditionStore} from '../editionStore';

beforeEach(()=>{useEditionStore.getState().clear();useAppearance.getState().replace({...DEFAULT_APPEARANCE,interfaceMode:'new'});});
afterEach(()=>{cleanup();useEditionStore.getState().clear();});
function show(){const close=vi.fn();render(<StellarTradeDialog label="Modify order" onClose={close} legacyStyle={{}}><input aria-label="Draft quantity" defaultValue="4"/><button type="button" onClick={close}>Cancel</button></StellarTradeDialog>);return close;}
it('retains the Studio trade draft on a backdrop press and permits explicit keyboard cancellation',()=>{
 useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));const close=show();
 fireEvent.mouseDown(screen.getByRole('dialog').parentElement!);expect(close).not.toHaveBeenCalled();expect(screen.getByRole('textbox',{name:'Draft quantity'})).toHaveValue('4');
 fireEvent.keyDown(document,{key:'Escape'});expect(close).toHaveBeenCalledOnce();
});
it('preserves Current’s existing backdrop dismissal',()=>{
 const close=show();fireEvent.mouseDown(screen.getByRole('dialog').parentElement!);expect(close).toHaveBeenCalledOnce();
});
