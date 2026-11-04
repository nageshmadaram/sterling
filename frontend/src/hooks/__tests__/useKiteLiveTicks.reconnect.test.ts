import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

class FakeSocket {
  static CONNECTING = 0; static OPEN = 1; static CLOSING = 2; static CLOSED = 3;
  static all: FakeSocket[] = [];
  readyState = 0; url: string;
  onopen: (() => void) | null = null; onclose: ((e: { code: number }) => void) | null = null;
  onerror: (() => void) | null = null; onmessage: ((e: { data: string }) => void) | null = null;
  sent: string[] = [];
  constructor(url: string) { this.url = url; FakeSocket.all.push(this); }
  send(data: string) { this.sent.push(data); }
  close() { if (this.readyState === 3) return; this.readyState = 3; queueMicrotask(() => this.onclose?.({ code: 1006 })); }
  open() { this.readyState = 1; this.onopen?.(); }
  fail() { this.readyState = 3; this.onerror?.(); this.onclose?.({ code: 1006 }); }
}

beforeEach(() => {
  vi.resetModules(); vi.useFakeTimers();
  FakeSocket.all = [];
  vi.stubGlobal('WebSocket', FakeSocket);
  sessionStorage.setItem('sterling.auth.access', 'a');
});
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); sessionStorage.clear(); });

describe('reconnect loop', () => {
  it('keeps retrying after a failed reconnect attempt and Retry now connects at once', async () => {
    const m = await import('../useKiteLiveTicks');
    const off = m.registerTokens([1]);
    expect(FakeSocket.all).toHaveLength(1);
    FakeSocket.all[0].open();
    FakeSocket.all[0].fail();                  // connection drops
    await vi.advanceTimersByTimeAsync(2_000);
    expect(FakeSocket.all.length).toBeGreaterThanOrEqual(2);
    FakeSocket.all.at(-1)!.fail();             // reconnect attempt fails
    await vi.advanceTimersByTimeAsync(5_000);
    expect(FakeSocket.all.length, 'a failed attempt must schedule another').toBeGreaterThanOrEqual(3);
    FakeSocket.all.at(-1)!.fail();
    const before = FakeSocket.all.length;
    m.reconnectLiveFeed();
    expect(FakeSocket.all.length).toBe(before + 1);
    off();
  });
});

describe('dead sockets', () => {
  it('abandons a connect that never opens and retries', async () => {
    const m = await import('../useKiteLiveTicks');
    const off = m.registerTokens([1]);
    expect(FakeSocket.all).toHaveLength(1);           // hangs in CONNECTING
    await vi.advanceTimersByTimeAsync(m.CONNECT_TIMEOUT_MS + 3_000);
    expect(FakeSocket.all.length).toBeGreaterThanOrEqual(2);
    off();
  });

  it('recovers when a socket closes without a close event', async () => {
    const m = await import('../useKiteLiveTicks');
    const off = m.registerTokens([1]);
    FakeSocket.all[0].open();
    FakeSocket.all[0].readyState = 3;                  // silently dead
    m.reconnectLiveFeed();
    expect(FakeSocket.all).toHaveLength(2);
    off();
  });
});
