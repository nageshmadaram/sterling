import React, { useEffect, useState } from 'react';
import {useEditionStore} from '../../../studio/editionStore';
import { StepUpPaperPane } from './StepUpPaperPane';
import { StepUpUniversePane } from './StepUpUniversePane';
import { StepUpQualifiedPane, StepUpRuntimeSettings } from './StepUpQualifiedPane';
import { StepUpObservedHistory, StepUpObservedRange } from './StepUpObservedHistory';
import { StepUpUnifiedHistory } from './StepUpUnifiedHistory';
import { useStepUpSignals, useStepUpHistory, type StepUpHistoricalWatch, type StepUpNextResponse } from '../../../hooks/useStepUp';

import { PanelCard, PanelSectionHeading, ConfigNote } from '../config/ConfigPrimitives';
import { Field, inputStyle } from '../kiteSettingsPrimitives';
import './StepUpBoard.css';

const fmt = (value: number | null | undefined) => typeof value === 'number' && Number.isFinite(value)
  ? value.toFixed(2).replace(/\.00$/, '').replace(/(\.\d)0$/, '$1') : '—';

const outcomes: Record<string, string> = {
  PENDING: 'Awaiting observation', STOP_OBSERVED: 'Stop observed', TARGET_OBSERVED: 'Target observed',
  UNRESOLVED_GAP: 'Unresolved · data gap', UNRESOLVED_CLOSE: 'Unresolved at close',
  STOP_CLOSE_PROXY: 'Stop at minute close', TARGET_CLOSE_PROXY: 'Target at minute close',
  SESSION_END_CLOSE_PROXY: 'Neither level observed at close',
};

function HistoryTable({ title, rows }: { title: string; rows: StepUpHistoricalWatch[] }) {
  return <div className="stepup-panel">
    <div className="stepup-panel-head"><span className="stepup-panel-title">{title}</span>
      <span className="stepup-panel-count">{rows.length} signals</span></div>
    <div className="stepup-table-wrap"><table className="stepup-table" aria-label={title}>
      <thead><tr><th>Symbol</th><th>Direction</th><th>Signal time (IST)</th><th>Observed underlying price</th>
        <th>Ladder entry</th><th>Target</th><th>Stop</th><th>Outcome (underlying)</th><th>Evidence</th></tr></thead>
      <tbody>{rows.length ? rows.map(row => <tr key={row.signal_id ?? row.symbol + row.qualified_at}>
        <td><strong>{row.symbol}</strong></td>
        <td className={row.watch_side === 'CE' ? 'stepup-cell-buy' : 'stepup-cell-sell'}>{row.watch_side} watch</td>
        <td>{row.qualified_at.slice(11,19)}</td><td>{fmt(row.ltp)}</td><td>{fmt(row.entry)}</td>
        <td>{fmt(row.target)}</td><td>{fmt(row.stop)}</td>
        <td>{outcomes[row.outcome ?? ''] ?? 'Outcome unavailable'}
          {row.outcome_at && <span className="stepup-sub">{row.outcome_at.slice(11,19)} · {fmt(row.outcome_price)}</span>}</td>
        <td>{row.evidence_kind === 'FRESH_MINUTE_CLOSE' ? 'Fresh completed close' : row.evidence_kind === 'MINUTE_CLOSE_PROXY' ? 'Minute-close replay' :
          row.replayed ? 'Recorded ticker replay' : 'Recorded qualification'}</td>
      </tr>) : <tr><td colSpan={9} className="stepup-empty">No signals supported by this evidence.</td></tr>}</tbody>
    </table></div>
  </div>;
}

