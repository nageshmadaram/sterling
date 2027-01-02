import { useContext } from 'react';
import { QueryClient, QueryClientContext, useQuery } from '@tanstack/react-query';
import { api } from '../utils/api';
import { useIsSimulation } from '../store/useViewStore';

export type ArchivedToolId = 'astro' | 'backtest' | 'data';

export interface ArchivedToolItem {
  id: ArchivedToolId;
  name: string;
  description: string;
  enabled: boolean;
}

export interface ArchivedToolsResponse {
  tools: ArchivedToolItem[];
}

export const ARCHIVED_TOOL_IDS: readonly ArchivedToolId[] = ['astro', 'backtest', 'data'];
export const ARCHIVED_TOOLS_QUERY_KEY = ['archived-tools'] as const;
export const ARCHIVED_TOOLS_ENDPOINT = '/api/v1/config/archived-tools';

export function isArchivedToolId(id: string): id is ArchivedToolId {
  return (ARCHIVED_TOOL_IDS as readonly string[]).includes(id);
}

const EMPTY_ENABLED = new Set<string>();
const FALLBACK_CLIENT = new QueryClient({ defaultOptions: { queries: { enabled: false, retry: false } } });

/**
 * Shared opt-in state for archived platform tools (Astrology, Backtest, Data).
 * Fail-closed: tools stay archived (hidden) by default until explicitly enabled
 * in Settings -> Archived. Safely returns default-archived state if rendered
 * outside a QueryClientProvider.
 */
export function useArchivedTools() {
  const queryClient = useContext(QueryClientContext);
  const sim = useIsSimulation();
  const query = useQuery<ArchivedToolsResponse>(
    {
      queryKey: ARCHIVED_TOOLS_QUERY_KEY,
      enabled: Boolean(queryClient) && !sim,
      staleTime: 60_000,
      retry: false,
      queryFn: () => api.get<ArchivedToolsResponse>(ARCHIVED_TOOLS_ENDPOINT),
    },
    queryClient ?? FALLBACK_CLIENT,
  );

  const enabledSet = query.data?.tools
    ? new Set<string>(query.data.tools.filter((t) => t.enabled).map((t) => t.id))
    : EMPTY_ENABLED;

  const isToolVisible = (id: string): boolean => {
    if (!isArchivedToolId(id)) return true;
    return enabledSet.has(id);
  };

  return {
    tools: query.data?.tools ?? [],
    enabledSet,
    isToolVisible,
    isLoading: Boolean(queryClient) && query.isLoading,
    isError: Boolean(queryClient) && query.isError,
    refetch: query.refetch,
  };
}
