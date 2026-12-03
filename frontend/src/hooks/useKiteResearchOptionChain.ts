import {useQuery} from '@tanstack/react-query';
import {api} from '../utils/api';
import type {KiteOptionChain,ChainLeg,ChainRow} from './useKiteOptionChain';

/**
 * Separate read-only Extended Sterling API contract.
 * Classic KITE continues to use useKiteOptionChain and /option-chain unchanged.
 * The research endpoint must attest both its exchange and stricter read-only adapter contract.
 */
type ResearchLeg = Omit<ChainLeg,'delta'|'theta'|'vega'|'gamma'> & {
  delta:number|null;theta:number|null;vega:number|null;gamma:number|null;
  volume?:number|null;quote_timestamp_ms?:number|null;bid?:number|null;ask?:number|null;
  lot_size?:number|null;tick_size?:number|null;ohlc?:{open:number;high:number;low:number;close:number}|null;depth?:{buy:{price:number;quantity:number;orders:number}[];sell:{price:number;quantity:number;orders:number}[]}|null;
};
type ResearchRow = Omit<ChainRow,'call'|'put'> & {
  call:ResearchLeg|null;put:ResearchLeg|null;
};
export type ResearchOptionChain = Omit<KiteOptionChain,'chain'> & {
  chain:Record<string,ResearchRow[]>;
  account_id:string;
  option_exchange:'NFO'|'BFO';
  research_adapter_version:1;
  /** Oldest broker-source timestamp among returned option legs. Null if none. */
  oldest_quote_timestamp_ms:number|null;
  spot_quote_timestamp_ms?:number|null;
  spot_price_origin?:'full_quote'|'ltp_without_source_time';
  spot_ohlc?:{open:number;high:number;low:number;close:number}|null;
};

export function useKiteResearchOptionChain(symbol:string,enabled:boolean,accountId:string,monitor=false) {
  const underlying=(symbol||'').includes(':')?symbol.split(':').slice(1).join(':'):symbol;
  return useQuery<ResearchOptionChain>({
    queryKey:['kite-research-option-chain',accountId,underlying],
    queryFn:async()=>{
      const data=await api.get<ResearchOptionChain>(
        '/api/v1/kite/research-option-chain?underlying='+encodeURIComponent(underlying)+'&account_id='+encodeURIComponent(accountId));
      if(data.account_id!==accountId)throw new Error('Research account identity was not confirmed by this backend.');
      return data;
    },
    enabled:enabled&&Boolean(accountId)&&Boolean(underlying),
    retry:false,
    staleTime:30_000,
    refetchOnWindowFocus:false,
    refetchInterval:monitor?30_000:false,
    refetchIntervalInBackground:false,
  });
}
