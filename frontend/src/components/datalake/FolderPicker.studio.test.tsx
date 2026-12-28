import React,{useState} from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import FolderPicker from './FolderPicker';
import {useEditionStore} from '../../studio/editionStore';

const choose=vi.fn(),volumes=vi.fn(async()=>({volumes:[],error:''}));
const browse=vi.fn(async()=>({path:'/review',parent:'/',entries:[],writable:true,error:'',free_gib:0,has_lake:false,lake_label:''}));
function Harness(){const[open,setOpen]=useState(false);return <><div className="stellar-app"><button onClick={()=>setOpen(true)}>Choose folder</button></div><FolderPicker open={open} onClose={()=>setOpen(false)} onChoose={choose} listVolumes={volumes} browse={browse}/></>;}
beforeEach(()=>{vi.clearAllMocks();useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}}));});
afterEach(cleanup);
it('traps Studio focus, retains location draft while browsing, and restores focus on Escape without choosing storage',async()=>{
 render(<Harness/>);const trigger=screen.getByRole('button',{name:'Choose folder'});trigger.focus();fireEvent.click(trigger);
 const dialog=screen.getByRole('dialog',{name:'Choose the market-data folder'});expect(dialog).toHaveClass('su-lake-folder-panel');expect(document.querySelector('.stellar-app')).toHaveAttribute('inert');expect(screen.getByRole('button',{name:'Close folder picker'})).toHaveFocus();
 await waitFor(()=>expect(browse).toHaveBeenCalled());fireEvent.change(screen.getByLabelText('Location name'),{target:{value:'Keep source draft'}});fireEvent.click(screen.getByRole('button',{name:'Browse folders'}));
 expect(screen.getByLabelText('Location name')).toHaveValue('Keep source draft');expect(choose).not.toHaveBeenCalled();
 screen.getByRole('button',{name:'Close folder picker'}).focus();fireEvent.keyDown(document,{key:'Tab',shiftKey:true});expect(screen.getByRole('button',{name:'Cancel'})).toHaveFocus();
 fireEvent.keyDown(document,{key:'Escape'});expect(screen.queryByRole('dialog')).not.toBeInTheDocument();expect(trigger).toHaveFocus();expect(document.querySelector('.stellar-app')).not.toHaveAttribute('inert');expect(choose).not.toHaveBeenCalled();
});
it('retains the Current dialog root and original Escape dismissal',async()=>{
 useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}}));render(<Harness/>);fireEvent.click(screen.getByRole('button',{name:'Choose folder'}));await waitFor(()=>expect(volumes).toHaveBeenCalled());expect(screen.getByRole('dialog')).toHaveClass('su-lake-folder-backdrop');expect(document.querySelector('.stellar-app')).not.toHaveAttribute('inert');fireEvent.keyDown(window,{key:'Escape'});expect(screen.queryByRole('dialog')).not.toBeInTheDocument();expect(choose).not.toHaveBeenCalled();
});
