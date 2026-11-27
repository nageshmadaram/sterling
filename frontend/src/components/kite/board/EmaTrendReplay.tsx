import React from 'react';
import { useEmaTrendConfig, useEmaTrendReplay, useCancelEmaTrendReplay, useRetryEmaTrendReplay, useEmaTrendRun, useEmaTrendRuns } from '../../../hooks/useEmaTrend';
import { EMA_TREND_MODE_LABEL } from '../../../types/emaTrend';
import { EmaTrendReport } from '../../backtest/EmaTrendReport';

export function EmaTrendReplay() {
  const config = useEmaTrendConfig();
  const replay = useEmaTrendReplay();
  const cancelReplay = useCancelEmaTrendReplay();
  const retryReplay = useRetryEmaTrendReplay();
  const runs = useEmaTrendRuns();
  const [symbol, setSymbol] = React.useState('');
  const mode = 'swing' as const;
  const [runId, setRunId] = React.useState('');
  const run = useEmaTrendRun(runId || replay.data?.id);
  const selectedSymbol = symbol || config.data?.config.symbols[0] || '';
  const requestedId = runId || replay.data?.id;
  const result = run.data?.id === requestedId ? run.data : !runId ? replay.data : undefined;
  const cancellable = Boolean(result && ['QUEUED', 'RUNNING'].includes(result.status));
  return <section aria-label="EMA Trend recorded replay" style={{ padding: 12 }}>
    <p>Replay recorded completed bars through the same campaign rules. The result remains read-only and cannot arm orders.</p>
    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
      <select aria-label="Replay instrument" value={selectedSymbol} onChange={event => setSymbol(event.target.value)}>{(config.data?.config.symbols || []).map(value => <option key={value}>{value}</option>)}</select>
      <span>Daily / weekly swing · original profile</span>
      <button type="button" className="sb-tool" disabled={!selectedSymbol || !config.data?.config.modes.includes('swing') || replay.isPending}
        onClick={() => { if (config.data) { setRunId(''); replay.mutate({ symbol: selectedSymbol, mode, expected_config_revision: config.data.revision }); } }}>Replay recorded bars</button>
      {cancellable && result && <button type="button" className="sb-tool" disabled={cancelReplay.isPending}
        onClick={() => cancelReplay.mutate(result.id)}>Cancel replay</button>}
      {result?.mode === 'swing' && ['FAILED','CANCELLED'].includes(result.status) && <button type="button" className="sb-tool" disabled={retryReplay.isPending}
        onClick={() => retryReplay.mutate(result.id, {onSuccess: row => setRunId(row.id)})}>Retry frozen replay</button>}
      <select aria-label="Saved replay run" value={runId} onChange={event => setRunId(event.target.value)}><option value="">Latest requested run</option>{(runs.data?.items || []).map(saved => <option key={saved.id} value={saved.id}>{saved.symbol} · {EMA_TREND_MODE_LABEL[saved.mode]} · {saved.status}</option>)}</select>
    </div>
    {(replay.error || run.error || runs.error || cancelReplay.error || retryReplay.error) && <p role="alert">{((replay.error || run.error || runs.error || cancelReplay.error || retryReplay.error) as Error).message}</p>}
    {result && !result.result && <p role="status">Run {result.status}{result.error ? `: ${result.error}` : ''}</p>}
    {result?.result && <EmaTrendReport report={result.result} />}
  </section>;
}
