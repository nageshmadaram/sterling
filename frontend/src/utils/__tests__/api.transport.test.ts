import { afterEach, expect, it, vi } from 'vitest';
import { api } from '../api';
import { clearAuthTokens } from '../auth';

afterEach(() => {
  vi.restoreAllMocks();
  clearAuthTokens();
});

it('provides an authenticated uncached response for streaming endpoints', async () => {
  sessionStorage.setItem('sterling.auth.access', 'stream-access');
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response(': keep-alive\n\n', { headers: { 'Content-Type': 'text/event-stream' } }),
  );
  const controller = new AbortController();

  const response = await api.getResponse('/api/v1/simulation/stream', {
    signal: controller.signal,
    headers: { Accept: 'text/event-stream' },
  });

  expect(response.headers.get('content-type')).toContain('text/event-stream');
  const [url, options] = fetchMock.mock.calls[0];
  expect(String(url)).toContain('/api/v1/simulation/stream');
  expect(options?.cache).toBe('no-store');
  expect(new Headers(options?.headers).get('Authorization')).toBe('Bearer stream-access');
  expect(new Headers(options?.headers).get('Accept')).toBe('text/event-stream');
  expect(options?.signal?.aborted).toBe(false);
  controller.abort();
  expect(options?.signal?.aborted).toBe(true);
});

it('passes cancellation through write methods without adding write timeouts', async () => {
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    new Response('{}', { headers: { 'Content-Type': 'application/json' } }),
  );
  const controller = new AbortController();

  await api.put('/api/v1/settings/example', { value: 'test' }, { signal: controller.signal });

  const [, options] = fetchMock.mock.calls[0];
  expect(options?.signal).toBe(controller.signal);
  expect(options?.cache).toBe('no-store');
});
