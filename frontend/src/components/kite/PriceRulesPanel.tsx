import { formatInstrument } from '../../lib/instrument';
import { priceRulesEntryReason } from './priceRulesStatus';
import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { useKiteOptionChain } from '../../hooks/useKiteOptionChain';
import { useIsSimulation } from '../../store/useViewStore';

export type Rule = { id: string; revision: number; state: string; account_id: string; exchange: string; symbol: string;
  quantity: number; filled: number; exits: Record<string, { filled: number; price?: number }>; option_type: string;
  gtt_id?: number; gtt_qty?: number; protection_pending?: boolean; error: string; notice?: string;
  comparison: string; watch: string; level: number; stop?: number; target?: number; entry_price?: number;
  lot_size?: number; stop_points?: number; target_points?: number; valid_minutes?: number;
  max_slippage_pct?: number; entry_timeout_s?: number; order_id?: string; intent_key?: string };
export type Snapshot = { name: string; entry_allowed: boolean; entry_blocker: string; rules: Rule[] };
export const BASE = '/api/v1/price-rules';
export const KEY = ['price-rules'];

export function PriceRulesPanel() {
  const simulation = useIsSimulation();
  const qc = useQueryClient();
  const query = useQuery({ queryKey: KEY, queryFn: () => api.get<Snapshot>(BASE), refetchInterval: 3000, enabled: !simulation });
  const [underlying, setUnderlying] = useState('NIFTY 50');
  const chain = useKiteOptionChain(simulation ? "" : underlying);
  const [expiry, setExpiry] = useState('');
  const [symbol, setSymbol] = useState('');
  const [exchange, setExchange] = useState<'NFO' | 'BFO'>('NFO');
  const [lots, setLots] = useState(1);
  const [stop, setStop] = useState(20);
  const [target, setTarget] = useState(40);
  const [comparison, setComparison] = useState('MANUAL');
  const [watch, setWatch] = useState('');
  const [level, setLevel] = useState(0);
  const [percent, setPercent] = useState(100);
  const [slippage, setSlippage] = useState(2);
  const [entryTimeout, setEntryTimeout] = useState(10);
  const [validMinutes, setValidMinutes] = useState(60);
  const [editing, setEditing] = useState<{ id: string; revision: number; account: string } | null>(null);
  // Arm and Exit send real-money instructions: each needs a second, explicit click.
  const [confirming, setConfirming] = useState<{ id: string; action: 'arm' | 'exit'; revision: number; quantity: number; size: number } | null>(null);
  const exportCsv = () => {
    const records = [['Rule', 'Account', 'Exchange', 'Symbol', 'State', 'Requested', 'Filled', 'Remaining', 'Entry', 'Gross realized P&L', 'GTT', 'Protected units']];
    for (const r of query.data?.rules || []) {
      const sold = Object.values(r.exits).reduce((n, o) => n + o.filled, 0);
      const gross = Object.values(r.exits).reduce((n, o) => n + o.filled * ((o.price || 0) - (r.entry_price || 0)), 0);
      records.push([r.id, r.account_id, r.exchange, r.symbol, r.state, String(r.quantity), String(r.filled), String(r.filled - sold), String(r.entry_price || 0), String(gross), String(r.gtt_id || ''), String(r.gtt_qty || 0)]);
    }
    const csv = records.map(row => row.map(v => `"${v.replaceAll('"', '""')}"`).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a'); link.href = url; link.download = 'sterling-price-rules.csv'; link.click(); URL.revokeObjectURL(url);
  };
  const refresh = () => qc.invalidateQueries({ queryKey: KEY });
  const draftBody = () => ({
    exchange, symbol: symbol.trim().toUpperCase(), lots, stop_points: stop, target_points: target,
    comparison, watch: comparison === 'MANUAL' ? '' : watch, level: comparison === 'MANUAL' ? 0 : level,
    max_slippage_pct: slippage, entry_timeout_s: entryTimeout, valid_minutes: validMinutes,
  });
  const resetForm = () => {
    setEditing(null); setSymbol(''); setExpiry(''); setUnderlying('NIFTY 50'); setExchange('NFO');
    setLots(1); setStop(20); setTarget(40); setComparison('MANUAL'); setWatch(''); setLevel(0);
    setSlippage(2); setEntryTimeout(10); setValidMinutes(60);
  };
  const canEdit = (r: Rule) => ['DRAFT', 'PAUSED'].includes(r.state) && r.filled === 0 &&
    !Object.keys(r.exits).length && !r.order_id && !r.gtt_id && !r.intent_key &&
    Number.isInteger(r.lot_size) && (r.lot_size ?? 0) > 0 &&
    Number.isInteger(r.quantity / r.lot_size!) && r.quantity / r.lot_size! >= 1 &&
    typeof r.stop_points === 'number' && r.stop_points > 0 &&
    (r.exchange === 'NFO' || r.exchange === 'BFO');
  const beginEdit = (r: Rule) => {
    if (!canEdit(r)) return;
    setConfirming(null);
    setEditing({ id: r.id, revision: r.revision, account: r.account_id });
    const index = ['BANKNIFTY', 'FINNIFTY', 'SENSEX', 'BANKEX'].find(v => r.symbol.startsWith(v));
    setUnderlying(index === 'BANKNIFTY' ? 'NIFTY BANK' : index === 'FINNIFTY' ? 'NIFTY FIN SERVICE' : index || 'NIFTY 50');
    setExpiry(''); setSymbol(r.symbol); setExchange(r.exchange as 'NFO' | 'BFO');
    setLots(r.quantity / r.lot_size!); setStop(r.stop_points!); setTarget(r.target_points ?? 0);
    setComparison(r.comparison); setWatch(r.watch || ''); setLevel(r.level || 0);
    setSlippage(r.max_slippage_pct ?? 2); setEntryTimeout(r.entry_timeout_s ?? 10);
    setValidMinutes(r.valid_minutes ?? 60);
  };
  const publish = useMutation({ mutationFn: () => api.post<Rule>(`${BASE}/plans`, draftBody()), onSuccess: refresh });
  const edit = useMutation({ mutationFn: ({ id, revision }: { id: string; revision: number }) =>
    api.put<Rule>(`${BASE}/plans/${encodeURIComponent(id)}`, { ...draftBody(), revision }),
    onSuccess: () => { resetForm(); return refresh(); }, onError: refresh });
  const command = useMutation({ mutationFn: ({ rule, action }: { rule: Rule; action: string }) =>
    api.post(`${BASE}/plans/${encodeURIComponent(rule.id)}/command`, { revision: rule.revision, action }), onSuccess: refresh });
  const exit = useMutation({ mutationFn: ({ id, size }: { id: string; size: number }) =>
    api.post(`${BASE}/positions/${encodeURIComponent(id)}/exit`, { percent: size }), onSuccess: refresh });
  const rows = chain.data?.chain[expiry || chain.data?.expiries[0]?.date || ''] || [];
  const ready = !simulation && !query.isError && !!query.data?.entry_allowed;
  const busy = publish.isPending || command.isPending || exit.isPending || edit.isPending;
  const error = publish.error || command.error || exit.error || edit.error;
  const currentEdit = editing && query.data?.rules.find(r => r.id === editing.id);
  const editStale = !!editing && (!currentEdit || currentEdit.revision !== editing.revision ||
    currentEdit.account_id !== editing.account || !canEdit(currentEdit));
  const validDraft = !!symbol.trim() && Number.isInteger(lots) && lots >= 1 && lots <= 30 &&
    Number.isFinite(stop) && stop > 0 && Number.isFinite(target) && target >= 0 &&
    Number.isInteger(validMinutes) && validMinutes >= 1 && validMinutes <= 480 &&
    Number.isFinite(slippage) && slippage > 0 && slippage <= 10 &&
    Number.isFinite(entryTimeout) && entryTimeout >= 2 && entryTimeout <= 120 &&
    (comparison === 'MANUAL' || (Number.isFinite(level) && level > 0));
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const element = e.target as HTMLElement;
      if (simulation || busy || editing || query.isError || e.repeat || e.ctrlKey || e.altKey || e.metaKey || element?.isContentEditable ||
          ['INPUT', 'SELECT', 'TEXTAREA', 'BUTTON'].includes(element?.tagName)) return;
      if (['1', '2', '3'].includes(e.key)) setLots(Number(e.key));

    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [simulation, busy, editing, query.data, query.isError, exit]);
  if (simulation) return <section style={{ padding: 20 }}>Price Rules uses a real broker account. Switch to Live to configure this strategy.</section>;
  return <section className="price-rules-panel" style={{ padding: 0, color: 'var(--k-text)', display: 'grid', gap: 14 }}>
    <h2>Price Rules</h2><p className="price-rules-intro">Build a one-shot signal for an exact option contract. Publish the plan, review it, then arm the trigger.</p>
    <button disabled={!query.data || query.isError} onClick={exportCsv}>Export confirmed history CSV (gross, before fees)</button>
    <p>Long index calls and puts. Every entry requires an exact plan review and broker stop. Sell actions only close this strategy’s holdings; naked shorts are unsupported.</p>
    {query.isError ? <p role="alert">Price Rules unavailable: {(query.error as Error).message}</p> :
      !ready && <p role="status">New entries blocked: {priceRulesEntryReason(query.data?.entry_blocker)}</p>}
    {error && <p role="alert">{(error as Error).message}</p>}
    {editing && <div role="status">Editing revision {editing.revision} · account {editing.account}. Saving never arms the plan.</div>}
    {editStale && <p role="alert">This plan changed or is no longer editable. Discard the edit and reopen the latest revision.</p>}
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
      <label>Index <select value={underlying} onChange={e => { setUnderlying(e.target.value); setExpiry(''); setSymbol(''); setExchange(e.target.value === 'SENSEX' || e.target.value === 'BANKEX' ? 'BFO' : 'NFO'); }}>
        {['NIFTY 50', 'NIFTY BANK', 'NIFTY FIN SERVICE', 'SENSEX', 'BANKEX'].map(v => <option key={v}>{v}</option>)}
      </select></label>
      <label>Expiry <select value={expiry || chain.data?.expiries[0]?.date || ''} onChange={e => { setExpiry(e.target.value); setSymbol(''); }}>
        {chain.data?.expiries.map(e => <option key={e.date} value={e.date}>{e.label}</option>)}
      </select></label>
      <label>Exact option <input value={symbol} onChange={e => setSymbol(e.target.value)} placeholder="Select a call or put below" /></label>
      <label>Exchange <select value={exchange} onChange={e => setExchange(e.target.value as 'NFO' | 'BFO')}><option>NFO</option><option>BFO</option></select></label>
      <label>Lots <input type="number" min={1} max={30} value={lots} onChange={e => setLots(Number(e.target.value))} /></label>
      <label>Stop points <input type="number" min={0.05} step={0.05} value={stop} onChange={e => setStop(Number(e.target.value))} /></label>
      <label>Target points (0 off) <input type="number" min={0} step={0.05} value={target} onChange={e => setTarget(Number(e.target.value))} /></label>
    </div>
    {chain.isError && <p role="alert">Option chain unavailable: {(chain.error as Error).message}</p>}
    <details><summary>Choose call or put from the live chain</summary><div className="responsive-table"><table><thead><tr><th>Strike</th><th>Call</th><th>Put</th></tr></thead><tbody>
      {rows.map(row => <tr key={row.strike}><td>{row.strike}</td>
        <td>{row.call && <button onClick={() => setSymbol(row.call!.symbol)}>{formatInstrument(row.call.symbol)} · {row.call.ltp}</button>}</td>
        <td>{row.put && <button onClick={() => setSymbol(row.put!.symbol)}>{formatInstrument(row.put.symbol)} · {row.put.ltp}</button>}</td></tr>)}
    </tbody></table></div></details>
    <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
      <label>Entry condition <select value={comparison} onChange={e => setComparison(e.target.value)}>
        <option value="MANUAL">Manual after arming</option>{['>=', '<=', '>', '<'].map(v => <option key={v}>{v}</option>)}
      </select></label>
      {comparison !== 'MANUAL' && <><label>Watch instrument <input value={watch} onChange={e => setWatch(e.target.value)} placeholder="NSE:NIFTY 50 or NFO:exact option" /></label>
        <label>Trigger level <input type="number" value={level} onChange={e => setLevel(Number(e.target.value))} /></label>
        <label>Max slippage % <input type="number" min={0.1} max={10} step={0.1} value={slippage} onChange={e => setSlippage(Number(e.target.value))} /></label></>}
      <label>Cancel unfilled entry after (s) <input type="number" min={2} max={120} step={1} value={entryTimeout} onChange={e => setEntryTimeout(Number(e.target.value))} /></label>
      <label>Validity after arming (min) <input type="number" min={1} max={480} value={validMinutes} onChange={e => setValidMinutes(Number(e.target.value))} /></label>
      {editing ? <>
        <button disabled={busy || query.isError || editStale || !validDraft} onClick={() => edit.mutate({ id: editing.id, revision: editing.revision })}>Save draft changes</button>
        <button disabled={busy} onClick={resetForm}>Discard edit</button>
      </> : <button disabled={busy || !validDraft || !ready} onClick={() => publish.mutate()}>Publish entry plan</button>}
      <label>Exit size <select value={percent} onChange={e => setPercent(Number(e.target.value))}>{[25, 50, 75, 100].map(v => <option key={v} value={v}>{v}%</option>)}</select></label>
    </div>
    <p>Plans fire once, when the price crosses the level (a condition already true when armed waits for a fresh cross). Entries above the slippage cap are skipped, and unfilled entries are cancelled after the timeout. Conditions use fresh server prices. Account limits and entry brakes apply. Keys 1/2/3 select lots. Use an explicit Exit action to close a position.</p>
    <div className="responsive-table"><table><thead><tr><th>Exact contract / account</th><th>Condition / state</th><th>Requested / filled / remaining</th><th>Broker protection</th><th>Actions</th></tr></thead><tbody>
      {query.data?.rules.map(r => { const left = r.filled - Object.values(r.exits).reduce((n, o) => n + o.filled, 0); return <tr key={r.id}>
        <td>{formatInstrument(r.symbol)}<br />{r.account_id}</td><td>{r.comparison === 'MANUAL' ? 'Manual' : `${r.watch} ${r.comparison} ${r.level}`}<br />{r.state}{r.notice === 'waiting_for_market_open' && <p>Waiting for market open</p>}{r.error && <p role="alert">{r.error}</p>}</td>
        <td>{r.quantity} / {r.filled} / {left}</td><td>{r.protection_pending ? 'UNKNOWN / pending' : r.gtt_id ? `GTT ${r.gtt_id}: ${r.gtt_qty} units` : 'None'}<br />Stop {r.stop ?? 'from fill'} · Target {r.target || 'off'}</td>
        <td>{confirming?.id === r.id ? <div role="group" aria-label="Confirm action">
            <p>{confirming.action === 'arm'
              ? `Arm ${formatInstrument(r.symbol)}: buy ${r.quantity} units ${r.comparison === 'MANUAL' ? 'now' : `when ${r.watch} ${r.comparison} ${r.level}`}?`
              : `Sell ${confirming.size}% of ${confirming.quantity} owned units of ${formatInstrument(r.symbol)} at market? The broker stop is removed first.`}</p>
            <button disabled={busy || query.isError || confirming.revision !== r.revision ||
              (confirming.action === 'arm' ? !ready || !['DRAFT', 'PAUSED'].includes(r.state) || confirming.quantity !== r.quantity
                : confirming.quantity !== left || left <= 0)}
              onClick={() => { setConfirming(null); if (confirming.action === 'arm') command.mutate({ rule: r, action: 'arm' }); else exit.mutate({ id: r.id, size: confirming.size }); }}>
              {confirming.action === 'arm' ? 'Confirm arm' : 'Confirm exit'}</button>
            {(confirming.revision !== r.revision || confirming.quantity !== (confirming.action === 'arm' ? r.quantity : left)) &&
              <p role="alert">Plan changed. Go back and review the latest version before confirming.</p>}
            <button onClick={() => setConfirming(null)}>Back</button>
          </div> : <>
          {canEdit(r) && <button disabled={busy || query.isError || !!editing} onClick={() => beginEdit(r)}>Edit revision {r.revision}</button>}
          {['DRAFT', 'PAUSED'].includes(r.state) && <button disabled={!ready || busy || editing?.id === r.id} onClick={() => setConfirming({ id: r.id, action: 'arm', revision: r.revision, quantity: r.quantity, size: 0 })}>Arm revision {r.revision}</button>}
          {r.state === 'ARMED' && <button disabled={busy} onClick={() => command.mutate({ rule: r, action: 'pause' })}>Pause</button>}
          {['DRAFT', 'PAUSED', 'ARMED'].includes(r.state) && <button disabled={busy} onClick={() => command.mutate({ rule: r, action: 'cancel' })}>Cancel plan</button>}
          {left > 0 && <button disabled={busy || query.isError} onClick={() => setConfirming({ id: r.id, action: 'exit', revision: r.revision, quantity: left, size: percent })}>Exit owned {percent}%</button>}</>}</td>
      </tr>; })}
    </tbody></table></div>
    {!query.isLoading && !query.isError && !query.data?.rules.length && <p role="status">No plans yet. Publish an entry plan above to see it here and in Signals → Price Rules.</p>}
  </section>;
}