export function StepUpResearchPane({ data, sessionDate, blocked, loading, marketOpen, onLegacyLiveChange }: {
  data?: StepUpNextResponse | null;
  sessionDate?: string;
  blocked?: string | null;
  loading: boolean;
  marketOpen: boolean;
  onLegacyLiveChange?: (enabled: boolean) => void;
}) {
  const [view, setViewOverride] = useState<'settings' | 'universe' | 'live' | 'legacy-history' | 'paper' | 'unified-history'>('settings');
  const researchOpen = true;
  const setView = (next: typeof view) => {
    setViewOverride(next);
    onLegacyLiveChange?.(next === 'live');
  };
  const [selectedDate, setSelectedDate] = useState('');
  const [requestedDate, setRequestedDate] = useState('');
  const [search, setSearch] = useState('');
  const [side, setSide] = useState<'ALL' | 'CE' | 'PE'>('ALL');
  // A disconnected broker can suppress the live query entirely. History must
  // remain independently selectable for the active account.
  const todayIst = new Date(Date.now() + 330 * 60_000).toISOString().slice(0, 10);
  const currentDate = sessionDate || todayIst;
  const historySession = requestedDate || currentDate;
  const sameSession = historySession === sessionDate;
  const needsHistory = !sameSession || !data || (!marketOpen && (!!blocked || (data.minute_proxy_symbols ?? 0) < 42));
  const historyQuery = useStepUpHistory(historySession, view === 'legacy-history' && needsHistory);
  const matchedHistory = historyQuery.data?.session_date === historySession ? historyQuery.data : undefined;
  const historicalData = needsHistory
    ? (matchedHistory ? matchedHistory.next_strategy : sameSession && !blocked ? data : undefined)
    : data;
  const matches = (row: {symbol: string; watch_side: string | null}) =>
    row.symbol.includes(search.trim().toUpperCase()) && (side === 'ALL' || row.watch_side === side);
  const valid = (result?: StepUpNextResponse | null) => result?.research_only === true && result.live_execution === false;
  const liveRows = !blocked && marketOpen && valid(data) ? (data?.rows ?? []).filter(r => r.status === 'WATCH' && matches(r)) : [];
  const historicalRows = valid(historicalData) ? (historicalData?.signal_ledger ?? historicalData?.historical_watches ?? []).filter(matches) : [];
  const minuteRows = valid(historicalData) ? (historicalData?.minute_proxy_signals ?? []).filter(matches) : [];
  const coverage = historicalData?.replay_coverage;
  const historyLoading = needsHistory ? historyQuery.isFetching : loading;
  const historyReason = needsHistory ? (matchedHistory ? matchedHistory.reason : sameSession || !sessionDate ? blocked : null) : null;
  const historyReasons: Record<string,string> = {
    NO_REGULAR_TRADING_SESSION: 'No regular trading session on this date.',
    HISTORY_DATE_OUTSIDE_NINETY_DAY_WINDOW: 'Choose a date within the available 90-day history window.',
    HISTORY_CALENDAR_UNVERIFIED: 'Trading calendar unavailable for this date.',
    MARKET_DATA_LOGIN_REQUIRED: 'Reconnect Kite to recover historical candles. Retained ticker records may still be available.',
    HISTORICAL_BROKER_DATA_UNAVAILABLE: 'Broker candles unavailable; showing retained observations only.',
    HISTORICAL_BROKER_DATA_PARTIAL: 'Incomplete broker candle coverage. Results are limited to the symbols with complete data.',
  };
  const intradayRows = !blocked && valid(data) ? (data?.minute_proxy_signals ?? []).filter(matches) : [];
  const asOf = Object.values(data?.minute_proxy_as_of ?? {}).sort();
  const openingMissing = data?.opening_window_missed === true;
  const feedBlocked = data?.live_feed_blocked === true;
  const freshMinutes = !blocked && marketOpen && valid(data) ? (data?.minute_candidates ?? []).filter(matches) : [];
  const historyMin = new Date(Date.parse(currentDate+'T00:00:00Z')-90*86400000).toISOString().slice(0,10);
  const shiftDate = (offset: number) => {
    const base = requestedDate || selectedDate || currentDate;
    if (!base || !/^\d{4}-\d{2}-\d{2}$/.test(base) || !Number.isFinite(Date.parse(base+'T00:00:00Z'))) return;
    const next = new Date(Date.parse(base+'T00:00:00Z')+offset*86400000).toISOString().slice(0,10);
    if (next>currentDate || (historyMin && next<historyMin)) return;
    setSelectedDate(next); setRequestedDate(next);
  };

  return <div className="stepup-next stepup-settings-content">
    <Field label="StepUp tools" wide><select style={{...inputStyle,width:"100%",height:34}} aria-label="StepUp tools" value={view} onChange={e=>setView(e.target.value as typeof view)}>
      <option value="settings">Universe &amp; classification</option><option value="universe">Experimental scanner</option><option value="live">Original fixed-universe live research</option><option value="legacy-history">Legacy ticker / minute history</option><option value="unified-history">Research results</option><option value="paper">Paper history</option>
    </select></Field>
    {view !== 'settings' && view !== 'universe' && view !== 'unified-history' && <div className="stepup-controls">
      <input type="search" className="stepup-input" aria-label="Filter StepUp Next symbols" placeholder="Filter symbol..." value={search} onChange={e => setSearch(e.target.value)}/>
      {(['ALL','CE','PE'] as const).map(v => <button type="button" key={v} className="stepup-btn" aria-pressed={side === v} onClick={() => setSide(v)}>{v}</button>)}
    </div>}
    {view === 'settings' ? <StepUpUniversePane/> : view === 'universe' ? <StepUpUniversePane research/> : view === 'unified-history' ? <StepUpUnifiedHistory sessionDate={currentDate}/> : view === 'paper' ? <StepUpPaperPane sessionDate={currentDate}/> : view === 'live' ? <>
      <div className="stepup-next-metrics">
        <div><span>Session</span><strong>{sessionDate ?? '—'}</strong></div>
        <div><span>Observed from opening</span><strong>{!blocked ? data?.observed_symbols ?? 0 : 0}/42</strong></div>
        <div><span>Current ticker watches</span><strong>{!blocked && marketOpen ? data?.watch_count ?? 0 : 0}</strong></div>
        <div><span>Fresh minute candidates</span><strong>{freshMinutes.length}</strong></div>
        <div><span>Generated observations</span><strong>{!blocked ? data?.signal_ledger?.length ?? 0 : 0}</strong></div>
      </div>
      <div className="stepup-next-message" role="status">{blocked || (loading ? 'Loading…' : !marketOpen ? 'Market closed. Open History to see recorded signals.' : openingMissing ? 'Live ticker opening window missed. Strict live watches are blocked for this session. Completed-minute research is shown separately below.' : feedBlocked ? 'Live ticker evidence is incomplete. Strict live watches are blocked.' : liveRows.length ? 'Underlying watches only; no option contract or fill implied.' : 'No currently qualified watches.')}</div>
      <div className="stepup-panel"><div className="stepup-panel-head"><span className="stepup-panel-title">LIVE QUALIFIED WATCHES</span><span className="stepup-panel-count">{liveRows.length}</span></div>
        <div className="stepup-table-wrap"><table className="stepup-table" aria-label="StepUp Next research signals">
          <thead><tr><th>Symbol</th><th>Watch</th><th>LTP</th><th>Entry</th><th>Target</th><th>Stop</th><th>Reward/risk</th><th>Trigger (IST)</th></tr></thead>
          <tbody>{liveRows.length ? liveRows.map(r => <tr key={r.symbol}><td><strong>{r.symbol}</strong></td><td className={r.watch_side === 'CE' ? 'stepup-cell-buy' : 'stepup-cell-sell'}>WATCH {r.watch_side}</td>
            <td>{fmt(r.ltp)}</td><td>{fmt(r.entry)}</td><td>{fmt(r.target)}</td><td>{fmt(r.stop)}</td><td>{fmt(r.reward_risk)}</td><td>{r.trigger_time ?? '—'}</td></tr>) : <tr><td colSpan={8} className="stepup-empty">No live qualified watches.</td></tr>}</tbody>
        </table></div></div>
      {researchOpen && <><HistoryTable title="FRESH COMPLETED-MINUTE CANDIDATES · RESEARCH" rows={freshMinutes}/>
      <HistoryTable title="SESSION SIGNALS GENERATED" rows={!blocked && valid(data) ? (data?.signal_ledger ?? []).filter(matches) : []}/>
      <div className="stepup-next-message">Completed-minute research: {data?.minute_proxy_symbols ?? 0}/42 covered{asOf.length ? ' · latest coverage '+asOf[asOf.length-1].slice(11,19)+' IST' : ''}{Object.keys(data?.minute_proxy_errors ?? {}).length ? ' · incomplete symbols '+Object.keys(data?.minute_proxy_errors ?? {}).length : ''}. These are reconstructed underlying signals, not live option entries.</div>
      <HistoryTable title="TODAY · COMPLETED-MINUTE RESEARCH" rows={intradayRows}/></>}
    </> : <>
      <div className="stepup-controls">
        <label>Session <input type="date" min={historyMin} max={currentDate} aria-label="History session date" className="stepup-input" value={selectedDate || currentDate} onChange={e => setSelectedDate(e.target.value)}/></label>
        <button type="button" className="stepup-btn" disabled={historyQuery.isFetching} onClick={() => {
          const chosen = selectedDate || currentDate;
          if (chosen === currentDate) {setRequestedDate(''); setSelectedDate(''); if (historySession === currentDate && needsHistory) void historyQuery.refetch();}
          else if (chosen === requestedDate) void historyQuery.refetch(); else setRequestedDate(chosen);
        }}>Load history</button>
        <button type="button" className="stepup-btn" disabled={(requestedDate || selectedDate || currentDate)===historyMin} onClick={()=>shiftDate(-1)}>Previous date</button>
        <button type="button" className="stepup-btn" disabled={(requestedDate || selectedDate || currentDate)>=currentDate} onClick={()=>shiftDate(1)}>Next date</button>
        <button type="button" className="stepup-btn" onClick={() => {setRequestedDate(''); setSelectedDate('');}}>Current session</button>
      </div>
      <div className="stepup-next-metrics">
        <div><span>Session</span><strong>{historySession}</strong></div>
        <div><span>Recorded / replayed tick signals</span><strong>{historicalData?.signal_ledger?.length ?? historicalData?.historical_watches?.length ?? 0}</strong></div>
        <div><span>Opening ticker coverage</span><strong>{coverage?.seeded_symbols ?? 0}/42</strong></div>
        <div><span>Minute replay coverage</span><strong>{historicalData?.minute_proxy_symbols ?? 0}/42</strong></div>
      </div>
      <div className="stepup-next-message" role="status">{historyLoading ? 'Recovering recorded observations and completed candles…' : needsHistory && historyQuery.isError ? 'History request failed.' : historyReason ? (historyReasons[historyReason] ?? historyReason) : 'History is not an actionable current trade. Recorded signals and retrospective proxies are kept separate.'}</div>
      <HistoryTable title="RECORDED AND TICK-REPLAY SIGNALS" rows={historicalRows}/>
      <HistoryTable title="MINUTE-CLOSE REPLAY · NOT LIVE-GENERATED" rows={minuteRows}/>
      <p className="stepup-next-foot">No inferred intraminute sequence. A missing opening ticker cannot be manufactured from minute bars. Outcomes describe underlying-price observations, not option fills or profit. Date lookup covers up to 90 calendar days of available broker candles; recorded ticker history depends on the retained seven-day tape window.</p>
    </>}
  </div>;
}

