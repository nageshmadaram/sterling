import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {usePreferenceSync} from '../appearance/preferences';
import {EditionPicker} from './EditionPicker';
import {useEditionStore} from './editionStore';
import {resetDraftGuard,setDraftDirty} from '../components/kite/config/unsavedDraftGuard';
import {useOrderWindowStore} from '../store/useOrderWindowStore';
beforeEach(()=>{usePreferenceSync.setState({state:'saved',error:''});useEditionStore.getState().clear();useEditionStore.getState().bind({tenant:'test',user:'test'});resetDraftGuard();vi.stubGlobal('requestAnimationFrame',(fn:FrameRequestCallback)=>{fn(0);return 1;});});
afterEach(()=>{cleanup();vi.unstubAllGlobals();useOrderWindowStore.getState().closeOrderWindow();resetDraftGuard();});
it('previews a radio choice until explicit apply and supports Undo',()=>{render(<EditionPicker/>);fireEvent.click(screen.getByRole('radio',{name:/Studio/}));expect(useEditionStore.getState().pref.edition).toBe('current');fireEvent.click(screen.getByRole('button',{name:'Apply version'}));expect(useEditionStore.getState().pref.edition).toBe('studio');fireEvent.click(screen.getByRole('button',{name:'Undo'}));expect(useEditionStore.getState().pref.edition).toBe('current');});
it('Cancel resets the proposed choice without writing preferences',()=>{render(<EditionPicker/>);fireEvent.click(screen.getByRole('radio',{name:/Studio/}));fireEvent.click(screen.getByRole('button',{name:'Cancel'}));expect(screen.getByRole('radio',{name:/Current/})).toBeChecked();expect(localStorage.getItem('sterling.ui.edition.v1:test:test')).toBeNull();});
it('retains drafts and order tickets rather than dismissing them on Apply',()=>{render(<EditionPicker/>);fireEvent.click(screen.getByRole('radio',{name:/Studio/}));setDraftDirty('settings',true);fireEvent.click(screen.getByRole('button',{name:'Apply version'}));expect(useEditionStore.getState().pref.edition).toBe('current');expect(screen.getByRole('status')).toHaveTextContent('Finish the current action first');resetDraftGuard();useOrderWindowStore.getState().openOrderWindow({symbol:'TEST',exchange:'NSE',initialSide:'BUY'});fireEvent.click(screen.getByRole('button',{name:'Apply version'}));expect(useEditionStore.getState().pref.edition).toBe('current');expect(useOrderWindowStore.getState().isOpen).toBe(true);});

it('waits for Current preference writes before applying the selected edition',()=>{
 usePreferenceSync.setState({state:'pending'});render(<EditionPicker/>);fireEvent.click(screen.getByRole('radio',{name:/Studio/}));expect(screen.getByRole('button',{name:'Apply version'})).toBeDisabled();expect(screen.getByRole('status')).toHaveTextContent('Saving current preferences');expect(useEditionStore.getState().pref.edition).toBe('current');
 act(()=>usePreferenceSync.setState({state:'saved'}));fireEvent.click(screen.getByRole('button',{name:'Apply version'}));expect(useEditionStore.getState().pref.edition).toBe('studio');
});

it('tracks a pending API write before enabling Apply and does not auto-apply after it settles',async()=>{
 const {api}=await import('../utils/api');let settle!:(value:Response)=>void;vi.stubGlobal('fetch',vi.fn(()=>new Promise<Response>(resolve=>{settle=resolve;})));
 render(<EditionPicker/>);fireEvent.click(screen.getByRole('radio',{name:/Studio/}));let request!:Promise<unknown>;
 act(()=>{request=api.post('/api/v1/ui-validation/picker',{});});expect(screen.getByRole('button',{name:'Apply version'})).toBeDisabled();expect(screen.getByRole('status')).toHaveTextContent('Finish the current action first');
 await act(async()=>{settle(new Response(JSON.stringify({ok:true}),{status:200,headers:{'Content-Type':'application/json'}}));await request;});expect(screen.getByRole('button',{name:'Apply version'})).toBeEnabled();expect(useEditionStore.getState().pref.edition).toBe('current');
 fireEvent.click(screen.getByRole('button',{name:'Apply version'}));expect(useEditionStore.getState().pref.edition).toBe('studio');act(()=>{request=api.post('/api/v1/ui-validation/palette',{});});expect(screen.getByLabelText('Studio palette')).toBeDisabled();expect(screen.getByLabelText('Studio density')).toBeDisabled();await act(async()=>{settle(new Response(JSON.stringify({ok:true}),{status:200,headers:{'Content-Type':'application/json'}}));await request;});expect(screen.getByLabelText('Studio palette')).toBeEnabled();expect(useEditionStore.getState().pref.tone).toBe('light');
});
