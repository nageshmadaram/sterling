import { useMobileBackLayer } from '../../hooks/useMobileBackLayer';
import { useEffect, useMemo, useRef, useState } from "react";
import { fetchPcrDesk, sessionIsoOf } from "../../lib/pcr/fetchPcr";
import {
  BAND_COPY,
  FLOW_MOVE_MIN,
  SESSION_CLOSE_MIN,
  SESSION_OPEN_MIN,
  buildGrid,
  slotObservationLabel,
  describeFlow,
  expiryKind,
  flowPath,
  formatExpiry,
  formatHhmm12,
  formatPcr,
  hhmmToMinutes,
  isValidPrint,
  lastValidSlot,
  liveAction,
  pcrBand,
  putShare,
  readBook,
  readPcr,
  type PcrAction,
} from "../../lib/pcr/slots";
import {
  PCR_INDICES,
  type PcrDeskPayload,
  type PcrIndex,
  type PcrMetric,
  type PcrSlot,
} from "../../lib/pcr/types";
import { formatIstIsoDate, getIstParts } from "../../lib/astro/time";
import { useKiteQuote } from "../../hooks/useKite";
import { underlyingQuoteKey } from "./board/boardTypes";
import { PCR_CSS } from "./pcrCss";
import { CombinedPcrTimeTable } from "./CombinedPcrTimeTable";
import {
  IndexTile, Path, ideaKind, playHint, moveTxt, stanceLab, fmtLtp, nowMinutes,
  type DeskRow, type FlowTapeItem, type TileField, type SectionId, type ColId, type Prefs,
  SECTIONS, TABLE_COLS, loadPrefs, savePrefs, expiryLong, shouldMergePcrTimeTables,
} from "./pcrWidgets";
import { Glyph } from '../../art/glyphs/Glyph';
import {RouteBreadcrumbs} from '../navigation/RouteBreadcrumbs';

