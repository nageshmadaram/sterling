/**
 * Original Sterling-only, read-only options research math.
 * No source, assets, formulas-as-code, or vendor datasets imported from third-party apps.
 */
export type DerivativesExchange = 'NFO' | 'BFO';

export type FutureUnderlying = {
  key: string;
  underlying: string;
  exchange: DerivativesExchange;
  expiry: string;
  contract: string;
};

/** Envelope from the account-bound Extended endpoint. Validate again at cache
 * admission: a query key alone does not attest the payload's account or source.
 * Individual records are still checked separately by futuresUniverse().
 */
export type ResearchFuturesMaster = {
  account_id:string;exchange:DerivativesExchange;
  source:'authenticated_broker_instrument_master';
  listing_scope:'all_rows_in_returned_broker_master';
  count:number;master_rows:number;instruments:unknown[];
};
export function isResearchFuturesMaster(
  value:unknown,exchange:DerivativesExchange,accountId:string,
):value is ResearchFuturesMaster {
  if(!value||typeof value!=='object'||Array.isArray(value)||typeof accountId!=='string'||!accountId.trim())return false;
  const data=value as Record<string,unknown>;
  return data.account_id===accountId&&data.exchange===exchange&&
    data.source==='authenticated_broker_instrument_master'&&
    data.listing_scope==='all_rows_in_returned_broker_master'&&
    Array.isArray(data.instruments)&&typeof data.count==='number'&&
    Number.isSafeInteger(data.count)&&data.count===data.instruments.length&&
    typeof data.master_rows==='number'&&Number.isSafeInteger(data.master_rows)&&
    data.master_rows>0&&data.master_rows>=data.instruments.length;
}

type InstrumentRecord = {
  exchange?: unknown;
  segment?: unknown;
  instrument_type?: unknown;
  name?: unknown;
  expiry?: unknown;
  tradingsymbol?: unknown;
};

const marketDateFormatter = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit',
});

export function indiaMarketDate(now = new Date()): string {
  const fields = marketDateFormatter.formatToParts(now);
  const field = (type: string) => fields.find(item => item.type === type)?.value ?? '';
  return [field('year'), field('month'), field('day')].join('-');
}

/**
 * Use the authenticated broker instrument master instead of maintaining
 * a copyrighted or rapidly ageing list of F&O constituents.
 * A universe is complete relative to the returned broker master only if the
 * dedicated untruncated research endpoint attests scanning every returned
 * master row. It is NOT independently verified exchange-wide membership.
 */
function validDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(value + 'T00:00:00Z');
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0,10) === value;
}

const FUTURE_MONTH_CODES=[
  'JAN','FEB','MAR','APR','MAY','JUN',
  'JUL','AUG','SEP','OCT','NOV','DEC',
] as const;

/** Kite futures instrument-master names can be empty. The contract name is
 * usable only if it carries a verifiable YY-MMM-FUT suffix matching the
 * supplied broker expiry. Never guess a name from an arbitrary ticker.
 */
export function researchFutureUnderlying(
  rawName:unknown,rawContract:unknown,expiry:string,
):string|null {
  const name=String(rawName??'').trim().toUpperCase();
  if(name)return /^[A-Z0-9 .&_/-]{1,50}$/.test(name)?name:null;
  const contract=String(rawContract??'').trim().toUpperCase();
  const match=contract.match(/^([A-Z0-9.&_-]+)(\d{2})(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)FUT$/);
  if(!match||!validDate(expiry))return null;
  const month=FUTURE_MONTH_CODES[Number(expiry.slice(5,7))-1];
  return month===match[3]&&expiry.slice(2,4)===match[2] ?match[1]:null;
}

