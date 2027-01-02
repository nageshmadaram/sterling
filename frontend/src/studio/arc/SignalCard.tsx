import { useId, type ReactNode } from 'react';
import { ENGINE_LABEL, STATUS_LABEL, stamp, type BoardSignal } from '../../components/kite/board/boardTypes';
import { PRICE_ROLE_META, hasDistinctLiveLtp, type PriceRole } from '../../components/kite/board/signalPriceDisplay';
import { fmtPx } from '../../lib/format';
import s from './signalCard.module.css';

function fmtSignedDelta(price: number | null, entry: number | null): { text: string; tone: 'pos' | 'neg' | 'flat' } | null {
  if (typeof price !== 'number' || typeof entry !== 'number' || !Number.isFinite(price) || !Number.isFinite(entry)) {
    return null;
  }
  if (price === 0 && entry === 0) return null;
  const diff = price - entry;
  if (!Number.isFinite(diff)) return null;
  if (diff > 0) return { text: `+${diff.toFixed(2)}`, tone: 'pos' };
  if (diff < 0) return { text: `−${Math.abs(diff).toFixed(2)}`, tone: 'neg' };
  return { text: '0.00', tone: 'flat' };
}

function formatOptionRoot(underlying: string): string {
  const cleaned = underlying.trim();
  if (cleaned === 'NIFTY 50' || cleaned === 'NIFTY50') return 'NIFTY';
  if (cleaned === 'NIFTY BANK') return 'BANKNIFTY';
  if (cleaned === 'NIFTY FIN SERVICE') return 'FINNIFTY';
  if (cleaned === 'NIFTY MID SELECT') return 'MIDCPNIFTY';
  return cleaned;
}

function compactTitle(row: BoardSignal): string {
  const sym = row.instrument.symbol || '';
  if (row.instrument.kind === 'option' && row.instrument.optionType) {
    // Weekly NSE format (e.g. NIFTY2710525300CE, NIFTY26O0825300PE)
    // and monthly NSE format (e.g. NIFTY24DEC24000CE, BANKNIFTY27JAN63000CE).
    const parsed = sym.match(/^([A-Z0-9&_-]+?)(?:\d{2}[A-Z]{3}|\d{2}[1-9OND]\d{2})(\d+(?:\.\d+)?)(CE|PE)$/);
    if (parsed) {
      return `${formatOptionRoot(parsed[1] || row.underlying)} ${parsed[2]} ${parsed[3]}`;
    }
    const strikeMatch = sym.match(/(\d+(?:\.\d+)?)(CE|PE)$/);
    if (strikeMatch) return `${formatOptionRoot(row.underlying)} ${strikeMatch[1]} ${strikeMatch[2]}`;
  }
  return row.underlying;
}

function shortExpiry(expiry: string | null | undefined): string | null {
  if (!expiry) return null;
  const m = expiry.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (!m) return null;
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const mo = Number(m[2]);
  if (mo < 1 || mo > 12) return null;
  return `${Number(m[3])} ${months[mo - 1]}`;
}

function compactSignalTime(row: BoardSignal, nowMs: number): string {
  if (row.timeLabel) return row.timeLabel;
  if (row.atMs == null) return '';
  const d = new Date(row.atMs);
  const n = new Date(nowMs);
  const sameDay = d.getFullYear() === n.getFullYear() && d.getMonth() === n.getMonth() && d.getDate() === n.getDate();
  if (sameDay) {
    return d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false });
  }
  return stamp(row.atMs, nowMs);
}

/**
 * Unified 10/10 compact signal feed row shared by SuperTrend, EMA Trend,
 * Gamma Move, and Snapback — matching Nifty Regime's exact 3-line visual grammar
 * and unambiguous EXIT / EOD / LTP price labeling.
 */
