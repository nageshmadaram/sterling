import { createContext, useContext, useMemo, useRef, useSyncExternalStore, type ReactNode } from 'react';
import { QueryClientProvider, useQueryClient, type Query, type QueryClient } from '@tanstack/react-query';

/**
 * Section-level refresh without a page reload.
 *
 * A RefreshScope wraps one section (a KITE pane). Everything rendered inside it
 * talks to React Query through a thin view of the app's client that records which
 * queries the section builds. `refresh()` then refetches exactly those queries —
 * PCR refreshes PCR, the watchlist refreshes the watchlist — with no list of query
 * keys to maintain per section. Data, cache and subscriptions stay shared.
 */
export interface Freshness {
  /** Newest successful update among the section's live queries (ms epoch), 0 if none. */
  updatedAt: number;
  fetching: boolean;
  error: boolean;
}

interface Scope {
  id: string;
  refresh: () => Promise<void>;
  subscribe: (listener: () => void) => () => void;
  snapshot: () => Freshness;
}

const ScopeContext = createContext<Scope | null>(null);

const bind = <T extends object>(target: T, prop: PropertyKey) => {
  const value = Reflect.get(target, prop, target);
  return typeof value === 'function' ? value.bind(target) : value;
};

/** A view of `base` whose query cache records the hash of every query built through it. */
export function recordingClient(base: QueryClient, hashes: Set<string>): QueryClient {
  const cache = base.getQueryCache();
  const cacheView = new Proxy(cache, {
    get(target, prop) {
      if (prop === 'build') {
        return (...args: Parameters<typeof cache.build>) => {
          const query = target.build(...args);
          hashes.add(query.queryHash);
          return query;
        };
      }
      return bind(target, prop);
    },
  });
  return new Proxy(base, {
    get(target, prop) {
      if (prop === 'getQueryCache') return () => cacheView;
      return bind(target, prop);
    },
  });
}

const EMPTY: Freshness = { updatedAt: 0, fetching: false, error: false };

export function RefreshScope({ id, children }: { id: string; children: ReactNode }) {
  const base = useQueryClient();
  const hashes = useRef(new Set<string>()).current;
  const client = useMemo(() => recordingClient(base, hashes), [base, hashes]);

  const scope = useMemo<Scope>(() => {
    // Only queries someone in this section still observes count.
    const mine = (query: Query) => hashes.has(query.queryHash) && query.getObserversCount() > 0;
    let last = EMPTY;
    const compute = (): Freshness => {
      let updatedAt = 0, fetching = false, error = false;
      for (const query of base.getQueryCache().getAll()) {
        if (!mine(query)) continue;
        updatedAt = Math.max(updatedAt, query.state.dataUpdatedAt);
        fetching ||= query.state.fetchStatus === 'fetching';
        error ||= query.state.status === 'error';
      }
      if (updatedAt === last.updatedAt && fetching === last.fetching && error === last.error) return last;
      return (last = { updatedAt, fetching, error });
    };
    return {
      id,
      refresh: async () => {
        for (const hash of hashes) if (!base.getQueryCache().get(hash)) hashes.delete(hash);
        await base.refetchQueries({ predicate: mine }, { cancelRefetch: false });
      },
      subscribe: listener => base.getQueryCache().subscribe(() => { compute(); listener(); }),
      snapshot: () => compute(),
    };
  }, [base, hashes, id]);

  return (
    <QueryClientProvider client={client}>
      <ScopeContext.Provider value={scope}>{children}</ScopeContext.Provider>
    </QueryClientProvider>
  );
}

/** Refresh and freshness of the enclosing section. Null outside a RefreshScope. */
export function usePaneRefresh(): (Freshness & { refresh: () => Promise<void> }) | null {
  const scope = useContext(ScopeContext);
  const state = useSyncExternalStore(
    scope ? scope.subscribe : noopSubscribe,
    scope ? scope.snapshot : emptySnapshot,
    emptySnapshot,
  );
  return scope ? { ...state, refresh: scope.refresh } : null;
}

const noopSubscribe = () => () => {};
const emptySnapshot = () => EMPTY;
