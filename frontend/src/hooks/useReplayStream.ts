import { useEffect, useRef } from 'react';
import { api } from '../utils/api';
import { ServerSentEventParser, type ServerSentEvent } from '../utils/sse';
import {
  ReplaySignal,
  ReplayStatus,
  ReplayTrade,
  useReplayStore,
} from './useReplayStore';

const API = '/api/v1/simulation';

/* Poll cadences. The surface this replaced used ONE interval — 150 ms — that
   ran regardless of state, tab visibility or whether the dock was even open,
   and each response carried the entire signal and trade ledger. */
const POLL_RUNNING_MS = 500;
const POLL_PAUSED_MS = 2000;
const POLL_BACKGROUND_MS = 2000;
/** How long a connected stream may stay silent before we stop trusting it. */
const SSE_SILENCE_MS = 6000;

/**
 * Consecutive failed polls before we say so.
 *
 * One miss is a hiccup; several in a row means the engine is not answering —
 * and a dock that silently swallows every failure looks exactly like a dock
 * whose buttons do nothing, which is how this was reported.
 */
const UNREACHABLE_AFTER = 3;
/** First reconnect delay, and the value the budget is restored to on success. */
const INITIAL_BACKOFF_MS = 500;
let consecutiveFailures = 0;

function noteReachable() {
  if (consecutiveFailures === 0) return;
  consecutiveFailures = 0;
  const err = useReplayStore.getState().error;
  if (err?.code === 'engine_unreachable') useReplayStore.getState().setError(null);
}

function noteUnreachable() {
  consecutiveFailures += 1;
  if (consecutiveFailures < UNREACHABLE_AFTER) return;
  const store = useReplayStore.getState();
  if (store.error) return;
  store.setError({
    code: 'engine_unreachable',
    message: 'Cannot reach the replay engine. It may still be starting up.',
    at: Date.now(),
  });
}

async function fetchStatus(
  sinceEvents?: number,
  sinceTrades?: number,
  signal?: AbortSignal,
): Promise<ReplayStatus | null> {
  const qs =
    sinceEvents != null && sinceTrades != null
      ? `?since_events=${sinceEvents}&since_trades=${sinceTrades}`
      : '';
  try {
    const status = await api.get<ReplayStatus>(`${API}/status${qs}`, { signal });
    noteReachable();
    return status;
  } catch {
    if (!signal?.aborted) noteUnreachable();
    return null;
  }
}

/** Test seam — the failure counter is module-level and outlives a component. */
export function resetReplayReachability(): void {
  consecutiveFailures = 0;
}

/**
 * Fold a delta response into the store.
 *
 * `events_total` going DOWN means the ledger was truncated (a seek, or a new
 * session), so the client's offsets are stale and it must resync from scratch
 * rather than append onto a ledger that no longer exists.
 */
