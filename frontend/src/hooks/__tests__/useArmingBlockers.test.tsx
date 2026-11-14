import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { armingBlockers, useArmMasterAuto } from '../useArmingBlockers';

const h = vi.hoisted(() => ({
  readiness: { ready_for_live: true, blockers: [] as string[] } as any,
  refetchError: false,
  confirmAnswer: true,
  confirmCalls: [] as any[],
  mutateAsync: vi.fn(async () => ({})),
  notify: vi.fn(),
}));

vi.mock('../useSterlingKiteEngine', () => ({
  useEngineReadiness: () => ({
    data: h.readiness,
    refetch: async () => (h.refetchError ? { isError: true, data: undefined } : { isError: false, data: h.readiness }),
  }),
  useEngineConfig: () => ({ data: { risk_pct: 1, max_daily_loss_pct: 2 } }),
  usePatchEngineConfig: () => ({ mutateAsync: h.mutateAsync, isPending: false }),
}));
vi.mock('../useLiveStatus', async (importOriginal) => ({
  ...await importOriginal<typeof import('../useLiveStatus')>(),
  useLiveStatus: () => ({ data: { available: false } }),
}));
vi.mock('../../components/kite/ConfirmDialog', () => ({
  useConfirm: () => async (opts: any) => { h.confirmCalls.push(opts); return h.confirmAnswer; },
}));
vi.mock('../../store/useKiteNotifications', () => ({ notifyOrder: h.notify }));

beforeEach(() => {
  h.readiness = { ready_for_live: true, blockers: [] };
  h.refetchError = false;
  h.confirmAnswer = true;
  h.confirmCalls = [];
  h.mutateAsync.mockClear();
  h.notify.mockClear();
});

// Audit 2026-11-13 UI-ST-01-2: every master ALGO arm uses the same gate.
describe('armingBlockers', () => {
  it('merges server blockers with safe mode, live execution and recovery', () => {
    const live = {
      safeMode: { state: 'SAFE', reason: 'broker drift' }, liveExecution: false, killSwitch: true,
      recoveryState: 'NEEDS_ATTENTION',
    } as any;
    const out = armingBlockers({ blockers: ['No daily loss limit is set.'] } as any, live);
    expect(out[0]).toBe('No daily loss limit is set.');
    expect(out.some((b) => /Safe mode is ON \(broker drift\)/.test(b))).toBe(true);
    expect(out.some((b) => /Kill switch is on/.test(b))).toBe(true);
  });
  it('is empty when nothing blocks', () => {
    expect(armingBlockers({ blockers: [] } as any, null)).toEqual([]);
  });
});

describe('useArmMasterAuto', () => {
  it('refuses with the reasons and never asks or writes while blockers exist', async () => {
    h.readiness = { ready_for_live: false, blockers: ['The Zerodha session is logged out or expired.'] };
    const { result } = renderHook(() => useArmMasterAuto());
    let armed: boolean | undefined;
    await act(async () => { armed = await result.current.arm(); });
    expect(armed).toBe(false);
    expect(h.confirmCalls).toHaveLength(0);
    expect(h.mutateAsync).not.toHaveBeenCalled();
    expect(h.notify.mock.calls[0][0].message).toContain('The Zerodha session is logged out or expired.');
  });

  it('refuses when readiness cannot be read', async () => {
    h.refetchError = true;
    const { result } = renderHook(() => useArmMasterAuto());
    await act(async () => { await result.current.arm(); });
    expect(h.mutateAsync).not.toHaveBeenCalled();
  });

  it('asks a LIVE real-money confirm naming the risk, then writes auto_execute', async () => {
    const { result } = renderHook(() => useArmMasterAuto());
    let armed: boolean | undefined;
    await act(async () => { armed = await result.current.arm(); });
    expect(armed).toBe(true);
    const opts = h.confirmCalls[0];
    expect(opts.title).toMatch(/LIVE \(real money\)/);
    expect(opts.body).toContain('REAL orders on your Zerodha account');
    expect(opts.body).toContain('up to 1% of F&O capital per trade');
    expect(opts.body).toContain('2% daily loss');
    expect(opts.danger).toBe(true);
    expect(h.mutateAsync).toHaveBeenCalledWith({ auto_execute: true });
  });

  it('a cancelled confirm writes nothing', async () => {
    h.confirmAnswer = false;
    const { result } = renderHook(() => useArmMasterAuto());
    await act(async () => { await result.current.arm(); });
    expect(h.mutateAsync).not.toHaveBeenCalled();
  });

  it('shows the server refusal when the write is rejected', async () => {
    h.mutateAsync.mockRejectedValueOnce(new Error('Auto-execute was not enabled. The drawdown breaker is HALT.'));
    const { result } = renderHook(() => useArmMasterAuto());
    let armed: boolean | undefined;
    await act(async () => { armed = await result.current.arm(); });
    expect(armed).toBe(false);
    expect(h.notify.mock.calls.at(-1)?.[0].message).toContain('drawdown breaker is HALT');
  });
});
