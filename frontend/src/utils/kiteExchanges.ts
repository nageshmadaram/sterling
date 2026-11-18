export const KITE_EXCHANGES = ['NSE', 'NFO', 'BSE', 'BFO', 'CDS', 'BCD', 'MCX'] as const;

export type KiteExchange = typeof KITE_EXCHANGES[number];

// Core Indian exchanges enabled by default: NSE/BSE equities & indices, plus NFO/BFO derivatives.
export const DEFAULT_KITE_EXCHANGES: KiteExchange[] = ['NSE', 'NFO', 'BSE', 'BFO'];
export const KITE_EXCHANGE_FILTER_KEY = 'sterling:kite:exchange-filter:v1';

const EXCHANGE_SET = new Set<string>(KITE_EXCHANGES);
type StoredRead={known:boolean;raw:string|null};
// Only an explicit, unconfirmed browser write creates a session override.
// Custom injected stores and SSR must not share this browser preference.
let sessionSelection:{values:KiteExchange[];baseline:StoredRead}|null=null;
function browserStorage():Storage|null{
  try{return typeof window==='undefined'?null:window.localStorage;}catch{return null;}
}
function storedRead(storage:Pick<Storage,'getItem'>|null):StoredRead{
  try{return storage?{known:true,raw:storage.getItem(KITE_EXCHANGE_FILTER_KEY)}:{known:false,raw:null};}
  catch{return{known:false,raw:null};}
}
function browserTarget(supplied:object|null|undefined,storage:Storage|null):boolean{
  return typeof window!=='undefined'&&(supplied===undefined||supplied!==null&&supplied===storage);
}

export function normalizeKiteExchanges(value: unknown): KiteExchange[] {
  if (!Array.isArray(value)) return [...DEFAULT_KITE_EXCHANGES];
  const selected = Array.from(new Set(
    value
      .map((item) => String(item || '').toUpperCase())
      .filter((item): item is KiteExchange => EXCHANGE_SET.has(item)),
  ));
  return selected.length ? selected : [...DEFAULT_KITE_EXCHANGES];
}

export function readKiteExchanges(supplied?: Pick<Storage, 'getItem' | 'setItem'> | null): KiteExchange[] {
  const browser=browserStorage(),storage=supplied===undefined?browser:supplied;
  const observed=storedRead(storage);
  if(browserTarget(supplied,browser)&&sessionSelection){
    const saved=observed.known&&observed.raw===JSON.stringify(sessionSelection.values);
    const changed=observed.known&&sessionSelection.baseline.known&&observed.raw!==sessionSelection.baseline.raw;
    if(saved||changed)sessionSelection=null;
    else return [...sessionSelection.values];
  }
  try {
    const raw = observed.raw;
    if (!raw) return [...DEFAULT_KITE_EXCHANGES];
    const normalized = normalizeKiteExchanges(JSON.parse(raw));
    return normalized;
  } catch {
    return [...DEFAULT_KITE_EXCHANGES];
  }
}

export function writeKiteExchanges(
  exchanges: readonly string[],
  supplied?: Pick<Storage, 'setItem'> | null,
): KiteExchange[] {
  const normalized = normalizeKiteExchanges(exchanges);
  const browser=browserStorage(),storage=supplied===undefined?browser:supplied;
  const shared=browserTarget(supplied,browser);
  const before=shared?storedRead(browser):null;
  const serialized=JSON.stringify(normalized);
  try {
    storage?.setItem(KITE_EXCHANGE_FILTER_KEY, serialized);
  } catch {
    // Restricted storage must not break Kite.
  }
  if (shared) {
    const after=storedRead(browser);
    sessionSelection=after.known&&after.raw===serialized?null:
      {values:[...normalized],baseline:after.known?after:before!};
    window.dispatchEvent(new CustomEvent('kite-exchanges-changed', {detail: [...normalized]}));
  }
  return normalized;
}

/** Stable primitive for React subscribers; persistence-only changes also render. */
export function kiteExchangeSnapshot():string{
  const selected=readKiteExchanges();
  return (typeof window!=='undefined'&&sessionSelection?'session:':'storage:')+selected.join(',');
}

/** Native external changes are authoritative only when local storage can be read.
 * Session-storage and unrelated events must not discard an explicit override.
 */
export function observeKiteExchangeStorage(event:StorageEvent):boolean{
  if(event.key!==null&&event.key!==KITE_EXCHANGE_FILTER_KEY)return false;
  const storage=browserStorage();
  if(event.storageArea!==null&&event.storageArea!==storage)return false;
  // A mere synthetic notification is not evidence that an older stored value
  // replaced the explicit choice. Known baselines reconcile in read(); only a
  // genuine external change can resolve an initially unreadable baseline.
  if(sessionSelection&&!sessionSelection.baseline.known&&event.isTrusted&&storedRead(storage).known)
    sessionSelection=null;
  return true;
}

export function exchangeFromSymbol(symbol: unknown): string {
  const raw = String(symbol || '').toUpperCase();
  return raw.includes(':') ? raw.split(':', 1)[0] : '';
}

export function isKiteExchangeEnabled(exchange: unknown, selected = readKiteExchanges()): boolean {
  const normalized = String(exchange || '').toUpperCase();
  if (!normalized) return true;
  return selected.includes(normalized as KiteExchange);
}

function signalExchange(row: any): string {
  const explicit = String(row?.exchange || '').toUpperCase();
  if (explicit) return explicit;
  const prefixed = exchangeFromSymbol(row?.symbol || row?.option_symbol);
  if (prefixed) return prefixed;
  const underlying = String(row?.underlying || '').toUpperCase();
  return underlying === 'SENSEX' || underlying === 'BANKEX' ? 'BFO' : 'NFO';
}

export function filterKitePayload<T>(path: string, payload: T): T {
  if (!payload || typeof payload !== 'object') return payload;
  const selected = readKiteExchanges();
  const value = payload as any;

  if (path.includes('/api/v1/kite/instruments') && Array.isArray(value.instruments)) {
    const instruments = value.instruments.filter((row: any) => isKiteExchangeEnabled(row?.exchange, selected));
    return { ...value, instruments, count: instruments.length } as T;
  }

  if (path.includes('/api/v1/kite/watchlist/sync') && Array.isArray(value.items)) {
    const items = value.items.filter((row: any) => isKiteExchangeEnabled(exchangeFromSymbol(row?.symbol), selected));
    return { ...value, items, count: items.length } as T;
  }

  if (path.includes('/api/v1/kite/engine/signals') && Array.isArray(value.rows)) {
    const rows = value.rows.filter((row: any) => isKiteExchangeEnabled(signalExchange(row), selected));
    return { ...value, rows } as T;
  }

  if (path.includes('/api/v1/kite/engine/open-positions') && Array.isArray(value.positions)) {
    const positions = value.positions.filter((row: any) => isKiteExchangeEnabled(signalExchange(row), selected));
    return { ...value, positions } as T;
  }

  return payload;
}
