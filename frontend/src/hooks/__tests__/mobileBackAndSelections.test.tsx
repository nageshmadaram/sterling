import React,{useState} from 'react';
import {act,cleanup,fireEvent,render,renderHook} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {useMobileBackLayer} from '../useMobileBackLayer';
import {useSavedSelection} from '../useSavedSelection';
import {isPreferenceKey} from '../../appearance/preferenceKeys';
afterEach(()=>{cleanup();vi.unstubAllGlobals();sessionStorage.clear();localStorage.clear();history.replaceState(null,'');});
it('mobile Back dismisses the top layer',()=>{
 vi.stubGlobal('innerWidth',390);const closed=vi.fn();
 function Layer(){const [open,setOpen]=useState(true);useMobileBackLayer(open,()=>{closed();setOpen(false);},'test-overlay');return open?<div role="dialog">Overlay</div>:<p>Closed</p>;}
 const screen=render(<Layer/>);
 expect(history.state.sterlingLayer).toContain('test-overlay');
 act(()=>{history.replaceState(null,'');fireEvent.popState(window);});
 expect(closed).toHaveBeenCalledOnce();expect(screen.queryByRole('dialog')).toBeNull();
});
it('restores only page navigation in this browser session',()=>{
 const first=renderHook(()=>useSavedSelection<string>('workspace.nav','dashboard'));
 act(()=>first.result.current[1]('pcr'));first.unmount();
 expect(renderHook(()=>useSavedSelection<string>('workspace.nav','dashboard')).result.current[0]).toBe('pcr');
 expect(isPreferenceKey('sterling.selection.workspace.nav')).toBe(false);
 expect(isPreferenceKey('sterling.experience.options.v1')).toBe(true);
 const filter=renderHook(()=>useSavedSelection<string>('board.query',''));
 act(()=>filter.result.current[1]('SBIN'));filter.unmount();
 expect(renderHook(()=>useSavedSelection<string>('board.query','')).result.current[0]).toBe('');
});
it('removes a dismissed lower layer from the replacement overlay history',()=>{
 vi.stubGlobal('innerWidth',390);
 const lower=renderHook(({open})=>useMobileBackLayer(open,()=>{},'search'),{initialProps:{open:true}});
 const upper=renderHook(()=>useMobileBackLayer(true,()=>{},'ticket'));
 lower.rerender({open:false});upper.unmount();
 expect(history.state?.sterlingLayer).toBeUndefined();lower.unmount();
});

it('Home dismisses every nested mobile overlay without invoking Back',()=>{
 vi.stubGlobal('innerWidth',390);
 const closeLower=vi.fn(),closeUpper=vi.fn();
 function Layer({id,onClose}:{id:string;onClose:()=>void}) {
   useMobileBackLayer(true,onClose,id);
   return <div role="dialog">{id}</div>;
 }
 const rendered=render(<><Layer id="search" onClose={closeLower}/><Layer id="order" onClose={closeUpper}/></>);
 act(()=>window.dispatchEvent(new Event('sterling-home')));
 expect(closeLower).toHaveBeenCalledOnce();
 expect(closeUpper).toHaveBeenCalledOnce();
 rendered.unmount();
});


it('restores an explicitly persisted SuperTrend mode filter after unmount and refresh',()=>{
 const first=renderHook(()=>useSavedSelection<string>('supertrend.board.modes','',undefined,'local'));
 expect(first.result.current[0]).toBe('');
 act(()=>first.result.current[1]('scalping,swing'));
 expect(localStorage.getItem('sterling.board.filters.v1.supertrend.board.modes')).toBe('"scalping,swing"');
 first.unmount();
 const restored=renderHook(()=>useSavedSelection<string>('supertrend.board.modes','',undefined,'local'));
 expect(restored.result.current[0]).toBe('scalping,swing');
 expect(isPreferenceKey('sterling.board.filters.v1.supertrend.board.modes')).toBe(true);
});

it('restores each signal board independently and never persists unrequested ephemeral selections',()=>{
 const snapback=renderHook(()=>useSavedSelection<string>('snapback.modes','',undefined,'local'));
 act(()=>snapback.result.current[1]('intraday'));
 snapback.unmount();
 const other=renderHook(()=>useSavedSelection<string>('gamma_move.modes','',undefined,'local'));
 expect(other.result.current[0]).toBe('');
 other.unmount();
 expect(renderHook(()=>useSavedSelection<string>('snapback.modes','',undefined,'local')).result.current[0]).toBe('intraday');
 const temporary=renderHook(()=>useSavedSelection<string>('board.query',''));
 act(()=>temporary.result.current[1]('NIFTY'));temporary.unmount();
 expect(renderHook(()=>useSavedSelection<string>('board.query','')).result.current[0]).toBe('');
 expect(localStorage.getItem('sterling.board.filters.v1.board.query')).toBeNull();
});

it('restores display toggles, functional updates and saved Snapback scan mode choices',()=>{
 const ended=renderHook(()=>useSavedSelection<boolean>('snapback.ended',false,undefined,'local'));
 act(()=>ended.result.current[1](previous=>!previous));
 expect(ended.result.current[0]).toBe(true);
 ended.unmount();
 expect(renderHook(()=>useSavedSelection<boolean>('snapback.ended',false,undefined,'local')).result.current[0]).toBe(true);
 const scans=renderHook(()=>useSavedSelection<string>('snapback.scanModes','',undefined,'local'));
 act(()=>scans.result.current[1]('["scalp","swing"]'));scans.unmount();
 expect(renderHook(()=>useSavedSelection<string>('snapback.scanModes','',undefined,'local')).result.current[0]).toBe('["scalp","swing"]');
});

it('keeps a corrupted or blocked persisted preference from breaking the board',()=>{
 localStorage.setItem('sterling.board.filters.v1.supertrend.board.modes','{');
 expect(renderHook(()=>useSavedSelection<string>('supertrend.board.modes','',undefined,'local')).result.current[0]).toBe('');
 localStorage.setItem('sterling.board.filters.v1.snapback.today','"unexpected string"');
 expect(renderHook(()=>useSavedSelection<boolean>('snapback.today',true,undefined,'local')).result.current[0]).toBe(true);
 expect(isPreferenceKey('sterling.board.filters.v1.snapback.today')).toBe(true);
 expect(isPreferenceKey('sterling.page.workspace.nav')).toBe(false);
});