const todayIst = () => new Date(Date.now()+330*60000).toISOString().slice(0,10);
function StepUpSessionDate({value,min,max,today,label,onChange}:{value:string;min:string;max:string;today:string;label:string;onChange:(v:string)=>void}){
  return <span className={"stepup-date-control"+(value===today?" stepup-date-today":"")}>
    <input type="date" className="stepup-input" aria-label={label} min={min} max={max} value={value} onChange={e=>onChange(e.target.value)}/>
    {value===today&&<span className="stepup-date-today-label" aria-hidden="true">Today</span>}
  </span>;
}

export function StepUpNextPane(){
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const [mode,setMode]=useState<'unified'|'sector'>('unified');
  const [wallClock,setWallClock]=useState(Date.now);
  useEffect(()=>{const timer=window.setInterval(()=>setWallClock(Date.now()),15000);return()=>window.clearInterval(timer);},[]);
  const ist=new Date(wallClock+330*60000);
  const today=ist.toISOString().slice(0,10);
  const minutes=ist.getUTCHours()*60+ist.getUTCMinutes();
  // This is a display window only, never authority to trade. The backend
  // calendar remains authoritative for market status and recovery.
  const regularWindow=ist.getUTCDay()>=1&&ist.getUTCDay()<=5&&minutes>=9*60&&minutes<15*60+30;
  const [recordedOpen,setRecordedOpen]=useState(false);
  const min=new Date(Date.parse(today+'T00:00:00Z')-89*86400000).toISOString().slice(0,10);
  const [selection,setSelection]=useState<'live'|'single'|'range'>('live');
  const [day,setDay]=useState(today);
  const [from,setFrom]=useState(today);
  const [to,setTo]=useState(today);
  const rangeValid=from>=min&&from<=to&&to<=today;
  const historyMode=mode==='sector'?'sectoral':'unified';
  const recentFrom=new Date(Date.parse(today+'T00:00:00Z')-7*86400000).toISOString().slice(0,10);
  const recentTo=new Date(Date.parse(today+'T00:00:00Z')-86400000).toISOString().slice(0,10);
  const period=selection==='range'&&from===recentFrom&&to===recentTo?'recent':selection;
  const choosePeriod=(value:'live'|'single'|'range'|'recent')=>{
    if(value==='recent'){setFrom(recentFrom);setTo(recentTo);setSelection('range');}
    else setSelection(value);
  };
  return <section className="stepup-scroll stepup-next stepup-signal-workspace" aria-label="StepUp Next signals">
    <div className="stepup-version-tabs" role="tablist" aria-label="StepUp Next modes">
      <button type="button" role="tab" id="stepup-mode-unified" aria-controls="stepup-mode-content" aria-selected={mode==='unified'} onClick={()=>setMode('unified')}>Unified</button>
      <button type="button" role="tab" id="stepup-mode-sector" aria-controls="stepup-mode-content" aria-selected={mode==='sector'} onClick={()=>setMode('sector')}>Sectoral</button>
    </div>
    {studio&&<label className="su-stepup-period"><span>Period</span><select aria-label="StepUp period" value={period} onChange={e=>choosePeriod(e.currentTarget.value as Parameters<typeof choosePeriod>[0])}><option value="live">{regularWindow?'Today · Live':'Today · Recorded'}</option><option value="single">Single date</option><option value="range">Date range</option><option value="recent">Recent sessions</option></select></label>}
    <div className="stepup-signal-toolbar su-stepup-period-buttons">
      <button type="button" className="stepup-btn" aria-pressed={selection==='live'} onClick={()=>setSelection('live')}>{regularWindow?'Today · Live':'Today · Recorded'}</button>
      <button type="button" className="stepup-btn" aria-pressed={selection==='single'} onClick={()=>setSelection('single')}>Single date</button>
      <button type="button" className="stepup-btn" aria-pressed={selection==='range'} onClick={()=>setSelection('range')}>Date range</button>
      <button type="button" className="stepup-btn" onClick={()=>{setFrom(new Date(Date.parse(today+'T00:00:00Z')-7*86400000).toISOString().slice(0,10));setTo(new Date(Date.parse(today+'T00:00:00Z')-86400000).toISOString().slice(0,10));setSelection('range');}}>Recent sessions</button>
    </div>
    {selection==='single'&&<div className="stepup-signal-toolbar">
      <label>Session <StepUpSessionDate label="Recorded session date" min={min} max={today} today={today} value={day} onChange={setDay}/></label>
    </div>}
    {selection==='range'&&<div className="stepup-signal-toolbar">
      <label>From <StepUpSessionDate label="From date" min={min} max={to||today} today={today} value={from} onChange={setFrom}/></label>
      <label>To <StepUpSessionDate label="To date" min={from||min} max={today} today={today} value={to} onChange={setTo}/></label>
    </div>}
    <div id="stepup-mode-content" role="tabpanel" aria-labelledby={'stepup-mode-'+mode}>
      {selection==='live'?(regularWindow?<><StepUpQualifiedPane mode={mode}/><details open={recordedOpen} onToggle={e=>setRecordedOpen(e.currentTarget.open)}><summary>Today · recorded signals</summary>{recordedOpen&&<StepUpObservedHistory day={today} mode={historyMode}/>}</details></>:<StepUpObservedHistory day={today} mode={historyMode}/>):
       selection==='single'?<StepUpObservedHistory day={day} mode={historyMode}/>:
       rangeValid?<StepUpObservedRange key={from+to+historyMode} from={from} to={to} mode={historyMode}/>:<p role="status">Choose a valid date range within the last 90 calendar days.</p>}
    </div>
  </section>;
}

export function StepUpSettingsPanel(){
  const [legacy,setLegacy]=useState(false);
  const q=useStepUpSignals(legacy);
  const d=legacy&&!q.isError?q.data:undefined;
  return <div className="stepup-settings-surface">
    <PanelCard><PanelSectionHeading title="Universe &amp; research" description="StepUp Next account-specific instrument selection, classification and isolated research."/>
      <StepUpResearchPane data={d?.next_strategy} sessionDate={d?.session_date} blocked={q.isError?'Market data unavailable':d?.reason} loading={q.isLoading} marketOpen={d?.market_open===true} onLegacyLiveChange={setLegacy}/>
    </PanelCard>
    <PanelCard><PanelSectionHeading title="Runtime verification" description="Read-only broker worker evidence."/><StepUpRuntimeSettings/></PanelCard>
    <ConfigNote>Underlying observations are not executable option entries or measured profitability.</ConfigNote>
  </div>;
}
