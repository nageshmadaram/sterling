import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { PRICE_ROLE_META, type PriceRole } from '../../components/kite/board/signalPriceDisplay';
import { pcrPrice } from './PcrCompactSignalCard';
import { PcrLiveLevels, useObservedLevels } from './PcrLiveLevels';

type Asset = 'index' | 'stock';
type Signal = {
  id: number;
  underlying: string;
  symbol: string;
  side: 'call' | 'put';
  strike: number;
  expiry: string;
  exchange: 'NFO' | 'BFO';
  signal_ms: number;
  entry_reference: number;
  max_entry: number;
  stop_reference?: number | null;
  target_reference?: number | null;
  hit?: 'sl' | 'target' | null;
  hit_ms?: number | null;
};
type Group = { rows: Signal[]; total: number; page: number };
type History = Record<Asset, Group> & {
  account_id: string;
  day: string;
  previous_day?: string;
  provider: 'kite';
  page_size: number;
  qualified: false;
  live_entry_authorized: false;
};

const dateIST = (ms: number) => new Date(ms + 19800000).toISOString().slice(0, 10);
const groups = ['index', 'stock'] as const;
const positive = (n: number) => Number.isFinite(n) && n > 0;
const SHORT_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const shortExpiry = (iso: string) => {
  const [, m, d] = iso.split('-').map(Number);
  return Number.isFinite(m) && Number.isFinite(d) ? `${d} ${SHORT_MONTHS[m - 1]}` : iso;
};

