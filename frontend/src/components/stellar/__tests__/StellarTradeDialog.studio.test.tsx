import {useAppearance,DEFAULT_APPEARANCE} from '../../../appearance/store';
import {useState} from 'react';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it} from 'vitest';
import {StellarTradeDialog} from '../StellarTradeDialog';
import {useEditionStore} from '../../../studio/editionStore';
const originalAppearance=useAppearance.getState().settings;
beforeEach(()=>useAppearance.getState().replace({...DEFAULT_APPEARANCE,interfaceMode:'classic'}));
afterEach(()=>{cleanup();useEditionStore.getState().clear();useAppearance.getState().replace(originalAppearance);});
function Form(){
 const [open,setOpen]=useState(false),[name,setName]=useState('Source value');
 return <div className="workspace-shell"><button onClick={()=>setOpen(true)}>Open editor</button>{open&&<StellarTradeDialog label="Native editor" legacyStyle={{}} onClose={()=>setOpen(false)}><label>Name<input value={name} onChange={e=>setName(e.target.value)}/></label><button onClick={()=>setOpen(false)}>Done</button></StellarTradeDialog>}</div>;
}
it('gives Studio in Classic layout a themed portal, focus trap and return focus',()=>{
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio',tone:'dark'}})));render(<Form/>);const opener=screen.getByRole('button',{name:'Open editor'});opener.focus();fireEvent.click(opener);
 const dialog=screen.getByRole('dialog',{name:'Native editor'});expect(dialog.parentElement).toHaveAttribute('data-tone','dark');expect(dialog.parentElement?.parentElement).toBe(document.body);expect(opener.closest('.workspace-shell')).toHaveAttribute('inert');
 const name=screen.getByRole('textbox',{name:'Name'});expect(name).toHaveFocus();fireEvent.change(name,{target:{value:'Unsubmitted source edit'}});fireEvent.keyDown(document,{key:'Tab',shiftKey:true});expect(screen.getByRole('button',{name:'Done'})).toHaveFocus();
 fireEvent.keyDown(document,{key:'Escape'});expect(screen.queryByRole('dialog',{name:'Native editor'})).toBeNull();expect(opener).toHaveFocus();expect(opener.closest('.workspace-shell')).not.toHaveAttribute('inert');
});
it('keeps the Current Classic editor in its existing source tree',()=>{
 render(<Form/>);const opener=screen.getByRole('button',{name:'Open editor'});fireEvent.click(opener);expect(screen.getByRole('textbox',{name:'Name'}).closest('.workspace-shell')).toBe(opener.closest('.workspace-shell'));expect(opener.closest('.workspace-shell')).not.toHaveAttribute('inert');
});