function applyStatus(next: ReplayStatus, wasDelta: boolean) {
  const store = useReplayStore.getState();
  const currentRun = store.status.run_id;
  if (currentRun && next.run_id && currentRun !== next.run_id) {
    store.setStatus(next);
    return;
  }
  if (!wasDelta) {
    store.setStatus(next);
    return;
  }
  const haveEvents = store.status.stats.events.length;
  const haveTrades = store.status.stats.trades.length;
  const totalEvents = next.events_total ?? haveEvents;
  const totalTrades = next.trades_total ?? haveTrades;

  if (totalEvents < haveEvents || totalTrades < haveTrades) {
    // The ledger was truncated (a seek, or a new session). Cut locally FIRST so
    // the tables never render rows the runner has deleted, then resync.
    store.truncateLedger(totalEvents, totalTrades);
    void fetchStatus().then((full) => full && store.setStatus(full));
    return;
  }

  store.applyFrame({
    state: next.state,
    config: next.config,
    current_time_iso: next.current_time_iso,
    current_date: next.current_date ?? (next.current_time_iso?.includes('T') ? next.current_time_iso.split('T')[0] : store.status.current_date),
    progress_pct: next.progress_pct,
    bars_played: next.bars_played,
    bars_total: next.bars_total,
    elapsed_real_s: next.elapsed_real_s,
    status_message: next.status_message,
    capabilities: next.capabilities,
    events_total: totalEvents,
    trades_total: totalTrades,
    open_positions: next.open_positions,
    unrealised_pnl: next.unrealised_pnl,
    stats: {
      signals_fired: next.stats.signals_fired,
      trades_entered: next.stats.trades_entered,
      wins: next.stats.wins,
      losses: next.stats.losses,
      pnl: next.stats.pnl,
      slippage_total: next.stats.slippage_total,
    },
  });
  if (next.stats.events.length) store.appendSignals(next.stats.events);
  if (next.stats.trades.length) store.upsertTrades(next.stats.trades);
  if (next.last_signal) {
    useReplayStore.setState((s) => ({ status: { ...s.status, last_signal: next.last_signal } }));
  }
  if (store.status.state !== 'idle' && next.state === 'idle') {
    void fetchStatus().then((full) => full && store.setStatus(full));
  }
}

/**
 * Keep the store in step with the runner.
 *
 * Prefers server-sent events; falls back to delta polling, then to full
 * polling. All three stop when the replay is idle and while the tab is hidden —
 * the previous poller did neither, so a closed dock in a background tab kept
 * fetching the whole ledger three times a second.
 */
