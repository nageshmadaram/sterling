import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api';
import { describeSimError } from '../../hooks/useSim';

const json = (status: number, body: unknown = {}) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

afterEach(() => vi.unstubAllGlobals());

// Audit 2026-11-13: a refused arm must tell the user WHY, wherever it is shown.
describe('a 409 readiness refusal keeps its reasons', () => {
  const body = { detail: {
    error: 'auto_execute_blocked',
    message: 'Automatic entry was not turned on. Resolve these first.',
    reasons: ['The Zerodha session is logged out or expired. Log in again in Connect.', 'The drawdown breaker is HALT.'],
  } };

  it('in the error message (every toast)', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => json(409, body)));
    const err = await api.put('/api/v1/config/gamma-move', { auto_execute: true }).catch((e: Error & { status?: number }) => e) as Error & { status?: number };
    expect(err.status).toBe(409);
    expect(err.message).toBe(
      'Automatic entry was not turned on. Resolve these first. '
      + 'The Zerodha session is logged out or expired. Log in again in Connect. The drawdown breaker is HALT.');
  });

  it('as a list in the strategy mode selector', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => json(409, body)));
    const err = await api.put('/api/v1/sim/strategy/gamma/mode', { mode: 'AUTO' }).catch((e) => e);
    const view = describeSimError(err);
    expect(view.reasons).toEqual(body.detail.reasons);
    expect(view.text).toMatch(/Fix these first/);
  });
});
