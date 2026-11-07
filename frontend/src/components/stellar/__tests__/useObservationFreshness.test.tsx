import {act, cleanup, fireEvent, renderHook} from '@testing-library/react';
import {afterEach, beforeEach, expect, it, vi} from 'vitest';
import {isObservationFresh, useObservationFreshness} from '../useObservationFreshness';

beforeEach(() => {vi.useFakeTimers();vi.setSystemTime(new Date('2026-11-07T00:00:00Z'));});
afterEach(() => {cleanup();vi.useRealTimers();});

it('expires an observation at its deadline even when the query has no error or update', () => {
  const stamp = Date.now();
  const {result} = renderHook(() => useObservationFreshness(stamp, 35_000));
  expect(result.current).toBe(true);
  act(() => vi.advanceTimersByTime(34_999));
  expect(result.current).toBe(true);
  act(() => vi.advanceTimersByTime(1));
  expect(result.current).toBe(false);
  expect(vi.getTimerCount()).toBe(0);
});

it('replaces the old deadline when a confirmed observation arrives', () => {
  const first = Date.now();
  const {result, rerender} = renderHook(({stamp}) => useObservationFreshness(stamp, 35_000), {initialProps:{stamp:first}});
  act(() => vi.advanceTimersByTime(20_000));
  rerender({stamp:Date.now()});
  act(() => vi.advanceTimersByTime(15_000));
  expect(result.current).toBe(true);
  act(() => vi.advanceTimersByTime(20_000));
  expect(result.current).toBe(false);
});

it.each(['focus','visibilitychange'])('rechecks on %s after a suspended clock without waiting for a query', event => {
  const stamp = Date.now();
  const {result} = renderHook(() => useObservationFreshness(stamp, 35_000));
  vi.setSystemTime(stamp + 70_000);
  if (event === 'focus') fireEvent.focus(window);
  else fireEvent(document, new Event('visibilitychange'));
  expect(result.current).toBe(false);
  expect(vi.getTimerCount()).toBe(0);
});

it.each([0,-1,NaN,Infinity])('never confirms an invalid or missing timestamp %s', stamp => {
  const {result} = renderHook(() => useObservationFreshness(stamp, 35_000));
  expect(result.current).toBe(false);
  expect(vi.getTimerCount()).toBe(0);
});

it('does not confirm future observations or invalid age limits', () => {
  expect(isObservationFresh(Date.now() + 1, 35_000)).toBe(false);
  for (const limit of [0,-1,NaN,Infinity]) expect(isObservationFresh(Date.now(), limit)).toBe(false);
});

it('cleans up the pending deadline when the view unmounts', () => {
  const {unmount} = renderHook(() => useObservationFreshness(Date.now(), 35_000));
  expect(vi.getTimerCount()).toBe(1);
  unmount();
  expect(vi.getTimerCount()).toBe(0);
});
