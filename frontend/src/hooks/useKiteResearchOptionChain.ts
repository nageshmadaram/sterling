import {useQuery} from '@tanstack/react-query';
import {api} from '../utils/api';
import type {KiteOptionChain} from './useKiteOptionChain';

/**
 * Separate read-only Extended Sterling API contract.
 * Classic KITE continues to use useKiteOptionChain and /option-chain unchanged.
 * The research endpoint must attest both its exchange and stricter source path.
 */
export type ResearchOptionChain = KiteOptionChain & {
  option_exchange:'NFO'|'BFO';
  research_source_verified:true;
};

export function useKiteResearchOptionChain(symbol:string,enabled:boolean,accountId:string) {
  const underlying=(symbol||'').includes(':')?symbol.split(':').slice(1).join(':'):symbol;
  return useQuery<ResearchOptionChain>({
    queryKey:['kite-research-option-chain',accountId,underlying],
    queryFn:()=>api.get<ResearchOptionChain>(
      '/api/v1/kite/research-option-chain?underlying='+encodeURIComponent(underlying)),
    enabled:enabled&&Boolean(accountId)&&Boolean(underlying),
    retry:false,
    staleTime:30_000,
    refetchOnWindowFocus:false,
    refetchInterval:false,
  });
}
