import {usePreferenceSync} from '../appearance/preferences';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {EditionUndo} from './EditionUndo';
import {useEditionStore} from './editionStore';
import {applyEdition} from './editionTransition';
import {resetDraftGuard,setDraftDirty} from '../components/kite/config/unsavedDraftGuard';

beforeEach(()=>{usePreferenceSync.setState({state:'saved',error:''});vi.useFakeTimers();useEditionStore.getState().clear();resetDraftGuard();vi.stubGlobal('requestAnimationFrame',()=>1);});
afterEach(()=>{cleanup();useEditionStore.getState().clear();resetDraftGuard();vi.useRealTimers();vi.unstubAllGlobals();});
function change(){act(()=>{applyEdition({...useEditionStore.getState().pref,edition:'studio'});});}
it('keeps guarded Undo outside Appearance and clears it after eight seconds',()=>{
 render(<EditionUndo/>);change();expect(screen.getByRole('button',{name:'Undo'})).toBeVisible();
 act(()=>usePreferenceSync.setState({state:'pending'}));fireEvent.click(screen.getByRole('button',{name:'Undo'}));expect(useEditionStore.getState().pref.edition).toBe('studio');act(()=>usePreferenceSync.setState({state:'saved'}));
 setDraftDirty('existing-draft',true);fireEvent.click(screen.getByRole('button',{name:'Undo'}));expect(useEditionStore.getState().pref.edition).toBe('studio');
 resetDraftGuard();fireEvent.click(screen.getByRole('button',{name:'Undo'}));expect(useEditionStore.getState().pref.edition).toBe('current');expect(screen.queryByRole('button',{name:'Undo'})).toBeNull();
 change();act(()=>vi.advanceTimersByTime(8000));expect(screen.queryByRole('button',{name:'Undo'})).toBeNull();
});
it('pauses on focus and does not offer another account the previous account’s Undo',()=>{
 render(<EditionUndo/>);change();act(()=>vi.advanceTimersByTime(3000));fireEvent.focus(screen.getByRole('button',{name:'Undo'}));
 act(()=>vi.advanceTimersByTime(10000));expect(screen.getByRole('button',{name:'Undo'})).toBeVisible();
 fireEvent.blur(screen.getByRole('button',{name:'Undo'}),{relatedTarget:document.body});act(()=>vi.advanceTimersByTime(4999));expect(screen.getByRole('button',{name:'Undo'})).toBeVisible();
 act(()=>useEditionStore.getState().bind({tenant:'other',user:'other'}));expect(screen.queryByRole('button',{name:'Undo'})).toBeNull();expect(useEditionStore.getState().pref.edition).toBe('current');
});
