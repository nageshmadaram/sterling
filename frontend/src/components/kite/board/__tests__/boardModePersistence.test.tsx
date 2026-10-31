import { act, cleanup, renderHook } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { useBoardView } from '../useBoardView';

afterEach(() => { cleanup(); localStorage.clear(); sessionStorage.clear(); });

it('keeps a user-selected subset of modes after the signal board is remounted', () => {
 const first = renderHook(() => useBoardView([], {storageKey: 'snapback', endedByDefault:true}));
 expect(first.result.current.modes).toEqual([]);
 act(() => first.result.current.setModes(['scalping','swing']));
 expect(first.result.current.modes).toEqual(['scalping','swing']);
 first.unmount();
 const restored = renderHook(() => useBoardView([], {storageKey:'snapback', endedByDefault:true}));
 expect(restored.result.current.modes).toEqual(['scalping','swing']);
 expect(localStorage.getItem('sterling.board.filters.v1.snapback.modes')).toBe('"scalping,swing"');
});

it('persists Today, Closed and Best filters separately per board', () => {
 const first = renderHook(() => useBoardView([], {storageKey:'snapback', endedByDefault:true}));
 act(() => {
  first.result.current.setTodayOnly(true);
  first.result.current.setShowEnded(false);
  first.result.current.setBestOnly(true);
 });
 first.unmount();
 const restored = renderHook(() => useBoardView([], {storageKey:'snapback', endedByDefault:true}));
 expect(restored.result.current.todayOnly).toBe(true);
 expect(restored.result.current.showEnded).toBe(false);
 expect(restored.result.current.bestOnly).toBe(true);
 const other = renderHook(() => useBoardView([], {storageKey:'gamma_move', endedByDefault:true}));
 expect(other.result.current.todayOnly).toBe(false);
 expect(other.result.current.showEnded).toBe(true);
 expect(other.result.current.bestOnly).toBe(false);
});