export function SignalCard({
  row,
  expanded,
  onExpand,
  onDetail,
  actions,
  chart,
  nowMs,
}: {
  row: BoardSignal;
  expanded: boolean;
  onExpand: () => void;
  onDetail?: () => void;
  actions?: ReactNode;
  chart?: ReactNode;
  nowMs: number;
}) {
  const body = useId();
  const level = (label: string, value: number | null) => (
    <div>
      <dt>{label}</dt>
      <dd aria-label={value === null ? `${label}: Unavailable` : undefined}>{fmtPx(value)}</dd>
    </div>
  );
  const hasRealisedExit = row.levels.exit !== null && Number.isFinite(row.levels.exit);
  const headlinePrice = hasRealisedExit ? row.levels.exit : row.levels.ltp;
  const priceRole: PriceRole = hasRealisedExit
    ? 'EXIT'
    : row.historical && row.status === 'ended'
      ? 'EOD'
      : 'LTP';
  const roleMeta = PRICE_ROLE_META[priceRole];
  const delta =
    headlinePrice !== null && (hasRealisedExit || headlinePrice > 0)
      ? fmtSignedDelta(headlinePrice, row.levels.entry)
      : null;
  const priceTone = delta ? s[delta.tone] : '';
  const roleClass =
    priceRole === 'EXIT'
      ? delta?.tone === 'pos'
        ? `${s.priceRole} ${s.roleExitWin}`
        : `${s.priceRole} ${s.roleExitLoss}`
      : priceRole === 'EOD'
        ? `${s.priceRole} ${s.roleMuted}`
        : `${s.priceRole} ${s.roleLive}`;
  const showLiveComparison =
    hasRealisedExit &&
    typeof row.levels.ltp === 'number' &&
    row.levels.ltp > 0 &&
    hasDistinctLiveLtp(row.levels.exit, row.levels.ltp);
  const showTrail =
    row.levels.trail !== null &&
    Number.isFinite(row.levels.trail) &&
    (row.levels.stop === null || Math.abs(row.levels.trail - row.levels.stop) >= 0.01);
  const stopHit =
    hasRealisedExit &&
    row.levels.stop !== null &&
    row.direction === 'long' &&
    row.levels.exit! <= row.levels.stop + 0.01;
  const targetHit =
    hasRealisedExit &&
    row.levels.target !== null &&
    row.direction === 'long' &&
    row.levels.exit! >= row.levels.target - 0.01;
  const badgeText = row.instrument.optionType
    ? `BUY ${row.instrument.optionType}`
    : row.direction === 'long'
      ? 'BUY'
      : 'SHORT';
  const badgeTone =
    row.instrument.optionType === 'CE' || (!row.instrument.optionType && row.direction === 'long')
      ? 'ce'
      : 'pe';
  const expLabel = shortExpiry(row.instrument.expiry);

  return (
    <article
      className={`${s.card} ${row.status === 'ended' ? s.ended : ''} ${expanded ? s.open : ''}`}
      aria-label={`${row.underlying} ${STATUS_LABEL[row.status]}`}
    >
      {/* Line 1: Contract / underlying (left) | [EXIT/EOD/LTP] ₹Price (±delta) (right) — matches Nifty Regime */}
      <div className={s.lineTop}>
        <h3 className={s.title}>{compactTitle(row)}</h3>
        <div className={s.priceGroup}>
          <span className={roleClass} title={roleMeta.hint}>
            {roleMeta.label}
          </span>
          <div className={`${s.priceWrap} ${priceTone}`}>
            <strong className={s.price}>
              {headlinePrice !== null ? `₹${fmtPx(headlinePrice)}` : fmtPx(headlinePrice)}
            </strong>
            {delta && (
              <span className={s.delta}>({delta.text})</span>
            )}
          </div>
        </div>
      </div>

      {/* Line 2: BUY CE/PE pill + time + entry (left) | quiet status (right) — matches Nifty Regime */}
      <div className={s.lineMeta}>
        <div className={s.metaLeft}>
          <span className={`${s.sidePill} ${s[badgeTone]}`}>{badgeText}</span>
          <span className={s.time}>{compactSignalTime(row, nowMs)}</span>
          {row.levels.entry !== null && (
            <>
              <span className={s.dot}>·</span>
              <span className={s.entry}>In ₹{fmtPx(row.levels.entry)}</span>
            </>
          )}
        </div>
        <div className={s.actions}>
          <span className={s.status} data-status={row.status}>{STATUS_LABEL[row.status]}</span>
          {onDetail && (
            <button type="button" className={`${s.actionBtn} sb-card-detail`} onClick={onDetail}>
              Detail
            </button>
          )}
          <button
            type="button"
            className={`${s.expandBtn} sb-card-expand`}
            aria-expanded={expanded}
            aria-controls={body}
            onClick={onExpand}
          >
            <span className="st-sr-only">{expanded ? 'Collapse' : 'Expand'} details</span>
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4 6l4 4 4-4" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </button>
        </div>
      </div>

      {/* Line 3: Single crisp line matching Nifty Regime (SL · TSL · TGT · Live · expiry · exit rule) */}
      <div className={s.lineSub}>
        <div className={s.levelsInline}>
          <span className={stopHit ? s.levelHitSl : undefined}>
            SL {row.levels.stop !== null ? `₹${fmtPx(row.levels.stop)}` : '—'}
          </span>
          {showTrail && (
            <>
              <span className={s.dot}>·</span>
              <span>TSL ₹{fmtPx(row.levels.trail)}</span>
            </>
          )}
          <span className={s.dot}>·</span>
          <span className={targetHit ? s.levelHitTgt : undefined}>
            TGT {row.levels.target === null ? '—' : `₹${fmtPx(row.levels.target)}`}
          </span>
          {showLiveComparison && (
            <>
              <span className={s.dot}>·</span>
              <span className={s.liveInline}>Live ₹{fmtPx(row.levels.ltp)}</span>
            </>
          )}
          {expLabel && (
            <>
              <span className={s.dot}>·</span>
              <span className={s.exp}>{expLabel}</span>
            </>
          )}
          {row.exitProgress && (
            <>
              <span className={s.dot}>·</span>
              <span className={s.exitRule}>Exit rule: {row.exitProgress}</span>
            </>
          )}
        </div>
      </div>

      {(row.status === 'error' || row.status === 'watching') && row.reason && (
        <p className={s.note}>{row.reason}</p>
      )}

      {/* Expanded drawer: ALL strategy-specific metadata + chart/order buttons live cleanly here */}
      <div id={body} hidden={!expanded} className={s.drawer}>
        <div className={s.drawerHead}>
          <span>{ENGINE_LABEL[row.engine]}</span>
          {row.mode && <span className={s.tagMuted}>{row.mode}</span>}
          {row.viewOnly && <span className={s.tagMuted}>View only</span>}
          {row.historical && <span className={s.tagMuted}>Recorded</span>}
          {row.quoteAgeS != null && <span className={s.tagMuted}>Quote age {row.quoteAgeS}s</span>}
          {(chart || actions) && <div className={s.inlineTools}>{chart}{actions}</div>}
        </div>
        <dl className={s.kvGrid}>
          <div><dt>Contract</dt><dd>{row.instrument.symbol || '—'}</dd></div>
          <div><dt>Exchange</dt><dd>{row.instrument.exchange || '—'}</dd></div>
          <div><dt>Expiry</dt><dd>{row.instrument.expiry || 'Expiry unavailable'}</dd></div>
          <div><dt>Side</dt><dd>{row.direction === 'long' ? 'Long' : 'Short'}</dd></div>
          {level('Entry', row.levels.entry)}
          {level('Stop', row.levels.stop)}
          {level('Trailing stop', row.levels.trail)}
          {level('Target', row.levels.target)}
          {showLiveComparison && (
            <div><dt>Live LTP</dt><dd>₹{fmtPx(row.levels.ltp)}</dd></div>
          )}
          <div><dt>Quantity</dt><dd>{row.sizing.quantity ?? '—'}</dd></div>
          <div><dt>Source timestamp</dt><dd>{stamp(row.sourceTimestampMs ?? row.atMs, nowMs)}</dd></div>
        </dl>
        {row.levels.exit !== null && (
          <p className={s.drawerNote}>Realised exit: {fmtPx(row.levels.exit)}</p>
        )}
      </div>
    </article>
  );
}