export function futuresUniverse(
  payloads: Partial<Record<DerivativesExchange, unknown>>,
  today = indiaMarketDate(),
): {items: FutureUnderlying[]; complete: boolean; notes: string[]} {
  const notes: string[] = [];
  const best = new Map<string, FutureUnderlying>();
  let complete = true;
  for (const exchange of ['NFO', 'BFO'] as const) {
    const payload = payloads[exchange] as {instruments?: unknown; count?: unknown;
      exchange?:unknown;source?:unknown;listing_scope?:unknown;master_rows?:unknown} | undefined;
    const rows = Array.isArray(payload?.instruments) ? payload.instruments as InstrumentRecord[] : null;
    if (!rows) {
      complete = false;
      notes.push(exchange + ' instrument listing unavailable');
      continue;
    }
    if (payload?.source !== 'authenticated_broker_instrument_master' ||
        payload?.listing_scope !== 'all_rows_in_returned_broker_master' ||
        payload?.exchange !== exchange) {
      complete = false;
      notes.push(exchange + ' listing lacks a verified untruncated broker-master enumeration contract');
    }
    if (typeof payload?.count !== 'number' || !Number.isSafeInteger(payload.count) ||
        payload.count !== rows.length || typeof payload?.master_rows !== 'number' ||
        !Number.isSafeInteger(payload.master_rows) || payload.master_rows < rows.length ||
        payload.master_rows <= 0) {
      complete = false;
      notes.push(exchange + ' returned broker-master counts are missing or inconsistent');
    }
    let validFutures = 0;
    let invalidFutures = 0;
    for (const row of rows) {
      if (!row || typeof row !== 'object') {invalidFutures++;continue;}
      if (String(row.instrument_type ?? '').toUpperCase() !== 'FUT' ||
          String(row.exchange ?? '').toUpperCase() !== exchange ||
          String(row.segment ?? '').toUpperCase() !== exchange+'-FUT') {
        invalidFutures++;
        continue;
      }
      const contract = String(row.tradingsymbol ?? '').trim().toUpperCase();
      const expiry = String(row.expiry ?? '').slice(0, 10);
      const underlying = researchFutureUnderlying(row.name,contract,expiry);
      if (underlying===null ||
          !/^[A-Z0-9._&-]{2,100}$/.test(contract) ||
          !validDate(expiry)) {invalidFutures++;continue;}
      if (expiry < today) continue;
      validFutures++;
      const key = exchange + ':' + underlying;
      const previous = best.get(key);
      if (!previous || expiry < previous.expiry) {
        best.set(key, {key, exchange, underlying, expiry, contract});
      }
    }
    if (invalidFutures) {
      complete = false;
      notes.push(exchange + ' has '+invalidFutures+' malformed futures records; listing may be incomplete');
    }
    if (validFutures === 0) {
      complete = false;
      notes.push(exchange + ' has no validated active futures in this snapshot');
    }
  }
  return {items: [...best.values()].sort((a, b) =>
    a.underlying.localeCompare(b.underlying) || a.exchange.localeCompare(b.exchange)),
    complete, notes};
}

/** Restrict cached master rows to exchanges explicitly enabled in Kite.
 * A disabled exchange must not reappear from an earlier React Query result.
 * Missing exchange masters keep global completeness false.
 */
export function futuresUniverseForEnabledExchanges(
  payloads:Partial<Record<DerivativesExchange,unknown>>,
  enabled:Readonly<Record<DerivativesExchange,boolean>>,
  today=indiaMarketDate(),
):ReturnType<typeof futuresUniverse> {
  const result=futuresUniverse({
    NFO:enabled.NFO ? payloads.NFO : undefined,
    BFO:enabled.BFO ? payloads.BFO : undefined,
  },today);
  return {...result,notes:result.notes.map(note=>{
    for(const venue of ['NFO','BFO'] as const)if(!enabled[venue]&&note===venue+' instrument listing unavailable')
      return venue+' disabled in Exchange Filters; cached instruments are hidden.';
    return note;
  })};
}

/** A BFO-only future requires BFO-specific chain provenance, not an
 * unlabelled NFO response. This is a read-only research admission guard.
 */
export function isBfoOnlyResearchUnderlying(
  underlying:string,universe:readonly FutureUnderlying[],
):boolean {
  const symbol=underlying.trim().toUpperCase();
  return universe.some(row=>row.exchange==='BFO'&&row.underlying===symbol)
    && !universe.some(row=>row.exchange==='NFO'&&row.underlying===symbol);
}

/** Accept an older, unlabelled NFO chain only for the existing NFO path.
 * BFO must be explicitly attested by the updated canonical backend contract.
 */
