import { openSettingsSection } from '../config/registry';
import type {
  SectorRsCandidate,
  SectorRsDaySummary,
  SectorRsFeedSignal,
  SectorRsSnapshot,
  SectorRsSnapshotAnchor,
  SectorRsSnapshotSector,
} from './sectorRsTypes';

interface AnalysisDeskProps {
  snapshot?: SectorRsSnapshot;
  snapshotLoading: boolean;
  snapshotError: boolean;
  dayFallback?: SectorRsDaySummary;
  daySignals: SectorRsFeedSignal[];
  onRetrySnapshot: () => void;
  onOpenChart?: (symbol: string) => void;
  onOrderCandidate: (c: SectorRsCandidate) => void;
}

const fmt = (n: number | null | undefined, digits = 2) =>
  n == null || !Number.isFinite(n) ? '—' : n.toFixed(digits);

const fmtNum = (n: number | null | undefined, digits = 2) =>
  n == null || !Number.isFinite(n)
    ? '—'
    : n.toLocaleString('en-IN', { minimumFractionDigits: digits, maximumFractionDigits: digits });

const fmtSignedPct = (n: number | null | undefined) => {
  if (n == null || !Number.isFinite(n)) return '—';
  if (n > 0) return `+${n.toFixed(2)}%`;
  if (n < 0) return `−${Math.abs(n).toFixed(2)}%`;
  return '0.00%';
};

function regimeMeta(regime: string | undefined): {
  label: string;
  tone: 'bull' | 'bear' | 'chop' | 'wait';
} {
  if (regime === 'BULLISH') return { label: 'BULLISH', tone: 'bull' };
  if (regime === 'BEARISH') return { label: 'BEARISH', tone: 'bear' };
  if (regime === 'PRE_30M_CLOSE') return { label: 'PRE 09:45', tone: 'wait' };
  return { label: 'NEUTRAL CHOP', tone: 'chop' };
}

function stateBadgeMeta(c: SectorRsCandidate): { label: string; tone: 'bull' | 'warn' | 'bear' | 'muted' } {
  if (c.selected_pick) return { label: 'PICK #1 · OPTIMAL', tone: 'bull' };
  if (c.overlap_blocked) return { label: 'OVERLAP CAP', tone: 'warn' };
  if (c.state === 'OPTIMAL_ENTRY') return { label: 'OPTIMAL ENTRY', tone: 'bull' };
  if (c.state === 'ARMED_WATCH') return { label: 'ARMED WATCH', tone: 'warn' };
  if (c.state === 'TOO_EARLY') return { label: 'TOO EARLY', tone: 'muted' };
  if (c.state === 'TOO_LATE') return { label: 'TOO LATE', tone: 'bear' };
  if (c.state === 'LOW_RR') return { label: 'LOW R:R', tone: 'muted' };
  return { label: 'INVALIDATED', tone: 'bear' };
}

function clamp(v: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, v));
}

/**
 * Geometric SVG rendering of the 09:15-09:45 Nifty 30m Opening Range candle.
 * Uses true OHLC proportions when live snapshot data is loaded, or mathematically
 * reconstructs exact CLV + Body proportions from persisted day metadata.
 */