function dedupeSignals(rows: Signal[]): Signal[] {
  const seen = new Set<string>();
  const out: Signal[] = [];
  for (const r of rows) {
    const key = `${r.symbol}|${Math.floor(r.signal_ms / 1000)}|${r.entry_reference.toFixed(2)}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(r);
  }
  return out;
}

function verified(x: History, account: string, day: string, pages: Record<Asset, number>) {
  if (
    !x ||
    x.account_id !== account ||
    x.day !== day ||
    x.provider !== 'kite' ||
    x.qualified !== false ||
    x.live_entry_authorized !== false ||
    x.page_size !== 40
  ) {
    return false;
  }
  return groups.every((asset) => {
    const g = x[asset];
    return (
      g &&
      g.page === pages[asset] &&
      Number.isSafeInteger(g.total) &&
      g.total >= 0 &&
      Array.isArray(g.rows) &&
      g.rows.length === Math.min(x.page_size, Math.max(0, g.total - g.page * x.page_size)) &&
      g.rows.every(
        (r) =>
          r &&
          Number.isSafeInteger(r.id) &&
          r.id > 0 &&
          typeof r.underlying === 'string' &&
          r.underlying &&
          typeof r.symbol === 'string' &&
          r.symbol &&
          ['NFO', 'BFO'].includes(r.exchange) &&
          ['call', 'put'].includes(r.side) &&
          /^\d{4}-\d\d-\d\d$/.test(r.expiry) &&
          Number.isSafeInteger(r.signal_ms) &&
          dateIST(r.signal_ms) === day &&
          positive(r.strike) &&
          positive(r.entry_reference) &&
          positive(r.max_entry) &&
          r.entry_reference <= r.max_entry,
      )
    );
  });
}

export function PcrBoardHistory({ account, now, open }: { account: string; now: number; open: boolean }) {
  const today = dateIST(now);
  const [selected, setSelected] = useState('');
  const [search, setSearch] = useState('');
  return (
    <HistoryDay
      key={JSON.stringify([account, selected || today])}
      {...{ account, today, open, search, setSearch, selected, setSelected }}
      depth={0}
    />
  );
}

type DayProps = {
  account: string;
  today: string;
  open: boolean;
  search: string;
  setSearch: (s: string) => void;
  selected: string;
  setSelected: (s: string) => void;
  depth: number;
};

function HistoryDay(props: DayProps) {
  const { account, today, open, search, setSearch, selected, setSelected, depth } = props;
  const [more, setMore] = useState(false);
  const [pages, setPages] = useState({ index: 0, stock: 0 });
  const day = selected || today;
  const symbol = search.trim().toUpperCase();
  const result = useQuery({
    queryKey: ['pcr-board-history', account, day, symbol, pages.index, pages.stock, open],
    queryFn: async () => {
      const query = new URLSearchParams({
        account_id: account,
        day,
        symbol,
        index_page: String(pages.index),
        stock_page: String(pages.stock),
      });
      const x = await api.get<History>('/api/v1/kite/research-workspace/pcr/board-history?' + query);
      if (!verified(x, account, day, pages)) throw Error('Unverified saved signals');
      return x;
    },
    retry: false,
    gcTime: 0,
    staleTime: 20_000,
    refetchIntervalInBackground: false,
    refetchInterval: open && day === today && !pages.index && !pages.stock ? 45_000 : false,
  });
  const data = result.isError ? undefined : result.data;
  const symbols =
    open && day === today && data
      ? [...new Set(groups.flatMap((g) => data[g].rows.flatMap((r) => r.symbol.split(' + ').map((s) => `${r.exchange}:${s}`))))]
      : [];
  const prior = data?.previous_day;
  const older = prior && /^\d{4}-\d{2}-\d{2}$/.test(prior) && prior < day ? prior : null;
  function reset() {
    setPages({ index: 0, stock: 0 });
  }

  return (
    <>
      <section className="pcr-market pcr-day" aria-label={depth ? day : 'Extended PCR signal history'}>
        <header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
          <strong style={{ fontSize: 13 }}>{day === today ? 'Today' : day} · Research</strong>
          <button type="button" disabled={result.isFetching} onClick={() => void result.refetch()} style={{ borderRadius: 999, padding: '0 12px', minHeight: 30 }}>
            Refresh
          </button>
        </header>
        {!depth && (
          <div className="pcr-day-filters">
            <input
              aria-label="Signal date in India"
              type="date"
              max={today}
              value={day}
              onChange={(e) => {
                setSelected(e.target.value === today ? '' : e.target.value);
                reset();
              }}
            />
            <input
              aria-label="Search saved signals"
              type="search"
              maxLength={64}
              placeholder="Search symbol"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                reset();
              }}
            />
          </div>
        )}
        {result.isError ? <p role="alert">Unable to load saved signals. Try Refresh.</p> : null}
        {!data ? (
          result.isError ? null : <p style={{ fontSize: 12, opacity: 0.7 }}>Loading saved signals…</p>
        ) : (
          <PcrLiveLevels symbols={symbols}>
            <div className="pcr-market-columns">
              {!data.index.total && !data.stock.total && <p>{symbol ? 'No matching signals.' : 'No signals saved for this date.'}</p>}
              {groups.map((asset) => {
                const group = data[asset];
                const title = asset === 'index' ? 'Indices' : 'Stocks';
                const offset = group.page * data.page_size;
                const uniqueRows = dedupeSignals(group.rows);
                const uniqueCount = uniqueRows.length;
                if (!uniqueCount && !group.total) return null;
                return (
                  <section
                    key={asset}
                    aria-label={'Saved ' + title.toLowerCase()}
                    className="pcr-history-group"
                  >
                    <h3 style={{ fontSize: 12.5, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                      <span>{title}</span>
                      <small style={{ fontSize: 11, opacity: 0.65 }}>{uniqueCount} saved</small>
                    </h3>
                    {!uniqueRows.length && (
                      <p style={{ margin: '2px 0', fontSize: 11.5, opacity: 0.68 }}>
                        {symbol ? 'No matching signals.' : 'No signals saved for this date.'}
                      </p>
                    )}
                    <div style={{ display: 'flex', flexDirection: 'column' }}>
                      {uniqueRows.map((r, idx) => (
                        <BoardHistoryRow key={r.id} row={r} isFirst={idx === 0} />
                      ))}
                    </div>
                    {group.total > data.page_size && (
                      <header>
                        <button type="button" disabled={!group.page} onClick={() => setPages({ ...pages, [asset]: group.page - 1 })}>Newer</button>
                        <small>{offset + 1}–{offset + group.rows.length} of {group.total}</small>
                        <button type="button" disabled={offset + group.rows.length >= group.total} onClick={() => setPages({ ...pages, [asset]: group.page + 1 })}>Older</button>
                      </header>
                    )}
                  </section>
                );
              })}
            </div>
          </PcrLiveLevels>
        )}
      </section>
      {older && (depth < 2 || more ? (
        <HistoryDay {...props} key={older} selected={older} depth={depth + 1} />
      ) : (
        <button type="button" onClick={() => setMore(true)} style={{ borderRadius: 999, alignSelf: 'center' }}>
          Show older signals
        </button>
      ))}
    </>
  );
}

function BoardHistoryRow({ row: r, isFirst }: { row: Signal; isFirst: boolean }) {
  const levels =
    r.stop_reference && r.target_reference
      ? { stop_reference: r.stop_reference, target_reference: r.target_reference }
      : null;
  const live = useObservedLevels(r.exchange, r.symbol, r.signal_ms, levels);
  const hit = r.hit ?? null;
  const isCall = r.side === 'call';
  const sideText = isCall ? 'CE' : 'PE';
  const hasLivePrice = typeof live.price === 'number' && Number.isFinite(live.price) && live.price > 0;
  const hitPrice =
    hit === 'sl' ? r.stop_reference : hit === 'target' ? r.target_reference : null;
  const headlineRole: PriceRole = hasLivePrice
    ? 'LTP'
    : hitPrice
      ? 'EXIT'
      : 'ENTRY';
  const headlinePrice = hasLivePrice
    ? live.price!
    : hitPrice
      ? hitPrice
      : r.entry_reference;
  const roleMeta = PRICE_ROLE_META[headlineRole];
  const roleColor =
    headlineRole === 'EXIT'
      ? hit === 'target'
        ? 'var(--k-green, #15803d)'
        : 'var(--k-red, #b91c1c)'
      : 'var(--k-dim, #64748b)';
  const roleBg =
    headlineRole === 'EXIT'
      ? hit === 'target'
        ? 'rgba(21,128,61,0.1)'
        : 'rgba(185,28,28,0.1)'
      : headlineRole === 'LTP'
        ? 'transparent'
        : 'rgba(100,116,139,0.12)';
  const statusText =
    hit === 'sl'
      ? `STOPPED${r.stop_reference ? ` ₹${pcrPrice(r.stop_reference)}` : ''}`
      : hit === 'target'
        ? `TARGET${r.target_reference ? ` ₹${pcrPrice(r.target_reference)}` : ''}`
        : 'SAVED';
  const statusColor = hit === 'sl' ? 'var(--k-red, #b91c1c)' : hit === 'target' ? 'var(--k-green, #15803d)' : undefined;
  const showSl = hit !== 'sl' && typeof r.stop_reference === 'number' && r.stop_reference > 0;
  const showTgt = hit !== 'target' && typeof r.target_reference === 'number' && r.target_reference > 0;

  return (
    <details
      style={{
        borderTop: isFirst ? 0 : '1px solid var(--k-border, rgba(15,23,42,0.08))',
        padding: '8px 0',
      }}
    >
      <summary data-pull-surface="true" style={{ cursor: 'pointer', listStyle: 'none', display: 'flex', flexDirection: 'column', gap: 4 }}>
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 8 }}>
          <strong style={{ fontSize: 13, letterSpacing: '-0.015em' }}>
            {r.underlying} {r.strike} {sideText}
          </strong>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, whiteSpace: 'nowrap' }}>
            <span
              style={{
                fontSize: 8.5,
                fontWeight: 700,
                letterSpacing: '0.045em',
                textTransform: 'uppercase',
                padding: headlineRole === 'LTP' ? 0 : '2px 4px',
                borderRadius: 3,
                lineHeight: 1,
                color: roleColor,
                background: roleBg,
              }}
              title={roleMeta.hint}
            >
              {roleMeta.label}
            </span>
            <strong style={{ fontSize: 12.5, fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>
              ₹{pcrPrice(headlinePrice)}
            </strong>
          </span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, fontSize: 10.5, color: 'var(--k-dim, #64748b)' }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, whiteSpace: 'nowrap', overflow: 'hidden' }}>
            <span
              style={{
                padding: '1px 5px',
                borderRadius: 4,
                fontSize: 9,
                fontWeight: 700,
                color: isCall ? '#15803d' : '#3730a3',
                background: isCall ? 'rgba(21,128,61,0.12)' : 'rgba(67,56,202,0.1)',
                flexShrink: 0,
              }}
            >
              {sideText}
            </span>
            <time dateTime={new Date(r.signal_ms).toISOString()}>
              {new Date(r.signal_ms).toLocaleTimeString('en-GB', { timeZone: 'Asia/Kolkata' })}
            </time>
            <span>·</span>
            <span>In ₹{pcrPrice(r.entry_reference)}</span>
          </span>
          <span
            style={{
              fontSize: 9.5,
              fontWeight: 700,
              opacity: hit ? 1 : 0.72,
              color: statusColor,
              fontVariantNumeric: 'tabular-nums',
              textTransform: 'uppercase',
              whiteSpace: 'nowrap',
              flexShrink: 0,
            }}
          >
            {statusText}
          </span>
        </div>
        {(showSl || showTgt) && (
          <div style={{ fontSize: 10.5, color: 'var(--k-dim, #94a3b8)', fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>
            {showSl && <span>SL ₹{pcrPrice(r.stop_reference)}</span>}
            {showSl && showTgt && <span> · </span>}
            {showTgt && <span>TGT ₹{pcrPrice(r.target_reference)}</span>}
          </div>
        )}
      </summary>
      <p style={{ margin: '6px 0 0', paddingTop: 6, borderTop: '1px dashed var(--k-border, rgba(15,23,42,0.1))', fontSize: 11, opacity: 0.78 }}>
        {r.symbol} · {shortExpiry(r.expiry)} · {r.exchange} · Max entry ₹{pcrPrice(r.max_entry)} · Research only
      </p>
    </details>
  );
}
