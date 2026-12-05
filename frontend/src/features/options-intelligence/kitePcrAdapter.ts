import type {ResearchOptionChain} from '../../hooks/useKiteResearchOptionChain';
import type {PcrSourceSnapshot} from './pcrDataContract';

/** The parent must first enforce its account/venue/freshness/entitlement guards. */
export function adaptKitePcr(chain:ResearchOptionChain|undefined,expiry:string):PcrSourceSnapshot|undefined {
  if(!chain||!expiry||!chain.account_id||chain.research_adapter_version!==1||
    !['NFO','BFO'].includes(chain.option_exchange)||
    typeof chain.underlying!=='string'||!chain.underlying.trim()||
    typeof chain.oldest_quote_timestamp_ms!=='number'||!Number.isSafeInteger(chain.oldest_quote_timestamp_ms)||
    chain.oldest_quote_timestamp_ms<=0||!Array.isArray(chain.expiries)||
    !chain.expiries.some(x=>x.date===expiry)||!Array.isArray(chain.chain?.[expiry]))return undefined;
  return {provider:'kite',account:chain.account_id,venue:chain.option_exchange,underlying:chain.underlying,
    expiry,sourceTime:chain.oldest_quote_timestamp_ms,spot:chain.spot,
    spotTime:chain.spot_price_origin==='full_quote'?chain.spot_quote_timestamp_ms:null,
    spotOhlc:chain.spot_price_origin==='full_quote'?chain.spot_ohlc:null,rows:chain.chain[expiry],
    transport:'rest-snapshot',ivOrigin:'calculated'};
}