function CandleAnatomySvg({ anchor }: { anchor: SectorRsSnapshotAnchor }) {
  const hi = anchor.high > 0 ? anchor.high : anchor.or_high;
  const lo = anchor.low > 0 ? anchor.low : anchor.or_low;
  const hasRange = Number.isFinite(hi) && Number.isFinite(lo) && hi > lo;

  const yTop = 18;
  const yBot = 84;
  const spanY = yBot - yTop;
  const xCenter = 54;

  if (!hasRange) {
    return (
      <svg
        className="srs-an-candle-svg"
        viewBox="0 0 108 104"
        role="img"
        aria-label="Waiting for 09:45 opening range"
      >
        <line x1="16" y1={yTop} x2="92" y2={yTop} className="srs-an-svg-orline" />
        <line x1="16" y1={yBot} x2="92" y2={yBot} className="srs-an-svg-orline" />
        <rect x="45" y="34" width="18" height="34" rx="2" className="srs-an-svg-waitbox" />
        <text x={xCenter} y="12" textAnchor="middle" className="srs-an-svg-lbl">OR HIGH —</text>
        <text x={xCenter} y="98" textAnchor="middle" className="srs-an-svg-lbl">OR LOW —</text>
      </svg>
    );
  }

  const clv = clamp(anchor.clv ?? 0.5, 0, 1);
  const bodyRatio = clamp(anchor.body_ratio ?? 0.5, 0.04, 1);
  const range = hi - lo;
  const closePx = anchor.close > 0 ? anchor.close : lo + clv * range;
  const isBull =
    anchor.regime === 'BULLISH' ||
    (anchor.close > 0 && anchor.open > 0 ? anchor.close >= anchor.open : clv >= 0.5);
  const openPx =
    anchor.open > 0
      ? anchor.open
      : isBull
        ? Math.max(lo, closePx - bodyRatio * range)
        : Math.min(hi, closePx + bodyRatio * range);

  const yOf = (px: number) => yTop + ((hi - clamp(px, lo, hi)) / range) * spanY;
  const yOpen = yOf(openPx);
  const yClose = yOf(closePx);
  const bodyTop = Math.min(yOpen, yClose);
  const bodyHeight = Math.max(3, Math.abs(yClose - yOpen));
  const toneClass =
    anchor.regime === 'BULLISH'
      ? 'srs-an-svg--bull'
      : anchor.regime === 'BEARISH'
        ? 'srs-an-svg--bear'
        : 'srs-an-svg--chop';

  const hasPrevInRange =
    anchor.prev_close > 0 && anchor.prev_close >= lo - range * 0.15 && anchor.prev_close <= hi + range * 0.15;
  const yPrev = hasPrevInRange ? yOf(anchor.prev_close) : null;

  return (
    <svg
      className={`srs-an-candle-svg ${toneClass}`}
      viewBox="0 0 108 104"
      role="img"
      aria-label={`Nifty 30-minute candle from ${fmtNum(lo)} to ${fmtNum(hi)}`}
    >
      <line x1="12" y1={yTop} x2="96" y2={yTop} className="srs-an-svg-orline" />
      <line x1="12" y1={yBot} x2="96" y2={yBot} className="srs-an-svg-orline" />
      {yPrev != null && (
        <line x1="18" y1={yPrev} x2="90" y2={yPrev} className="srs-an-svg-prevline" />
      )}
      <line x1={xCenter} y1={yTop} x2={xCenter} y2={yBot} className="srs-an-svg-wick" />
      <rect x={xCenter - 9} y={bodyTop} width="18" height={bodyHeight} rx="2" className="srs-an-svg-body" />
      <line x1={xCenter + 9} y1={yClose} x2={xCenter + 22} y2={yClose} className="srs-an-svg-closetick" />
      <circle cx={xCenter + 22} cy={yClose} r="2.2" className="srs-an-svg-closedot" />
      <text x={xCenter} y="12" textAnchor="middle" className="srs-an-svg-lbl">
        ORH {fmtNum(anchor.or_high || hi, 2)}
      </text>
      <text x={xCenter} y="98" textAnchor="middle" className="srs-an-svg-lbl">
        ORL {fmtNum(anchor.or_low || lo, 2)}
      </text>
    </svg>
  );
}

/**
 * Symmetric zero-baseline diverging Tornado matrix for all tracked sectors.
 */
