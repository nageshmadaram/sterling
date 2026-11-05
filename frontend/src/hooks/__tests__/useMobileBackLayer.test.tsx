import {afterEach, expect, it, vi} from 'vitest';
import {cleanup, renderHook} from '@testing-library/react';
import {useMobileBackLayer} from '../useMobileBackLayer';
afterEach(() => {cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();window.history.replaceState({},'','/');});

it('retains a vetoed Back layer for repeated presses, then dismisses normally', () => {
  vi.stubGlobal('innerWidth',390);
  const close = vi.fn<() => void | boolean>().mockReturnValue(false);
  renderHook(() => useMobileBackLayer(true,close,'draft'));
  const layer = window.history.state.sterlingLayer;
  for (let press = 0; press < 2; press++) {
    window.history.replaceState({},'','/');
    window.dispatchEvent(new PopStateEvent('popstate',{state:{}}));
    expect(window.history.state.sterlingLayer).toBe(layer);
  }
  expect(close).toHaveBeenCalledTimes(2);
  close.mockReturnValue(undefined);
  window.history.replaceState({},'','/');
  window.dispatchEvent(new PopStateEvent('popstate',{state:{}}));
  expect(close).toHaveBeenCalledTimes(3);
  expect(window.history.state.sterlingLayer).toBeUndefined();
});

it('keeps legacy void callbacks dismissible', () => {
  vi.stubGlobal('innerWidth',390);
  const close = vi.fn();
  renderHook(() => useMobileBackLayer(true,close,'legacy'));
  window.history.replaceState({},'','/');
  window.dispatchEvent(new PopStateEvent('popstate',{state:{}}));
  expect(close).toHaveBeenCalledOnce();
  expect(window.history.state.sterlingLayer).toBeUndefined();
});
