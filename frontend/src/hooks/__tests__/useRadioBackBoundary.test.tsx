import {act,cleanup,fireEvent,renderHook} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {useRadioBackBoundary} from '../useRadioBackBoundary';

beforeEach(()=>{
  vi.stubGlobal('innerWidth',390);
  window.history.replaceState({},'', '/radio');
});
afterEach(()=>{
  cleanup();
  window.history.replaceState({},'', '/');
  vi.unstubAllGlobals();
});

it('keeps Android Back inside Echo instead of reopening the previously visited TV workspace',()=>{
  const back=vi.fn();
  const hook=renderHook(()=>useRadioBackBoundary(true,back));
  expect(window.history.state.sterlingEchoBoundary).toMatch(/^echo:/);
  // Simulate browser having moved to the previous /tv history entry just
  // before delivering its popstate; the guard must restore /radio instantly.
  act(()=>{
    window.history.replaceState({},'', '/tv');
    fireEvent.popState(window);
  });
  expect(window.location.pathname).toBe('/radio');
  expect(back).toHaveBeenCalledOnce();
  expect(window.history.state.sterlingEchoBoundary).toMatch(/^echo:/);
  hook.unmount();
});

it('does not swallow the inner Echo Back action for search, library and player layers',()=>{
  const back=vi.fn();
  const hook=renderHook(()=>useRadioBackBoundary(true,back));
  const marker=window.history.state.sterlingEchoBoundary;
  act(()=>{
    window.history.pushState({...window.history.state,sterlingLayer:'radio-search'},'','/radio');
    window.history.replaceState({sterlingEchoBoundary:marker},'','/radio');
    fireEvent.popState(window);
  });
  expect(back).not.toHaveBeenCalled();
  expect(window.location.pathname).toBe('/radio');
  hook.unmount();
});

it('allows explicit workspace switching without retaining an active Echo Back interceptor',()=>{
  const back=vi.fn();
  const hook=renderHook(({active})=>useRadioBackBoundary(active,back),{initialProps:{active:true}});
  hook.rerender({active:false});
  expect(window.history.state.sterlingEchoBoundary).toBeUndefined();
  act(()=>{
    window.history.pushState({},'','/tv');
    fireEvent.popState(window);
  });
  expect(window.location.pathname).toBe('/tv');
  expect(back).not.toHaveBeenCalled();
  hook.unmount();
});

it('does not install a phone history boundary on desktop',()=>{
  vi.stubGlobal('innerWidth',1440);
  const back=vi.fn();
  const hook=renderHook(()=>useRadioBackBoundary(true,back));
  expect(window.history.state.sterlingEchoBoundary).toBeUndefined();
  hook.unmount();
});