export function useReplayStream(enabled: boolean): void {
  const streamRef = useRef<AbortController | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const retryTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const watchdogRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stoppedRef = useRef(false);
  const backoffRef = useRef(INITIAL_BACKOFF_MS);

  useEffect(() => {
    stoppedRef.current = false;
    let pollController: AbortController | null = null;
    let polling = false;

    const clearTimer = () => {
      if (timerRef.current) {
        clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };

    const clearRetryTimer = () => {
      if (retryTimerRef.current) {
        clearTimeout(retryTimerRef.current);
        retryTimerRef.current = null;
      }
    };

    const closeStream = () => {
      const active = streamRef.current;
      streamRef.current = null;
      active?.abort();
      if (watchdogRef.current) {
        clearTimeout(watchdogRef.current);
        watchdogRef.current = null;
      }
    };

    /**
     * A stream that opens and then says nothing is indistinguishable from a
     * quiet market, and `onerror` never fires for it — so a buffering proxy, a
     * dropped connection or a paused runner would leave the dock frozen at
     * whatever it last knew, with polling never starting because `openStream()`
     * reported success. Every event re-arms this; if it expires, abandon the
     * stream and poll.
     */
    const armWatchdog = () => {
      if (watchdogRef.current) clearTimeout(watchdogRef.current);
      const state = useReplayStore.getState().status.state;
      if (!streamRef.current || state === 'paused' || state === 'idle') return;

      watchdogRef.current = setTimeout(() => {
        if (stoppedRef.current) return;
        const currState = useReplayStore.getState().status.state;
        if (!streamRef.current || currState === 'paused' || currState === 'idle') return;
        closeStream();
        void poll();
        scheduleStreamRetry();
      }, SSE_SILENCE_MS);
    };

    const schedule = () => {
      clearTimer();
      if (stoppedRef.current || streamRef.current) return;

      const store = useReplayStore.getState();
      const state = store.status.state;

      // Idle with nothing to watch: stop entirely rather than idling a timer.
      if (state === 'idle' && !store.open) return;
      if (typeof document !== 'undefined' && document.hidden) return;

      const delay =
        state === 'running'
          ? (store.open ? POLL_RUNNING_MS : POLL_BACKGROUND_MS)
          : state === 'paused' || state === 'loading'
            ? POLL_PAUSED_MS
            : POLL_BACKGROUND_MS;

      timerRef.current = setTimeout(() => { void poll(); }, delay);
    };

    const scheduleStreamRetry = () => {
      if (
        retryTimerRef.current
        || stoppedRef.current
        || document.hidden
        || useReplayStore.getState().status.state !== 'running'
      ) return;
      const delay = Math.min(8_000, backoffRef.current);
      backoffRef.current = Math.min(16_000, delay * 2);
      retryTimerRef.current = setTimeout(() => {
        retryTimerRef.current = null;
        if (!openStream()) scheduleStreamRetry();
      }, delay);
    };

    const handleEvent = (event: ServerSentEvent) => {
      let data: any;
      try {
        data = JSON.parse(event.data);
      } catch {
        return;
      }

      const store = useReplayStore.getState();
      switch (event.type) {
        case 'state':
          store.applyFrame(data);
          if (data.state === 'idle') {
            void fetchStatus().then((full) => full && !stoppedRef.current && useReplayStore.getState().setStatus(full));
          }
          break;
        case 'frame': {
          const current = store.status;
          const currentDate = data.cur_date
            ?? (typeof data.t === 'string' && data.t.includes('T') ? data.t.split('T')[0] : current.current_date);
          store.applyFrame({
            current_time_iso: data.t ?? current.current_time_iso,
            current_date: currentDate,
            progress_pct: data.pct ?? current.progress_pct,
            bars_played: data.bars_played ?? current.bars_played,
            bars_total: data.bars_total ?? current.bars_total,
            elapsed_real_s: data.elapsed_real_s ?? current.elapsed_real_s,
            open_positions: data.open_positions ?? current.open_positions,
            unrealised_pnl: data.unrealised_pnl ?? current.unrealised_pnl,
            stats: {
              pnl: data.pnl ?? current.stats.pnl,
              wins: data.wins ?? current.stats.wins,
              losses: data.losses ?? current.stats.losses,
              signals_fired: data.signals_fired ?? current.stats.signals_fired,
              trades_entered: data.trades_entered ?? current.stats.trades_entered,
              slippage_total: data.slippage_total ?? current.stats.slippage_total,
            },
          });
          break;
        }
        case 'truncate':
          store.truncateLedger(Number(data.events_total ?? 0), Number(data.trades_total ?? 0), data.snapshot ?? null);
          break;
        case 'resync':
          void fetchStatus().then((full) => full && !stoppedRef.current && useReplayStore.getState().setStatus(full));
          break;
        case 'signal': {
          const signal = data as ReplaySignal;
          const runId = store.status.run_id;
          if (!runId || !signal.run_id || signal.run_id === runId) store.appendSignals([signal]);
          break;
        }
        case 'trade': {
          const trade = data as ReplayTrade;
          const runId = store.status.run_id;
          if (!runId || !trade.run_id || trade.run_id === runId) store.upsertTrades([trade]);
          break;
        }
      }
    };

    const openStream = () => {
      if (
        typeof ReadableStream === 'undefined'
        || stoppedRef.current
        || streamRef.current
        || useReplayStore.getState().status.state !== 'running'
      ) return false;
      clearRetryTimer();
      const controller = new AbortController();
      streamRef.current = controller;
      void (async () => {
        let failed = false;
        try {
          const response = await api.getResponse(`${API}/stream`, {
            signal: controller.signal,
            headers: { Accept: 'text/event-stream' },
          });
          const contentType = response.headers.get('content-type') || '';
          if (!response.body || !contentType.toLowerCase().includes('text/event-stream')) {
            throw new Error('Replay event stream is unavailable');
          }
          if (stoppedRef.current || controller.signal.aborted) return;

          backoffRef.current = INITIAL_BACKOFF_MS;
          noteReachable();
          clearTimer();
          pollController?.abort();
          armWatchdog();

          const reader = response.body.getReader();
          const decoder = new TextDecoder();
          const parser = new ServerSentEventParser();
          try {
            while (!stoppedRef.current && !controller.signal.aborted) {
              const { done, value } = await reader.read();
              if (done) break;
              if (!value) continue;
              for (const event of parser.push(decoder.decode(value, { stream: true }))) {
                if (stoppedRef.current || controller.signal.aborted) break;
                armWatchdog();
                handleEvent(event);
              }
            }
          } finally {
            if (controller.signal.aborted) void reader.cancel().catch(() => {});
            reader.releaseLock();
          }
        } catch {
          if (!controller.signal.aborted && !stoppedRef.current) {
            failed = true;
            noteUnreachable();
          }
        } finally {
          if (streamRef.current === controller) streamRef.current = null;
          if (watchdogRef.current) {
            clearTimeout(watchdogRef.current);
            watchdogRef.current = null;
          }
          if (!stoppedRef.current && !controller.signal.aborted) {
            if (!failed) noteUnreachable();
            void poll();
            scheduleStreamRetry();
          }
        }
      })();
      return true;
    };

    /* ── polling ─────────────────────────────────────────────────────── */

    const poll = async () => {
      if (stoppedRef.current || polling) return;
      polling = true;
      const controller = new AbortController();
      pollController = controller;
      const store = useReplayStore.getState();
      const caps = store.status.capabilities;
      // Signals are append-only, so an offset into them is meaningful. Trades
      // mutate — their P&L, exit price and WIN/LOSS all change after the row is
      // first sent — so the engine always returns those in full and says so.
      const canDelta = caps?.delta_events ?? caps?.delta_status === true;
      try {
        const next = canDelta
          ? await fetchStatus(store.status.stats.events.length, store.status.stats.trades.length, controller.signal)
          : await fetchStatus(undefined, undefined, controller.signal);
        if (next && !stoppedRef.current && !controller.signal.aborted) applyStatus(next, canDelta);
      } finally {
        if (pollController === controller) pollController = null;
        polling = false;
        schedule();
      }
    };

    /* ── boot ────────────────────────────────────────────────────────── */

    const boot = async () => {
      const first = await fetchStatus();
      if (!first || stoppedRef.current) {
        schedule();
        return;
      }
      useReplayStore.getState().setStatus(first);
      if (first.capabilities?.stream && first.state === 'running' && openStream()) return;
      schedule();
    };

    const onVisibility = () => {
      if (document.hidden) {
        clearTimer();
        clearRetryTimer();
        pollController?.abort();
        closeStream();
        return;
      }
      const current = useReplayStore.getState();
      if (current.status.capabilities?.stream && current.status.state === 'running' && openStream()) {
        // The stream's replay events plus a full status snapshot restore state
        // after tab suspension without appending the same delta twice.
        void fetchStatus().then((full) => full && !stoppedRef.current && useReplayStore.getState().setStatus(full));
      } else {
        void poll();
      }
    };

    let unsub: (() => void) | null = null;
    if (enabled) {
      void boot();
      document.addEventListener('visibilitychange', onVisibility);
      unsub = useReplayStore.subscribe((curr, prev) => {
        const curState = curr.status.state;
        const prevState = prev.status.state;
        if (curState !== prevState) {
          if (curState === 'running') {
            if (!streamRef.current && curr.status.capabilities?.stream) {
              openStream();
            } else {
              armWatchdog();
            }
          } else if (curState === 'paused' || curState === 'idle') {
            clearRetryTimer();
            closeStream();
            schedule();
          }
        }
      });
    }

    return () => {
      stoppedRef.current = true;
      if (unsub) unsub();
      clearTimer();
      clearRetryTimer();
      pollController?.abort();
      closeStream();
      document.removeEventListener('visibilitychange', onVisibility);
    };
  }, [enabled]);
}

/** One-shot resync, for surfaces that need the truth without subscribing. */
export async function syncReplayStatus(): Promise<ReplayStatus | null> {
  const status = await fetchStatus();
  if (status) useReplayStore.getState().setStatus(status);
  return status;
}