export function verifiedOptionChainVenue(expected:'NFO'|'BFO',reported:unknown):boolean {
  return expected==='BFO'
    ? reported==='BFO'
    : reported===undefined||reported==='NFO';
}

/**
 * Derive the expected option venue from Sterling's existing index configuration
 * and the authenticated futures master. SENSEX is already BFO in Sterling's
 * canonical universe.json. Direct entry must be safe before All F&O is loaded.
 *
 * Other unconfigured BFO instruments require the authenticated futures master.
 * Exchange ambiguity still fails closed if the research response disagrees.
 */
export function expectedResearchOptionExchange(
  underlying:string,universe:readonly FutureUnderlying[],
):DerivativesExchange {
  const symbol=underlying.trim().toUpperCase().replace(/^(?:NSE|BSE):/,'');
  if(symbol==='SENSEX')return 'BFO';
  return isBfoOnlyResearchUnderlying(symbol,universe)?'BFO':'NFO';
}

/** Source-time admission: expired option-chain observations are unavailable,
 * regardless of the client cache's staleTime or the time the API responded.
 */
export function freshResearchSourceTime(
  oldestMs:unknown,now=Date.now(),maxAgeMs=5*60_000,
):boolean {
  return typeof oldestMs==='number' && Number.isSafeInteger(oldestMs) &&
    oldestMs>0 && now-oldestMs>=-30_000 && now-oldestMs<=maxAgeMs;
}

export type OiLeg = {oi: number} | null | undefined;
export type OiStrike = {strike: number; call?: OiLeg; put?: OiLeg};
export type OiRow = {strike: number; callOi: number; putOi: number};
export type OiMetrics = {
  rows: OiRow[];
  callOi: number;
  putOi: number;
  pcr: number | null;
  maxPainVisible: number | null;
  callWall: number | null;
  putWall: number | null;
};

function validOi(leg: OiLeg): boolean {
  // Missing option legs are UNKNOWN, not mathematically equivalent to zero OI.
  // Refuse whole-chain ratios, walls and max-pain rather than biasing them.
  return leg != null && Number.isSafeInteger(leg.oi) && leg.oi >= 0;
}

/** Calculations apply ONLY to the returned strikes; not to the full exchange book. */
export function analyzeVisibleChain(input: readonly OiStrike[]): OiMetrics | null {
  if (!Array.isArray(input) || input.length === 0) return null;
  const rows: OiRow[] = [];
  const seen = new Set<number>();
  for (const entry of input) {
    if (!entry || !Number.isFinite(entry.strike) || entry.strike <= 0 ||
        seen.has(entry.strike) || !validOi(entry.call) || !validOi(entry.put)) return null;
    seen.add(entry.strike);
    rows.push({strike: entry.strike, callOi: entry.call?.oi ?? 0, putOi: entry.put?.oi ?? 0});
  }
  rows.sort((a,b) => a.strike - b.strike);
  const callOi = rows.reduce((sum,row) => sum + row.callOi, 0);
  const putOi = rows.reduce((sum,row) => sum + row.putOi, 0);
  if (!Number.isSafeInteger(callOi) || !Number.isSafeInteger(putOi)) return null;
  const total = callOi + putOi;
  if (!Number.isSafeInteger(total)) return null;
  const callWall = callOi ? rows.reduce((a,b) => b.callOi > a.callOi ? b : a).strike : null;
  const putWall = putOi ? rows.reduce((a,b) => b.putOi > a.putOi ? b : a).strike : null;
  let maxPainVisible: number | null = null;
  if (total > 0) {
    let minLoss = Infinity;
    for (const settlement of rows) {
      let loss = 0;
      for (const position of rows) {
        loss += position.callOi * Math.max(settlement.strike - position.strike, 0);
        loss += position.putOi * Math.max(position.strike - settlement.strike, 0);
      }
      if (!Number.isFinite(loss)) return null;
      if (loss < minLoss) {minLoss = loss; maxPainVisible = settlement.strike;}
    }
  }
  return {rows, callOi, putOi, pcr: callOi > 0 ? putOi / callOi : null,
    maxPainVisible, callWall, putWall};
}