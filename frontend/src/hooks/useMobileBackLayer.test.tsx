// @vitest-environment jsdom
import {act,renderHook} from '@testing-library/react';
import {afterEach,expect,it,vi} from 'vitest';
import {useMobileBackLayer} from './useMobileBackLayer';

afterEach(()=>{vi.restoreAllMocks();});

it('registers tablet-width 930px navigation overlays for hardware Back',()=>{
  const previous=window.history.state;
  const width=Object.getOwnPropertyDescriptor(window,'innerWidth');
  Object.defineProperty(window,'innerWidth',{configurable:true,value:930});
  const close=vi.fn();
  let unmount:(()=>void)|undefined;
  try {
    ({unmount}=renderHook(()=>useMobileBackLayer(true,close,'tablet-navigation')));
    expect(window.history.state?.sterlingLayer).toMatch(/^tablet-navigation:/);
    act(()=>{
      window.history.replaceState(previous,'');
      window.dispatchEvent(new PopStateEvent('popstate',{state:previous}));
    });
    expect(close).toHaveBeenCalledOnce();
  } finally {
    unmount?.();
    window.history.replaceState(previous,'');
    if(width)Object.defineProperty(window,'innerWidth',width);
  }
});
