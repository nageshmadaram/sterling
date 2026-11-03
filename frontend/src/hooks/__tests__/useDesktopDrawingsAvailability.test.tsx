import {act,cleanup,renderHook} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {DESKTOP_DRAWINGS_QUERY,useDesktopDrawingsAvailability} from '../useDesktopDrawingsAvailability';

afterEach(()=>{cleanup();vi.unstubAllGlobals();});

it('fails closed without an available desktop media-query API',()=>{
  vi.stubGlobal('matchMedia',undefined);
  expect(renderHook(()=>useDesktopDrawingsAvailability()).result.current).toBe(false);
});

it('requires a desktop-sized, fine-pointer, hover-capable media match',()=>{
  const match=vi.fn((query:string)=>({
    matches:query===DESKTOP_DRAWINGS_QUERY,
    addEventListener:vi.fn(),
    removeEventListener:vi.fn(),
  }));
  vi.stubGlobal('matchMedia',match);
  expect(renderHook(()=>useDesktopDrawingsAvailability()).result.current).toBe(true);
  expect(match).toHaveBeenCalledWith('(min-width: 1024px) and (hover: hover) and (pointer: fine)');
});

it('reacts to viewport/device changes without requiring a page reload',()=>{
  let matched=true;
  const listeners=new Set<(event:MediaQueryListEvent)=>void>();
  const mql={
    get matches(){return matched;},
    addEventListener:(_type:string,callback:(event:MediaQueryListEvent)=>void)=>{listeners.add(callback);},
    removeEventListener:(_type:string,callback:(event:MediaQueryListEvent)=>void)=>{listeners.delete(callback);},
  };
  vi.stubGlobal('matchMedia',vi.fn(()=>mql));
  const {result,unmount}=renderHook(()=>useDesktopDrawingsAvailability());
  expect(result.current).toBe(true);
  act(()=>{
    matched=false;
    listeners.forEach(callback=>callback({matches:false} as MediaQueryListEvent));
  });
  expect(result.current).toBe(false);
  act(()=>{
    matched=true;
    listeners.forEach(callback=>callback({matches:true} as MediaQueryListEvent));
  });
  expect(result.current).toBe(true);
  unmount();
  expect(listeners.size).toBe(0);
});
