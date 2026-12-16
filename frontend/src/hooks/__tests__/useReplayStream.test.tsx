import { act, renderHook, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useReplayStream } from '../useReplayStream';
import { useReplayStore } from '../useReplayStore';
import { api } from '../../utils/api';

vi.mock('../../utils/api', () => ({
  api: { get: vi.fn(), getResponse: vi.fn() },
}));

describe('useReplayStream', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useReplayStore.getState().reset();
  });

  afterEach(() => {
    useReplayStore.getState().reset();
  });

  it('applies streamed frames and aborts the stream on unmount', async () => {
    const running = {
      ...useReplayStore.getState().status,
      state: 'running' as const,
      capabilities: {
        friction: false,
        contract_on_signal: false,
        absolute_seek: false,
        stream: true,
        delta_status: true,
        multi_day: false,
        resolutions: [],
      },
    };
    vi.mocked(api.get).mockResolvedValue(running);

    let streamController: ReadableStreamDefaultController<Uint8Array> | undefined;
    let streamSignal: AbortSignal | undefined;
    vi.mocked(api.getResponse).mockImplementation(async (_path, options) => {
      streamSignal = options?.signal;
      return new Response(new ReadableStream<Uint8Array>({
        start(controller) {
          streamController = controller;
        },
      }), { headers: { 'Content-Type': 'text/event-stream' } });
    });

    const hook = renderHook(() => useReplayStream(true));
    await waitFor(() => expect(api.getResponse).toHaveBeenCalledOnce());
    act(() => {
      streamController?.enqueue(new TextEncoder().encode('event: frame\ndata: {"pct":25}\n\n'));
    });
    await waitFor(() => expect(useReplayStore.getState().status.progress_pct).toBe(25));

    hook.unmount();
    expect(streamSignal?.aborted).toBe(true);
  });
});