function SectorTornadoMatrix({
  sectors,
  unmappedSectors,
  catalogCount,
  mappingSource,
  anchorRegime,
}: {
  sectors: SectorRsSnapshotSector[];
  unmappedSectors: string[];
  catalogCount?: number;
  mappingSource?: string;
  anchorRegime: string;
}) {
  const maxAbs = Math.max(
    0.25,
    ...sectors.map((s) => (s.rs_score != null && Number.isFinite(s.rs_score) ? Math.abs(s.rs_score) : 0)),
  );
  const pickedCount = sectors.filter((s) => s.picked).length;
  const isBear = anchorRegime === 'BEARISH';

  return (
    <section className="srs-an-card" aria-label="Sector relative strength ranking">
      <div className="srs-an-head">
        <div className="srs-an-head-l">
          <span className="srs-an-eyebrow">STAGE 02 · SECTOR RS RANKING</span>
          <span className="srs-an-subtitle">
            {pickedCount > 0
              ? `Top ${pickedCount} aligned sectors vs Nifty${isBear ? ' (weakest leaders)' : ' (strongest leaders)'}`
              : 'All tracked sector benchmarks vs Nifty 50'}
          </span>
        </div>
        <div className="srs-an-head-r">
          {typeof catalogCount === 'number' && catalogCount > 0 ? (
            <span className="srs-an-chip" title={`Mapping: ${mappingSource || 'catalog'}`}>
              {catalogCount.toLocaleString('en-IN')} NSE
            </span>
          ) : (
            <span className="srs-an-chip">6 Indices</span>
          )}
        </div>
      </div>

      <div className="srs-an-tornado-axis" aria-hidden="true">
        <span>Sector</span>
        <div className="srs-an-axis-scale">
          <span>Lagging</span>
          <span>0%</span>
          <span>Leading</span>
        </div>
        <span className="srs-an-axis-right">RS · Stocks</span>
      </div>

      <div className="srs-an-tornado-list">
        {sectors.map((sec) => {
          const score = sec.rs_score;
          const hasScore = score != null && Number.isFinite(score);
          const pctHalf = hasScore ? clamp((Math.abs(score) / maxAbs) * 48, 2, 48) : 0;
          const positive = hasScore && score >= 0;
          const isUnmappedPicked = sec.picked && (sec.constituent_count === 0 || unmappedSectors.includes(sec.index_key));
          const hasCount = typeof sec.constituent_count === 'number';
          const barClass = !sec.available
            ? 'srs-an-tbar--na'
            : positive
              ? sec.picked
                ? 'srs-an-tbar--bull-pick'
                : 'srs-an-tbar--bull'
              : sec.picked
                ? 'srs-an-tbar--bear-pick'
                : 'srs-an-tbar--bear';

          return (
            <div
              key={sec.index_key}
              className={`srs-an-tornado-row ${sec.picked ? 'srs-an-tornado-row--picked' : ''}`}
            >
              <div className="srs-an-t-name">
                <span className={`srs-an-rank ${sec.picked ? 'srs-an-rank--top' : ''}`}>
                  {sec.rank != null ? `#${sec.rank}` : '—'}
                </span>
                <span className="srs-an-t-lbl" title={sec.index_key}>
                  {sec.label}
                </span>
                {sec.overlap_warning && (
                  <span className="srs-an-overlap" title="BankNifty & Finance overlap">
                    OVL
                  </span>
                )}
              </div>

              <div className="srs-an-t-track" aria-hidden="true">
                <span className="srs-an-t-zero" />
                {hasScore && (
                  <span
                    className={`srs-an-tbar ${barClass}`}
                    style={
                      positive
                        ? { left: '50%', width: `${pctHalf}%` }
                        : { right: '50%', width: `${pctHalf}%` }
                    }
                  />
                )}
              </div>

              <div className="srs-an-t-right">
                <span
                  className={`srs-an-t-val ${
                    !hasScore ? 'srs-flat' : score >= 0 ? 'srs-pos' : 'srs-neg'
                  }`}
                >
                  {hasScore ? fmtSignedPct(score) : 'N/A'}
                </span>
                {isUnmappedPicked ? (
                  <button
                    type="button"
                    className="srs-an-map-chip"
                    onClick={() => openSettingsSection('sectorRs')}
                    title={`Assign NSE catalog stocks for ${sec.index_key}`}
                  >
                    0 · Map
                  </button>
                ) : hasCount ? (
                  <span className="srs-an-cov" title={`${sec.constituent_count} mapped catalog stocks`}>
                    {sec.constituent_count}
                  </span>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>

      {unmappedSectors.length > 0 && (
        <div className="srs-an-inline-action">
          <span>
            Unmapped basket{unmappedSectors.length > 1 ? 's' : ''}: <strong>{unmappedSectors.join(', ')}</strong> (no static stock fallback)
          </span>
          <button
            type="button"
            className="srs-an-link-btn"
            onClick={() => openSettingsSection('sectorRs')}
          >
            Assign Stocks →
          </button>
        </div>
      )}
    </section>
  );
}

/**
 * Spatial price-runway gauge: maps Stop Loss -> Entry -> Optimal Chase Band -> Target 1
 * along a linear normalized coordinate track so traders immediately see chase risk.
 */
function ProximityRunwayGauge({ candidate }: { candidate: SectorRsCandidate }) {
  const d = candidate.direction === 'LONG' ? 1 : -1;
  const risk = d * (candidate.entry - candidate.stop_loss);
  const reward = d * (candidate.target_1 - candidate.stop_loss);
  const safeSpan = Math.max(risk * 1.4, reward * 1.04, 0.01);

  const entryPct = clamp((risk / safeSpan) * 100, 14, 52);
  const bandDelta = Math.max(0, candidate.chase_band || risk * 0.3);
  const bandEndPct = clamp(((risk + bandDelta) / safeSpan) * 100, entryPct + 4, 82);
  const tgtPct = clamp((reward / safeSpan) * 100, bandEndPct + 6, 97);
  const ltpDelta = d * (candidate.ltp - candidate.stop_loss);
  const ltpPct = clamp((ltpDelta / safeSpan) * 100, 2, 98);

  const pinTone =
    candidate.state === 'OPTIMAL_ENTRY'
      ? 'srs-an-pin--opt'
      : candidate.state === 'TOO_LATE' || candidate.state === 'INVALIDATED'
        ? 'srs-an-pin--late'
        : 'srs-an-pin--warn';

  return (
    <div className="srs-an-runway" aria-label={`Price runway SL ${fmt(candidate.stop_loss)}, Entry ${fmt(candidate.entry)}, LTP ${fmt(candidate.ltp)}, T1 ${fmt(candidate.target_1)}`}>
      <div className="srs-an-runway-track">
        <span className="srs-an-runway-risk" style={{ left: '2%', width: `${Math.max(2, entryPct - 2)}%` }} />
        <span
          className="srs-an-runway-opt"
          style={{ left: `${entryPct}%`, width: `${Math.max(4, bandEndPct - entryPct)}%` }}
          title={`Optimal entry chase window: +0.00 to +${fmt(bandDelta)}`}
        />
        <span className="srs-an-runway-sl" style={{ left: '2%' }} title={`Stop Loss ${fmt(candidate.stop_loss)}`} />
        <span className="srs-an-runway-entry" style={{ left: `${entryPct}%` }} title={`Entry ${fmt(candidate.entry)}`} />
        <span className="srs-an-runway-tgt" style={{ left: `${tgtPct}%` }} title={`Target 1 ${fmt(candidate.target_1)}`} />
        <span
          className={`srs-an-runway-ltp ${pinTone}`}
          style={{ left: `${ltpPct}%` }}
          title={`LTP ${fmt(candidate.ltp)} (${fmtSignedPct(candidate.signed_dist_pct)}, ${fmt(candidate.chase_risk_ratio)}R)`}
        />
      </div>
      <div className="srs-an-runway-labels">
        <span className="srs-neg">SL ₹{fmt(candidate.stop_loss)}</span>
        <span>In ₹{fmt(candidate.entry)}</span>
        <span className="srs-an-ltp-pill">
          LTP ₹{fmt(candidate.ltp)} ({candidate.chase_risk_ratio >= 0 ? '+' : ''}{fmt(candidate.chase_risk_ratio)}R)
        </span>
        <span className="srs-pos">T1 ₹{fmt(candidate.target_1)}</span>
      </div>
    </div>
  );
}

/**
 * Clean 4-stage pipeline gate checklist shown when 0 consolidated setups qualified.
 */
function PipelineGateChecklist({
  anchor,
  sectors,
  unmappedSectors,
  candidateCount,
  mappingSource,
  emptyReason,
}: {
  anchor: SectorRsSnapshotAnchor;
  sectors: SectorRsSnapshotSector[];
  unmappedSectors: string[];
  candidateCount: number;
  mappingSource?: string;
  emptyReason: string;
}) {
  const anchorOk = anchor.regime === 'BULLISH' || anchor.regime === 'BEARISH';
  const picked = sectors.filter((s) => s.picked);
  const totalMapped = sectors.reduce((acc, s) => acc + (s.constituent_count ?? 0), 0);

  return (
    <div className="srs-an-gates" role="list" aria-label="Pipeline qualification stages">
      <div className="srs-an-gate" role="listitem">
        <span className="srs-an-gate-num">01</span>
        <div className="srs-an-gate-body">
          <span className="srs-an-gate-title">Nifty 30m Close Anchor</span>
          <span className="srs-an-gate-sub">
            {anchorOk
              ? `${anchor.regime} (${fmtSignedPct(anchor.chg_pct)}) · CLV ${fmt(anchor.clv)} · Body ${fmt(anchor.body_ratio)}`
              : anchor.reason}
          </span>
        </div>
        <span className={`srs-an-gate-pill ${anchorOk ? 'srs-an-gate-pill--pass' : 'srs-an-gate-pill--hold'}`}>
          {anchorOk ? 'PASS' : 'HOLD'}
        </span>
      </div>

      <div className="srs-an-gate" role="listitem">
        <span className="srs-an-gate-num">02</span>
        <div className="srs-an-gate-body">
          <span className="srs-an-gate-title">Top-{Math.max(1, picked.length || 3)} Sector Selection</span>
          <span className="srs-an-gate-sub">
            {picked.length > 0
              ? picked.map((s) => `#${s.rank} ${s.label} (${fmtSignedPct(s.rs_score)})`).join(' · ')
              : 'Waiting for directional Nifty 30m close'}
          </span>
        </div>
        <span className={`srs-an-gate-pill ${picked.length > 0 ? 'srs-an-gate-pill--pass' : 'srs-an-gate-pill--wait'}`}>
          {picked.length > 0 ? `${picked.length} PICKED` : 'WAIT'}
        </span>
      </div>

      <div className="srs-an-gate" role="listitem">
        <span className="srs-an-gate-num">03</span>
        <div className="srs-an-gate-body">
          <span className="srs-an-gate-title">Broker-Catalog Constituents</span>
          <span className="srs-an-gate-sub">
            {unmappedSectors.length > 0
              ? `No mapped stocks for ${unmappedSectors.join(', ')}`
              : totalMapped > 0
                ? `${totalMapped} mapped equities evaluated (${mappingSource || 'catalog'})`
                : 'Uses dynamic live catalog sector assignments only'}
          </span>
        </div>
        {unmappedSectors.length > 0 ? (
          <button
            type="button"
            className="srs-an-gate-btn"
            onClick={() => openSettingsSection('sectorRs')}
          >
            Map Stocks
          </button>
        ) : (
          <span className={`srs-an-gate-pill ${totalMapped > 0 ? 'srs-an-gate-pill--pass' : 'srs-an-gate-pill--wait'}`}>
            {totalMapped > 0 ? 'MAPPED' : 'CHECK'}
          </span>
        )}
      </div>

      <div className="srs-an-gate" role="listitem">
        <span className="srs-an-gate-num">04</span>
        <div className="srs-an-gate-body">
          <span className="srs-an-gate-title">LTP Proximity &amp; Eff R:R Gate</span>
          <span className="srs-an-gate-sub">{emptyReason}</span>
        </div>
        <span className="srs-an-gate-pill srs-an-gate-pill--wait">
          {candidateCount} READY
        </span>
      </div>
    </div>
  );
}

/**
 * Design-crafted Top-Down Sector RS Analysis Desk.
 * Renders:
 * 1) Hero Nifty 50 30m Anchor & SVG Opening-Range Candle Anatomy
 * 2) Symmetric Zero-Baseline Diverging Sector RS Tornado Chart (6 NSE Indices)
 * 3) Spatial LTP Proximity Runway / Pipeline Qualification Funnel
 */
export function SectorRsAnalysisDesk({
  snapshot,
  snapshotLoading,
  snapshotError,
  dayFallback,
  daySignals,
  onRetrySnapshot,
  onOpenChart,
  onOrderCandidate,
}: AnalysisDeskProps) {
  // Build unified anchor & sector models, preferring full live snapshot over cached day summary.
  const fallbackAnchor = dayFallback?.anchor;
  const anchor: SectorRsSnapshotAnchor | null = snapshot?.anchor
    ? snapshot.anchor
    : fallbackAnchor
      ? {
          ...fallbackAnchor,
          open: 0,
          high: fallbackAnchor.or_high,
          low: fallbackAnchor.or_low,
          close: 0,
          prev_close: 0,
          confirmed_at: null,
        }
      : null;

  const sectors: SectorRsSnapshotSector[] =
    snapshot?.sectors ??
    (dayFallback?.sectors ?? []).map((s) => ({ ...s }));

  const candidates: SectorRsCandidate[] = snapshot?.candidates ?? [];
  const unmappedSectors = snapshot?.unmapped_sectors ?? dayFallback?.unmapped_sectors ?? [];

  if (!anchor && snapshotLoading) {
    return (
      <div className="srs-state-card" role="status">
        <div className="srs-state-badge srs-state-badge--scanning">Analyzing</div>
        <div className="srs-state-title">Evaluating Top-Down Sector RS…</div>
        <div className="srs-state-note">
          Computing 09:45 Nifty anchor, 6 sector RS rankings &amp; 30m/15m S/R levels from Kite.
        </div>
      </div>
    );
  }

  if (!anchor && snapshotError) {
    return (
      <div className="srs-state-card srs-state-card--err" role="alert">
        <div className="srs-state-badge srs-state-badge--err">Unavailable</div>
        <div className="srs-state-title">Could not load session analysis</div>
        <div className="srs-state-note">Check active Kite session connection and retry.</div>
        <button type="button" className="srs-retry-btn" onClick={onRetrySnapshot}>
          Retry Analysis
        </button>
      </div>
    );
  }

  if (!anchor) {
    return (
      <div className="srs-state-card" role="status">
        <div className="srs-state-badge">No data</div>
        <div className="srs-state-title">No session analysis available yet</div>
        <div className="srs-state-note">Connect Zerodha Kite or run a session scan to view Top-Down analysis.</div>
        <button type="button" className="srs-retry-btn" onClick={onRetrySnapshot}>
          Run Evaluation
        </button>
      </div>
    );
  }

  const reg = regimeMeta(anchor.regime);
  const clvPct = clamp((anchor.clv ?? 0.5) * 100, 0, 100);
  const bodyPct = clamp((anchor.body_ratio ?? 0) * 100, 0, 100);
  const clvToneClass =
    anchor.clv >= 0.6 ? 'srs-pos' : anchor.clv <= 0.4 ? 'srs-neg' : 'srs-flat';

  const emptyReason =
    unmappedSectors.length > 0
      ? 'Assign NSE catalog stocks to picked sectors in Settings to score 30m/15m S/R triggers.'
      : anchor.regime === 'NEUTRAL_CHOP' || anchor.regime === 'PRE_30M_CLOSE'
        ? anchor.reason
        : 'Requires Optimal Chase Band (0..0.30R) and Effective R:R >= 1.50; zero chasing enforced.';

  const liveCanOrder = Boolean(snapshot?.market_open && snapshot?.order_eligible);

  return (
    <div className="srs-an-desk" aria-label="Sector RS analysis desk">
      {/* Module 1: Nifty 50 30-Min Opening Range & Candle Anatomy */}
      <section className="srs-an-card srs-an-anchor" aria-label="Nifty 50 30-minute anchor">
        <div className="srs-an-head">
          <div className="srs-an-head-l">
            <span className="srs-an-eyebrow">STAGE 01 · NIFTY 50 · 09:45 ANCHOR</span>
          </div>
          <div className="srs-an-head-r">
            {snapshotLoading && <span className="srs-an-chip">Updating…</span>}
            <span className={`srs-an-regime srs-an-regime--${reg.tone}`}>{reg.label}</span>
          </div>
        </div>

        <div className="srs-an-anchor-grid">
          <div className="srs-an-anchor-info">
            <div className="srs-an-hero-row">
              <span
                className={`srs-an-hero-chg ${
                  anchor.chg_pct > 0 ? 'srs-pos' : anchor.chg_pct < 0 ? 'srs-neg' : 'srs-flat'
                }`}
              >
                {fmtSignedPct(anchor.chg_pct)}
              </span>
              {anchor.close > 0 && (
                <span className="srs-an-hero-px">{fmtNum(anchor.close, 2)}</span>
              )}
            </div>
            <p className="srs-an-reason">{anchor.reason}</p>

            <div className="srs-an-meters">
              <div className="srs-an-meter">
                <div className="srs-an-meter-top">
                  <span>CLV (Close Location)</span>
                  <strong className={clvToneClass}>{fmt(anchor.clv)}</strong>
                </div>
                <div className="srs-an-meter-track" aria-hidden="true">
                  <span className="srs-an-tick" style={{ left: '40%' }} title="Bearish max 0.40" />
                  <span className="srs-an-tick" style={{ left: '60%' }} title="Bullish min 0.60" />
                  <span
                    className={`srs-an-meter-fill srs-an-meter-fill--${reg.tone}`}
                    style={{ width: `${clvPct}%` }}
                  />
                </div>
              </div>

              <div className="srs-an-meter">
                <div className="srs-an-meter-top">
                  <span>Body Strength</span>
                  <strong>{fmt(anchor.body_ratio)}</strong>
                </div>
                <div className="srs-an-meter-track" aria-hidden="true">
                  <span className="srs-an-tick" style={{ left: '45%' }} title="Min body 0.45" />
                  <span
                    className={`srs-an-meter-fill srs-an-meter-fill--${reg.tone}`}
                    style={{ width: `${bodyPct}%` }}
                  />
                </div>
              </div>
            </div>
          </div>

          <div className="srs-an-candle-box">
            <CandleAnatomySvg anchor={anchor} />
          </div>
        </div>
      </section>

      {/* Module 2: Diverging Zero-Baseline Sector RS Matrix */}
      <SectorTornadoMatrix
        sectors={sectors}
        unmappedSectors={unmappedSectors}
        catalogCount={snapshot?.catalog_count}
        mappingSource={snapshot?.mapping_source}
        anchorRegime={anchor.regime}
      />

      {/* Module 3: Consolidated LTP Proximity Runway or Diagnostic Pipeline Gate */}
      <section className="srs-an-card" aria-label="Consolidated setups and proximity gate">
        <div className="srs-an-head">
          <div className="srs-an-head-l">
            <span className="srs-an-eyebrow">STAGE 03 · CONSOLIDATION &amp; PROXIMITY GATE</span>
            <span className="srs-an-subtitle">
              {candidates.length > 0
                ? 'Closest LTP to structural trigger inside Optimal Chase Band wins Rank #1'
                : daySignals.length > 0
                  ? `${daySignals.length} session signal${daySignals.length === 1 ? '' : 's'} recorded (see Signals tab)`
                  : 'Single highest-conviction Pick #1 prevents overtrading correlated stocks'}
            </span>
          </div>
          <div className="srs-an-head-r">
            <span className="srs-an-chip">
              {candidates.length > 0 ? `${candidates.length} setup${candidates.length === 1 ? '' : 's'}` : '0 active'}
            </span>
          </div>
        </div>

        {candidates.length > 0 ? (
          <div className="srs-an-cand-list">
            {candidates.map((c) => {
              const badge = stateBadgeMeta(c);
              const canOrder = liveCanOrder && c.state === 'OPTIMAL_ENTRY';
              return (
                <article
                  key={c.key}
                  className={`srs-an-cand ${c.selected_pick ? 'srs-an-cand--winner' : ''}`}
                >
                  <div className="srs-an-cand-top">
                    <div className="srs-an-cand-id">
                      <span className="srs-an-cand-rank">#{c.consolidated_rank}</span>
                      <strong className="srs-an-cand-sym">{c.tradingsymbol}</strong>
                      <span className="srs-an-cand-sec">{c.sector_label}</span>
                      <span className={`srs-side-pill ${c.direction === 'LONG' ? 'srs-side-pill--buy' : 'srs-side-pill--sell'}`}>
                        {c.direction}
                      </span>
                    </div>
                    <div className="srs-an-cand-actions">
                      <span className={`srs-an-stbadge srs-an-stbadge--${badge.tone}`}>{badge.label}</span>
                      {onOpenChart && (
                        <button
                          type="button"
                          className="srs-chart-btn"
                          onClick={() => onOpenChart(c.key)}
                        >
                          Chart
                        </button>
                      )}
                      {canOrder && (
                        <button
                          type="button"
                          className={`srs-buy-btn ${c.direction === 'SHORT' ? 'srs-buy-btn--sell' : ''}`}
                          onClick={() => onOrderCandidate(c)}
                        >
                          {c.direction === 'LONG' ? 'Buy' : 'Sell'}
                        </button>
                      )}
                    </div>
                  </div>

                  <ProximityRunwayGauge candidate={c} />

                  <div className="srs-an-cand-meta">
                    <span>Setup: {c.setup_type.replaceAll('_', ' ')}</span>
                    <span>Eff R:R {fmt(c.effective_rr)}</span>
                    <span>RS {fmtSignedPct(c.rs_vs_nifty)}</span>
                    <span>30m OR {fmt(c.levels.orl_30)}–{fmt(c.levels.orh_30)}</span>
                    <span>EMA20 {fmt(c.levels.ema20_15)}</span>
                  </div>
                  <div className="srs-an-cand-reason">{c.reason}</div>
                </article>
              );
            })}
          </div>
        ) : (
          <PipelineGateChecklist
            anchor={anchor}
            sectors={sectors}
            unmappedSectors={unmappedSectors}
            candidateCount={candidates.length}
            mappingSource={snapshot?.mapping_source}
            emptyReason={emptyReason}
          />
        )}
      </section>

      {/* Playbook Reference Footer */}
      <footer className="srs-an-playbook" aria-label="Methodology workflow">
        <div className="srs-an-flow" aria-hidden="true">
          <span>1. 09:45 Close</span>
          <span className="srs-an-flow-sep">→</span>
          <span>2. Top-3 RS</span>
          <span className="srs-an-flow-sep">→</span>
          <span>3. Gainers/Losers</span>
          <span className="srs-an-flow-sep">→</span>
          <span>4. 30m/15m S/R</span>
          <span className="srs-an-flow-sep">→</span>
          <span>5. Pick #1 LTP</span>
        </div>
        <div className="srs-an-legal">
          Read-only analysis · Manual order confirmation only · Zero static fallback
        </div>
      </footer>
    </div>
  );
}
