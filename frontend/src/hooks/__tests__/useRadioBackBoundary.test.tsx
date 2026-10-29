import {act,cleanup,fireEvent,renderHook} from '@testing-library/react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {useMediaBackBoundary,useRadioBackBoundary} from '../useRadioBackBoundary';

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
  expect(window.history.state.sterlingMediaBoundary).toMatch(/^radio:/);
  // Simulate browser having moved to the previous /tv history entry just
  // before delivering its popstate; the guard must restore /radio instantly.
  act(()=>{
    window.history.replaceState({},'', '/tv');
    fireEvent.popState(window);
  });
  expect(window.location.pathname).toBe('/radio');
  expect(back).toHaveBeenCalledOnce();
  expect(window.history.state.sterlingMediaBoundary).toMatch(/^radio:/);
  hook.unmount();
});

it('does not swallow the inner Echo Back action for search, library and player layers',()=>{
  const back=vi.fn();
  const hook=renderHook(()=>useRadioBackBoundary(true,back));
  const marker=window.history.state.sterlingMediaBoundary;
  act(()=>{
    window.history.pushState({...window.history.state,sterlingLayer:'radio-search'},'','/radio');
    window.history.replaceState({sterlingMediaBoundary:marker},'','/radio');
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
  expect(window.history.state.sterlingMediaBoundary).toBeUndefined();
  act(()=>{
    window.history.pushState({},'','/tv');
    fireEvent.popState(window);
  });
  expect(window.location.pathname).toBe('/tv');
  expect(back).not.toHaveBeenCalled();
  hook.unmount();
});

it('keeps phone Back in TV after an explicit Echo -> TV workspace switch',()=>{
  window.history.replaceState({},'','/radio');
  const radioBack=vi.fn(),tvBack=vi.fn();
  const hook=renderHook(({mode,onBack})=>useMediaBackBoundary(mode,onBack),{
    initialProps:{mode:'radio' as 'radio'|'tv',onBack:radioBack}
  });
  expect(window.history.state.sterlingMediaBoundary).toMatch(/^radio:/);
  act(()=>window.history.pushState({},'','/tv'));
  hook.rerender({mode:'tv',onBack:tvBack});
  expect(window.history.state.sterlingMediaBoundary).toMatch(/^tv:/);
  act(()=>{
    // Simulate the browser popping back to the previous Echo workspace.
    window.history.replaceState({sterlingMediaBoundary:'radio:old'},'','/radio');
    fireEvent.popState(window);
  });
  expect(window.location.pathname).toBe('/tv');
  expect(window.history.state.sterlingMediaBoundary).toMatch(/^tv:/);
  expect(tvBack).toHaveBeenCalledOnce();
  expect(radioBack).not.toHaveBeenCalled();
  hook.unmount();
});

it('lets nested TV search, library and player Back entries unwind without changing modes',()=>{
  window.history.replaceState({},'','/tv');
  const tvBack=vi.fn();
  const hook=renderHook(()=>useMediaBackBoundary('tv',tvBack));
  const marker=window.history.state.sterlingMediaBoundary;
  act(()=>{
    window.history.pushState({...window.history.state,sterlingLayer:'tv-search'},'','/tv');
    window.history.replaceState({sterlingMediaBoundary:marker},'','/tv');
    fireEvent.popState(window);
  });
  expect(tvBack).not.toHaveBeenCalled();
  expect(window.location.pathname).toBe('/tv');
  hook.unmount();
});

it('clears the previous mode root marker on explicit navigation but not older mode entries',()=>{
  const back=vi.fn();
  const hook=renderHook(({mode})=>useMediaBackBoundary(mode,back),{
    initialProps:{mode:'radio' as 'radio'|'tv'}
  });
  act(()=>window.history.pushState({},'','/tv'));
  hook.rerender({mode:'tv'});
  expect(window.history.state.sterlingMediaBoundary).toMatch(/^tv:/);
  hook.rerender({mode:'radio'});
  expect(window.history.state.sterlingMediaBoundary).toMatch(/^radio:/);
  hook.unmount();
  expect(window.history.state.sterlingMediaBoundary).toBeUndefined();
});

it('does not install a phone history boundary on desktop',()=>{
  vi.stubGlobal('innerWidth',1440);
  const back=vi.fn();
  const hook=renderHook(()=>useRadioBackBoundary(true,back));
  expect(window.history.state.sterlingMediaBoundary).toBeUndefined();
  hook.unmount();
});