export function PcrPane({ versionToggle }: { versionToggle?: React.ReactNode } = {}) {
  const [payload, setPayload] = useState<PcrDeskPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [index, setIndex] = useState<PcrIndex>("NIFTY");
  const [metric, setMetric] = useState<PcrMetric>("oi");
  const [tapeSortOrder, setTapeSortOrder] = useState<"desc" | "asc">("desc");
  const [now, setNow] = useState<Date | null>(null);
  const [liveIso, setLiveIso] = useState("");
  const [sessionIso, setSessionIso] = useState("");
  const [prefs, setPrefs] = useState<Prefs>(loadPrefs);
  const [prefsOpen, setPrefsOpen] = useState(false);
  const [metricOpen, setMetricOpen] = useState(false);
  useMobileBackLayer(prefsOpen,()=>setPrefsOpen(false),'pcr-options');
  useMobileBackLayer(metricOpen,()=>setMetricOpen(false),'pcr-metric');
  const prefsRef = useRef<HTMLDivElement>(null);
  const metricRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!metricOpen) return;
    const onDown = (e: PointerEvent) => { if (!metricRef.current?.contains(e.target as Node)) setMetricOpen(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setMetricOpen(false); };
    document.addEventListener('pointerdown', onDown);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('pointerdown', onDown); document.removeEventListener('keydown', onKey); };
  }, [metricOpen]);
  const writePrefs = (fn: (p: Prefs) => Prefs) => {
    setPrefs((p) => {
      const next = fn(p);
      savePrefs(next);
      return next;
    });
  };

  useEffect(() => {
    if (!prefsOpen) return;
    const onDown = (e: MouseEvent) => {
      if (prefsRef.current && !prefsRef.current.contains(e.target as Node)) setPrefsOpen(false);
    };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setPrefsOpen(false); };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [prefsOpen]);

  useEffect(() => {
    const tick = () => {
      const d = new Date();
      setNow((prev) => {
        if (!prev) return d;
        const a = getIstParts(prev);
        const b = getIstParts(d);
        if (a.hour === b.hour && a.minute === b.minute) return prev;
        return d;
      });
    };
    tick();
    const id = window.setInterval(tick, 5_000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const load = () => {
      fetchPcrDesk(null)
        .then((data) => {
          if (cancelled) return;
          setPayload(data);
          setError(null);
          const iso = sessionIsoOf(data);
          if (iso) {
            setLiveIso(iso);
            setSessionIso(iso);
          }
        })
        .catch((err: unknown) => {
          if (cancelled) return;
          setError(err instanceof Error ? err.message : "PCR feed unavailable");
        });
    };
    load();
    const resume = () => { if (document.visibilityState !== "hidden") load(); };
    window.addEventListener("pageshow", resume);
    window.addEventListener("online", resume);
    document.addEventListener("visibilitychange", resume);
    const id = window.setInterval(load, 8_000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
      window.removeEventListener("pageshow", resume);
      window.removeEventListener("online", resume);
      document.removeEventListener("visibilitychange", resume);
    };
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable)) return;
      const map: Record<string, PcrIndex> = { "1": "NIFTY", "2": "BANKNIFTY", "3": "FINNIFTY", "4": "SENSEX", "5": "MIDCPNIFTY" };
      const pick = map[e.key];
      if (pick) {
        setIndex(pick);
        writePrefs((p) => {
          const on = p.indices.includes(pick);
          return { ...p, indices: on ? p.indices.filter((id) => id !== pick) : [...p.indices, pick] };
        });
      }
      if (e.key === "a" || e.key === "A") writePrefs((p) => ({ ...p, indices: PCR_INDICES.map((u) => u.id) }));
      if (e.key === "p" || e.key === "P") writePrefs((p) => ({ ...p, path: !p.path }));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const kiteSyms = useMemo(() => PCR_INDICES.map((u) => underlyingQuoteKey(u.id)), []);
  const { data: liveQuotes } = useKiteQuote(kiteSyms, true, 3_000);
  const todayIso = now ? formatIstIsoDate(now) : liveIso;
  const series = payload?.series[index];
  const nowMin = now ? nowMinutes(now) : null;
  const inLiveSession = Boolean(
    nowMin != null && nowMin >= SESSION_OPEN_MIN && nowMin < SESSION_CLOSE_MIN,
  );
  const gridNowMin = inLiveSession && payload?.marketOpen !== false && sessionIso === todayIso ? nowMin : SESSION_CLOSE_MIN;
  const metricBoards = useMemo(() => {
    if (!payload) return null;
    const make = (m: PcrMetric) => {
      const out = {} as Record<PcrIndex, PcrSlot[]>;
      for (const u of PCR_INDICES) {
        const row = payload.series[u.id];
        if (!row) continue;
        out[u.id] = buildGrid(row.marks, row.latest, gridNowMin, m);
      }
      return out;
    };
    return { oi: make("oi"), volume: make("volume"), changeOi: make("changeOi") };
  }, [payload, gridNowMin]);
  const boards = metricBoards?.[metric] ?? null;
  const grid = boards?.[index] ?? [];
  const axis = boards?.NIFTY ?? boards?.[PCR_INDICES[0].id] ?? [];

  const indexTapes = useMemo(() => {
    const out: Record<PcrIndex, FlowTapeItem[]> = {
      NIFTY: [],
      BANKNIFTY: [],
      FINNIFTY: [],
      SENSEX: [],
      MIDCPNIFTY: [],
    };
    if (!metricBoards) return out;
    for (const u of PCR_INDICES) {
      const row = metricBoards.oi[u.id] ?? [];
      const list: FlowTapeItem[] = [];
      for (const s of row) {
        if (!isValidPrint(s.pcr, "oi")) continue;
        if (s.delta == null || Math.abs(s.delta) < FLOW_MOVE_MIN) continue;
        const line = describeFlow(u.short, s.hhmm, s.pcr, s.delta, "oi");
        list.push({
          id: `${u.id}-${s.hhmm}`,
          name: line.name,
          action: line.action,
          why: line.why,
          clock: slotObservationLabel(s),
          hhmm: line.hhmm,
          from: line.from,
          to: line.to,
          move: line.move,
        });
      }
      list.sort((a, b) => hhmmToMinutes(b.hhmm) - hhmmToMinutes(a.hhmm));
      if (list.length === 0) {
        const last = lastValidSlot(row, "oi");
        if (last && last.pcr != null && isValidPrint(last.pcr, "oi")) {
          const act = liveAction(last.pcr);
          list.push({
            id: `${u.id}-${last.hhmm}-latest`,
            name: u.short,
            action: act,
            why: `Current PCR is ${last.pcr.toFixed(2)}. Waiting on 15m delta moves.`,
            clock: slotObservationLabel(last),
            hhmm: last.hhmm,
            from: last.pcr,
            to: last.pcr,
            move: last.delta ?? 0,
          });
        }
      }
      out[u.id] = list;
    }
    return out;
  }, [metricBoards]);

  const deskRows = useMemo(() => {
    if (!metricBoards) return [];
    return PCR_INDICES.map((u) => {
      const oi = metricBoards.oi[u.id] ?? [];
      const book = readBook(u.short, oi, metricBoards.volume[u.id] ?? [], metricBoards.changeOi[u.id] ?? []);
      const last = lastValidSlot(oi, "oi");
      const raw = book.book?.to ?? last?.pcr ?? payload?.series[u.id]?.livePcr ?? payload?.series[u.id]?.latest?.pcr ?? null;
      const pcr = isValidPrint(raw, "oi") ? raw : null;
      const filled = oi.filter((s) => isValidPrint(s.pcr, "oi"));
      const prev = filled.length >= 2 ? filled[filled.length - 2] : null;
      const delta =
        pcr != null && prev?.pcr != null
          ? Math.round((pcr - prev.pcr) * 100) / 100
          : (last?.delta ?? null);
      const row = payload?.series[u.id];
      // A saved PCR session must keep its recorded spot/change; mixing it with
      // today's quote changes the historical interpretation of that OI book.
      const currentFeed = payload?.source === 'live' && payload.marketOpen !== false && sessionIso === todayIso;
      const q = currentFeed ? liveQuotes?.[underlyingQuoteKey(u.id)] : undefined;
      const liveLtp = typeof q?.last_price === "number" && q.last_price > 0 ? q.last_price : null;
      const close = typeof q?.ohlc?.close === "number" && q.ohlc.close > 0 ? q.ohlc.close : null;
      const liveChg =
        liveLtp != null && close != null
          ? Math.round(((liveLtp - close) / close) * 10000) / 100
          : (typeof q?.change === "number" ? q.change : null);
      const kind = row ? expiryKind(row.expiry, sessionIso || todayIso) : "weekly";
      const expiry = row
        ? `${kind === "today" ? "Today" : kind === "weekly" ? "Wk" : "Mo"} ${formatExpiry(row.expiry)}`
        : "—";
      const insight = readPcr(oi, liveChg ?? row?.spot.changePer ?? null);
      const action = insight.action;
      const band = last?.band ?? pcrBand(pcr);
      const flow =
        pcr != null && last?.hhmm
          ? describeFlow(u.short, last.hhmm, pcr, delta ?? 0, metric)
          : null;
      const flowAction: PcrAction = flow?.action ?? "Wait";
      const flowWhy = flow?.why ?? "";
      return {
        id: u.id,
        name: u.short,
        pcr,
        action,
        why: book.book?.why ?? "Waiting on the OI print.",
        path: book.book ? flowPath(book.book) : "—",
        move: book.book?.move ?? delta,
        vol: book.volumeStance,
        doi: book.deltaStance,
        spot: liveLtp ?? row?.spot.ltp ?? null,
        spotChg: liveChg ?? row?.spot.changePer ?? null,
        delta,
        putPct: putShare(pcr),
        expiry,
        expiryLong: row ? expiryLong(row.expiry, kind) : "—",
        maxPain: row?.spot.maxPain ?? null,
        hhmm: last?.hhmm ?? "",
        observationLabel: last ? slotObservationLabel(last) : 'Observation time unavailable',
        band,
        insight,
        flowAction,
        flowWhy,
        tape: indexTapes[u.id] ?? [],
      };
    });
  }, [metricBoards, payload, sessionIso, todayIso, liveQuotes, indexTapes]);
  const observedAt = payload?.asOf?.replace('T', ' ') || 'time unknown';
  const pcrStatus = !payload
    ? (error ? 'PCR unavailable · no current observation' : 'Waiting for PCR data')
    : error ? `Feed unavailable · last PCR ${observedAt} · not current`
    : payload.source === 'snapshot' ? `Historical PCR · ${observedAt} · not current`
    : payload.marketOpen === false ? `Market closed · PCR as of ${observedAt}`
    : sessionIso !== todayIso ? `Historical PCR · ${observedAt} · not current`
    : `PCR observation · ${observedAt}`;
  const pcrHistorical=!!payload&&(payload.source==='snapshot'||payload.marketOpen===false||sessionIso!==todayIso);
  useEffect(()=>{
    window.dispatchEvent(new CustomEvent('sterling-pcr-information',{detail:{
      status:pcrStatus,
      historical:pcrHistorical||!!error,
      explanation:error
        ? 'The current PCR feed is unavailable. A prior observation, if shown, is not current.'
        : payload?.marketOpen===false
          ? `Market closed · ${payload.sessionPhase?.replaceAll('_',' ')||'outside trading session'}. Displayed PCR prints are historical.`
          : payload?.source==='snapshot'
            ? `Historical snapshot for ${sessionIso||'saved session'}. Live PCR is unavailable.`
            : !payload
              ? 'Waiting for the PCR API to return a validated observation.'
              : 'Observation source: live. Interpret timestamps and trading-session phase on the readings.',
    }}));
    return () => { window.dispatchEvent(new CustomEvent('sterling-pcr-information', { detail: null })); };
  },[pcrStatus,pcrHistorical,error,payload?.source,payload?.marketOpen,payload?.sessionPhase,sessionIso]);
  const picked = prefs.indices;
  const pathOn = prefs.path;
  const showAll = picked.length === PCR_INDICES.length;
  const cols = PCR_INDICES.filter((u) => picked.includes(u.id));
  const sumRows = deskRows.filter((r) => picked.includes(r.id));
  // Every index uses the same canonical 15-minute buckets. Prefer the
  // selected indices' available timeline, not an unselected NIFTY series:
  // sparse responses may contain only SENSEX/Bank/Midcap observations.
  const selectedAxis = cols
    .map(u => boards?.[u.id])
    .find((slots): slots is PcrSlot[] => Array.isArray(slots) && slots.length > 0);
  const heatSlots = selectedAxis ?? axis;
  const insight = useMemo(() => readPcr(grid, series?.spot.changePer ?? null), [grid, series?.spot.changePer]);
  const displayTapeSlots = useMemo(() => {
    const rowsWithData: { slot: PcrSlot; rowIdx: number }[] = [];
    heatSlots.forEach((slot, rowIdx) => {
      const hasPrint = cols.some((u) => {
        const p = boards?.[u.id]?.[rowIdx]?.pcr;
        return p != null && isValidPrint(p, "oi");
      });
      if (hasPrint) {
        rowsWithData.push({ slot, rowIdx });
      }
    });
    return tapeSortOrder === "desc" ? [...rowsWithData].reverse() : rowsWithData;
  }, [heatSlots, cols, boards, tapeSortOrder]);
  const showSec = (id: SectionId) => prefs.sections[id];
  const mixedTimeTable = prefs.showTimeTables && showSec("heat") && showSec("tape")
    && shouldMergePcrTimeTables(prefs.timeTableMode, cols.length, prefs.mergeLimit);
  const showTile = (id: TileField) => prefs.tile[id] !== false;
  // Subgrid is appropriate only when every card renders the same core sections.
  // Custom visibility settings fall back to compact flow instead of leaving gaps.
  const alignTileSections = ([
    "print", "stamp", "split", "headline", "reason", "play",
    "bias", "conviction", "regime", "delta", "spot", "pain", "expiry",
  ] as TileField[]).every(showTile);
  const showCol = (id: ColId) => prefs.cols[id];
  const toggleSec = (id: SectionId) => writePrefs((p) => ({ ...p, sections: { ...p.sections, [id]: !p.sections[id] } }));
  const toggleCol = (id: ColId) => writePrefs((p) => ({ ...p, cols: { ...p.cols, [id]: !p.cols[id] } }));
  const toggleIndex = (id: PcrIndex) => {
    setIndex(id);
    writePrefs((p) => {
      const on = p.indices.includes(id);
      return { ...p, indices: on ? p.indices.filter((x) => x !== id) : [...p.indices, id] };
    });
  };
  const notesOn = (prefs.layout === "table" && showSec("read")) || showSec("legend");

  return (
    <div className="kite-pcr">
      <style>{PCR_CSS}</style>
      <div className="kp-desk">
        <header className={versionToggle ? "kp-head pcr-unified-bar" : "kp-head"}>
          <div className="kp-head-row">
            {versionToggle ? (
              <>
                <h1 className="pcr-unified-title">PCR</h1>
                {versionToggle}
                <div className="pcr-switcher pcr-metric-switcher" ref={metricRef}>
                  <button
                    type="button"
                    className="pcr-switcher-trigger"
                    aria-haspopup="menu"
                    aria-expanded={metricOpen}
                    aria-label="PCR metric"
                    onClick={() => setMetricOpen((v) => !v)}
                  >
                    <span>{metric === "oi" ? "OI" : metric === "volume" ? "Volume" : "ΔOI"}</span>
                    <svg width="11" height="11" viewBox="0 0 12 12" fill="none" aria-hidden="true"><path d="m3 4.5 3 3 3-3" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"/></svg>
                  </button>
                  {metricOpen && (
                    <div className="pcr-switcher-menu" role="menu" aria-label="Choose PCR metric">
                      {([["oi", "OI"], ["volume", "Volume"], ["changeOi", "ΔOI"]] as const).map(([id, label]) => (
                        <button
                          key={id}
                          type="button"
                          role="menuitemradio"
                          aria-checked={metric === id}
                          onClick={() => { setMetric(id); setMetricOpen(false); }}
                        >
                          <span>{label}</span>
                          {metric === id && <span className="pcr-switcher-dot" aria-hidden="true" />}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </>
            ) : (
              <>
                <div className="kp-desk-route">
                  <h1 className="kp-title kp-title-accessible">PCR Desk</h1>
                  <RouteBreadcrumbs items={[
                    {label:'Home',onSelect:()=>window.dispatchEvent(new CustomEvent('kite-nav-click',{detail:'dashboard'}))},
                    {label:'PCR Desk'},
                  ]}/>
                </div>
                <div className="kp-tabs" role="tablist" aria-label="PCR metric">
                  {([["oi", "OI"], ["volume", "Volume"], ["changeOi", "ΔOI"]] as const).map(([id, label]) => (
                    <button key={id} type="button" role="tab" aria-selected={metric === id} data-on={metric === id} onClick={() => setMetric(id)}>{label}</button>
                  ))}
                </div>
              </>
            )}
            <div className="kp-tools" ref={prefsRef}>
              <button type="button" className={versionToggle ? "kp-gear pcr-kebab-btn" : "kp-gear"} data-on={prefsOpen} aria-expanded={prefsOpen} aria-label="Settings" onClick={() => setPrefsOpen((v) => !v)}>
                <Glyph name={versionToggle ? "kebab" : "sliders"} size={versionToggle ? 18 : 16} weight={1.8} />
              </button>
              {prefsOpen ? (
                <div className="kp-prefs" role="dialog" aria-label="Settings">
                  <div className="kp-prefs-head">
                    <strong>Settings</strong>
                    <button type="button" className="kp-prefs-x" aria-label="Close settings" onClick={() => setPrefsOpen(false)}>×</button>
                  </div>
                  <div className="kp-prefs-body">
                    <h3>Layout</h3>
                    <div className="kp-pref-chips" role="tablist" aria-label="Layout">
                      <button type="button" data-on={prefs.layout === "tiles"} onClick={() => writePrefs((p) => ({ ...p, layout: "tiles" }))}>Tiles</button>
                      <button type="button" data-on={prefs.layout === "table"} onClick={() => writePrefs((p) => ({ ...p, layout: "table" }))}>Table</button>
                    </div>
                    <h3>Indices</h3>
                    <div className="kp-pref-chips" role="group" aria-label="Indices">
                      <button type="button" data-on={showAll} onClick={() => writePrefs((p) => ({ ...p, indices: showAll ? [] : PCR_INDICES.map((u) => u.id) }))}>All</button>
                      {PCR_INDICES.map((u) => (
                        <button key={u.id} type="button" data-on={picked.includes(u.id)} onClick={() => toggleIndex(u.id)}>{u.short}</button>
                      ))}
                    </div>
                    <h3>Time tables</h3>
                    <label>
                      <input type="checkbox" checked={prefs.showTimeTables}
                        onChange={e => writePrefs(p => ({ ...p, showTimeTables: e.target.checked }))} />
                      Show PCR &amp; Flow Tape tables
                    </label>
                    <div className="kp-pref-chips" role="group" aria-label="Time table arrangement">
                      <button type="button" data-on={prefs.timeTableMode === "auto"}
                        aria-pressed={prefs.timeTableMode === "auto"}
                        onClick={() => writePrefs(p => ({ ...p, timeTableMode: "auto" }))}>Auto-merge</button>
                      <button type="button" data-on={prefs.timeTableMode === "separate"}
                        aria-pressed={prefs.timeTableMode === "separate"}
                        onClick={() => writePrefs(p => ({ ...p, timeTableMode: "separate" }))}>Separate</button>
                      <button type="button" data-on={prefs.timeTableMode === "mixed"}
                        aria-pressed={prefs.timeTableMode === "mixed"}
                        onClick={() => writePrefs(p => ({ ...p, timeTableMode: "mixed" }))}>All mixed</button>
                    </div>
                    <label className="kp-merge-limit-label">
                      Auto-merge when up to
                      <select aria-label="Maximum indices for auto-merge"
                        value={prefs.mergeLimit}
                        onChange={e => writePrefs(p => ({ ...p, mergeLimit: Number(e.target.value) }))}>
                        {PCR_INDICES.map((_, i) => <option key={i + 1} value={i + 1}>{i + 1}</option>)}
                      </select>
                      indices selected
                    </label>
                    <p className="kp-sub kp-merge-help">
                      Default: merge for 1–2 indices; more selections use two tables.
                      Separate always shows two. All mixed always uses one 100%-width time table.
                    </p>
                    <h3>View</h3>
                    <div className="kp-pref-chips">
                      <button type="button" data-on={pathOn} onClick={() => writePrefs((p) => ({ ...p, path: !p.path }))}>Path</button>
                    </div>
                    <h3>Show</h3>
                    <div className="kp-pref-grid">
                      {SECTIONS.filter((s) => prefs.layout === "table" || s.id !== "read").map((s) => (
                        <label key={s.id}>
                          <input type="checkbox" checked={prefs.sections[s.id]} onChange={() => toggleSec(s.id)} />
                          {s.label}
                        </label>
                      ))}
                    </div>
                    {prefs.layout === "table" ? (
                      <>
                        <h3>Columns</h3>
                        <div className="kp-pref-grid">
                          {TABLE_COLS.map((c) => (
                            <label key={c.id}>
                              <input type="checkbox" checked={prefs.cols[c.id]} onChange={() => toggleCol(c.id)} />
                              {c.label}
                            </label>
                          ))}
                        </div>
                      </>
                    ) : null}
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </header>

        <div className="kp-body">
          {error && !payload ? <p className="kp-sub">{error}</p> : null}
          {pathOn ? (
            <div className="kp-stack" style={{ marginBottom: 10 }}>
              {(cols.length ? cols : PCR_INDICES).map((u) => {
                const row = payload?.series[u.id];
                const slots = boards?.[u.id] ?? [];
                if (!row) return null;
                return (
                  <div key={u.id}>
                    <p className="kp-kicker">{u.short}</p>
                    <Path slots={slots} marks={row.marks} />
                  </div>
                );
              })}
            </div>
          ) : null}
          {sumRows.length ? (
            <div className="kp-stack">
              {showSec("book") && prefs.layout === "tiles" ? (
                <div className={`kp-tiles${cols.length === 1 ? " one" : ""}${alignTileSections ? " aligned" : ""}${showTile("tape") ? " with-tape" : ""}`} data-testid="pcr-index-tiles">
                  {sumRows.map((row) => <IndexTile key={row.id} row={row} show={showTile} />)}
                </div>
              ) : null}
              {showSec("book") && prefs.layout === "table" ? (
                <div className="kp-sheet">
                  <table className="kp-book">
                    <thead>
                      <tr>
                        <th>Index</th>
                        {showCol("play") ? <th>Play</th> : null}
                        {showCol("pcr") ? <th className="num">OI PCR</th> : null}
                        {showCol("move") ? <th className="num">Move</th> : null}
                        {showCol("vol") ? <th className="mid">Vol</th> : null}
                        {showCol("doi") ? <th className="mid">ΔOI</th> : null}
                        {showCol("spot") ? <th className="num">Spot</th> : null}
                        {showCol("pc") ? <th className="mid">P/C</th> : null}
                        {showCol("expiry") ? <th>Expiry</th> : null}
                        {showCol("pain") ? <th className="num">Pain</th> : null}
                      </tr>
                    </thead>
                    <tbody>
                      {sumRows.map((row) => {
                        const kind = ideaKind(row.action);
                        return (
                          <tr key={row.id}>
                            <th>{row.name}</th>
                            {showCol("play") ? (
                              <td className="kp-play-cell">
                                <span className={`kp-play kp-act ${kind}`}>{row.action}</span>
                                <span className="kp-tip">{playHint(row.action)}</span>
                              </td>
                            ) : null}
                            {showCol("pcr") ? (
                              <td className="kp-pcr-cell num">
                                <div className="kp-pcr-wrap">
                                  <span className="kp-pcr-val">{row.pcr != null ? formatPcr(row.pcr) : "—"}</span>
                                  <small className="kp-observation">{row.observationLabel}</small>
                                  {row.pcr != null && row.flowAction ? (
                                    <span
                                      className={`kp-flow-pill kp-act ${ideaKind(row.flowAction)}`}
                                      title={row.flowWhy || undefined}
                                    >
                                      {row.flowAction}
                                    </span>
                                  ) : null}
                                </div>
                              </td>
                            ) : null}
                            {showCol("move") ? (
                              <td className="kp-move num">
                                {row.path}
                                {row.move != null ? (
                                  <span className={(row.move ?? 0) > 0 ? "text-up" : (row.move ?? 0) < 0 ? "text-down" : ""}>
                                    {" "}{moveTxt(row.move)}
                                  </span>
                                ) : null}
                              </td>
                            ) : null}
                            {showCol("vol") ? <td className={`kp-st ${row.vol} mid`}>{stanceLab(row.vol)}</td> : null}
                            {showCol("doi") ? <td className={`kp-st ${row.doi} mid`}>{stanceLab(row.doi)}</td> : null}
                            {showCol("spot") ? (
                              <td className="num">
                                <span className="kp-spot">
                                  <span className="ltp">{fmtLtp(row.spot)}</span>
                                  {row.spotChg != null ? (
                                    <span className={`kp-chg ${row.spotChg >= 0 ? "text-up" : "text-down"}`}>
                                      {row.spotChg >= 0 ? "+" : ""}{row.spotChg.toFixed(2)}%
                                    </span>
                                  ) : null}
                                </span>
                              </td>
                            ) : null}
                            {showCol("pc") ? <td className="mid">{row.putPct == null ? "—" : `${Math.round(row.putPct * 100)}/${100 - Math.round(row.putPct * 100)}`}</td> : null}
                            {showCol("expiry") ? <td>{row.expiry}</td> : null}
                            {showCol("pain") ? <td className="num">{fmtLtp(row.maxPain)}</td> : null}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              ) : null}
              {mixedTimeTable ? (
                <CombinedPcrTimeTable key={sessionIso || todayIso} cols={cols} slots={heatSlots} boards={boards}
                  metric={metric} sortOrder={tapeSortOrder}
                  onToggleSort={() => setTapeSortOrder(o => o === "desc" ? "asc" : "desc")} />
              ) : null}
              {prefs.showTimeTables && showSec("heat") && !mixedTimeTable ? (
                <div className={`kp-sheet kp-sheet-heat${cols.length === 1 ? " one" : ""}`} data-columns={cols.length} role="region" aria-label="PCR time grid" tabIndex={0}>
                  {cols.length === 0 ? (
                    <div className="kp-heat-empty" role="status">Select at least one index in Settings to view PCR readings.</div>
                  ) : (
                  <table className="kp-heat-table" aria-label="15-minute PCR readings"
                    style={{ minWidth: `${96 + cols.length * 156}px` }}>
                    <colgroup>
                      <col className="c-time" />
                      {cols.map((u) => <col key={u.id} />)}
                    </colgroup>
                    <thead>
                      <tr>
                        <th scope="col">Time</th>
                        {cols.map((u) => (
                          <th scope="col" key={u.id} title={u.label} data-on={!showAll && index === u.id}>{u.label}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {heatSlots.map((slot, row) => (
                        <tr key={slot.hhmm} className="kp-heat-row" data-live={slot.live}>
                          <th scope="row" title={slot.live ? `Forming until ${slot.hhmm}` : slot.hhmm}>
                            <span>{slot.hhmm}</span>
                            {slot.live && <span className="kp-heat-live" aria-label="Forming interval">Live</span>}
                          </th>
                          {cols.map((u) => {
                            const s = boards?.[u.id]?.[row];
                            const flow =
                              s?.pcr != null && s.delta != null && Math.abs(s.delta) >= FLOW_MOVE_MIN
                                ? describeFlow(u.short, s.hhmm, s.pcr, s.delta, metric)
                                : null;
                            return (
                              <td key={u.id} aria-label={`${u.label}: ${s?.pcr == null ? "no reading" : formatPcr(s.pcr)}. ${flow?.action ?? "No new signal"}. ${slotObservationLabel(s)}`}>
                                <span className={`kp-heat kp-band-${s?.band ?? "empty"}`}>
                                  <span className="kp-heat-val">{s?.pcr == null ? "—" : formatPcr(s.pcr)}</span>
                                  {flow ? (
                                    <span
                                      className={`kp-heat-flow-tag kp-act ${ideaKind(flow.action)}`}
                                      title={`${flow.action}: ${flow.why}`}
                                    >
                                      {flow.action === "Wait" ? "WAIT" : flow.action === "Buy CE" ? "CE" : "PE"}
                                    </span>
                                  ) : <span className="kp-heat-flow-tag kp-heat-flow-tag--empty" aria-hidden="true" />}
                                </span>
                                {s?.live && <small className="kp-observation">{slotObservationLabel(s)}</small>}
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  )}
                </div>
              ) : null}
              {prefs.showTimeTables && showSec("tape") && !mixedTimeTable ? (
                <div className={`kp-sheet kp-sheet-tape${cols.length === 1 ? " one" : ""}`}>
                  <div className="kp-sheet-head">
                    <div>
                      <h2 className="kp-sheet-title">Flow Tape</h2>
                      <p className="kp-sub" style={{ margin: "2px 0 0" }}>
                        15-minute PCR delta flows · {cols.map((u) => u.short).join(" · ")}
                      </p>
                    </div>
                    <div className="kp-sheet-tools">
                      <button
                        type="button"
                        className="kp-sort-toggle"
                        onClick={() => setTapeSortOrder((o) => (o === "desc" ? "asc" : "desc"))}
                        title="Toggle sort order"
                      >
                        {tapeSortOrder === "desc" ? "Newest first ↓" : "Oldest first ↑"}
                      </button>
                    </div>
                  </div>
                  <div className="kp-tape-viewport" role="region" aria-label="Flow Tape entries">
                  <table className="kp-tape-table" style={{ minWidth: `${84 + cols.length * 210}px` }}>
                    <colgroup>
                      <col className="c-time" />
                      {cols.map((u) => <col key={u.id} />)}
                    </colgroup>
                    <thead>
                      <tr>
                        <th>Time</th>
                        {cols.map((u) => (
                          <th key={u.id} scope="col" data-on={!showAll && index === u.id}>{u.short}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {displayTapeSlots.length ? (
                        displayTapeSlots.map(({ slot, rowIdx }) => (
                          <tr key={slot.hhmm} className="kp-tape-row" data-live={slot.live}>
                            <th scope="row" title={slot.live ? `Forming until ${slot.hhmm}` : slot.hhmm}
                              aria-label={slot.live ? `Forming until ${slot.hhmm}` : formatHhmm12(slot.hhmm)}>
                              {formatHhmm12(slot.hhmm)}
                            </th>
                            {cols.map((u) => {
                              const s = boards?.[u.id]?.[rowIdx];
                              if (!s || s.pcr == null || !isValidPrint(s.pcr, "oi")) {
                                return (
                                  <td key={u.id} className="kp-tape-td-empty">
                                    <span className="kp-muted">—</span>
                                  </td>
                                );
                              }
                              const flow =
                                s.delta != null && Math.abs(s.delta) >= FLOW_MOVE_MIN
                                  ? describeFlow(u.short, s.hhmm, s.pcr, s.delta, metric)
                                  : null;
                              if (!flow) {
                                return (
                                  <td key={u.id} className="kp-tape-td">
                                    {s.live && <small className="kp-observation">{slotObservationLabel(s)}</small>}
                                    <div className="kp-tape-cell-head kp-tape-cell-head--quiet">
                                      <span className="kp-tape-action kp-muted">—</span>
                                      <span className="kp-tape-move kp-tape-move--quiet">{s.pcr.toFixed(2)} · flat</span>
                                    </div>
                                  </td>
                                );
                              }
                              return (
                                <td key={u.id} className={`kp-tape-td kp-flow-${ideaKind(flow.action)}`}>
                                  {s.live && <small className="kp-observation">{slotObservationLabel(s)}</small>}
                                  <div className="kp-tape-cell">
                                    <div className="kp-tape-cell-head" title={flow.why}>
                                      <span className={`kp-tape-action kp-act ${ideaKind(flow.action)}`}>
                                        {flow.action === "Buy CE" ? "CE" : flow.action === "Buy PE" ? "PE" : "WAIT"}
                                      </span>
                                      <span className="kp-tape-move">
                                        {flow.from != null && flow.to != null
                                          ? `${flow.from.toFixed(2)} → ${flow.to.toFixed(2)}`
                                          : `${s.pcr.toFixed(2)}`}
                                        {flow.move != null
                                          ? ` (${flow.move > 0 ? "+" : ""}${flow.move.toFixed(2)})`
                                          : ""}
                                      </span>
                                      <details className="kp-tape-reason">
                                        <summary aria-label={`Explain ${u.short} flow at ${slot.hhmm}`}>Why</summary>
                                        <span>{flow.why}</span>
                                      </details>
                                    </div>
                                  </div>
                                </td>
                              );
                            })}
                          </tr>
                        ))
                      ) : (
                        <tr>
                          <td colSpan={cols.length + 1} className="kp-tape-empty" style={{ padding: "20px 0" }}>
                            Waiting on 15-minute PCR prints.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                  </div>
                </div>
              ) : null}
            </div>
          ) : pathOn ? null : (
            <p className="kp-sub">{payload ? (picked.length ? "No F&O prints yet this session." : "Pick an index.") : "Loading put-call prints…"}</p>
          )}
          {payload && notesOn ? (
            <div className="kp-notes">
              {prefs.layout === "table" && showSec("read") ? (
                <div className="kp-card kp-read">
                  <p className="kp-kicker">Read · {PCR_INDICES.find((u) => u.id === index)?.short}</p>
                  <h2>{insight.headline}</h2>
                  <p className="kp-sub">{insight.reason}</p>
                  <div className="kp-read-play">
                    <span className={`kp-play-tag kp-act ${ideaKind(insight.action)}`}>{insight.action}</span>
                    <p className="kp-sub">{insight.play}</p>
                  </div>
                  <div className="kp-conv">
                    <div className="kp-conv-cell kp-conv-bias">
                      <div className="lab">Bias</div>
                      <div className={`val ${insight.bias === "Bullish" ? "text-up" : insight.bias === "Bearish" ? "text-down" : ""}`}>{insight.bias}</div>
                    </div>
                    <div className="kp-conv-cell kp-conv-confidence">
                      <div className="lab">Conviction {insight.conviction}</div>
                      <div className="kp-bar"><span style={{ width: `${insight.conviction}%` }} /></div>
                    </div>
                    <div className="kp-conv-cell kp-conv-regime">
                      <div className="lab">Regime</div>
                      <div className="val">{insight.regime}</div>
                    </div>
                  </div>
                </div>
              ) : null}

              {showSec("legend") ? (
                <section className="kp-card kp-legend" aria-label="How to read PCR">
                  <p className="kp-kicker">How to read PCR</p>
                  <ul>
                    {(["positive", "highly-positive", "extreme-positive", "negative", "highly-negative", "extreme-negative"] as const).map((id) => (
                      <li key={id}>
                        <i className={`kp-swatch kp-band-${id}`} />
                        {BAND_COPY[id].hint}
                      </li>
                    ))}
                  </ul>
                  <p className="kp-sub" style={{ marginTop: 8 }}>
                    OI PCR is put open interest ÷ call open interest on the front weekly expiry (monthly when that is the listed series). Watch the 15-minute change, not a single print.
                  </p>
                </section>
              ) : null}
            </div>
          ) : null}
          <p className="kp-foot">Settings → Indices to pick Nifty / Bank / Fin / Sensex / Midcap. 1–5 toggle · A all · P path</p>
        </div>
      </div>
    </div>
  );
}
