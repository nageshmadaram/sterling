import { QueryClient } from '@tanstack/react-query';
import { afterEach, expect, it, vi } from 'vitest';
import type { SessionPolicy } from '../../pages/WorkspaceRouter';
import { prepareMediaAccess } from '../../hooks/useProtectedMediaDocument';
import { clearStartupPreparation, prepareVerifiedStartup } from '../startupPreparation';

vi.mock('../../appearance/preferences', () => ({
  startPreferenceSync: vi.fn().mockResolvedValue(undefined),
  stopPreferenceSync: vi.fn(),
}));
vi.mock('../../hooks/useProtectedMediaDocument', () => ({
  prepareMediaAccess: vi.fn().mockResolvedValue(undefined),
}));

const session: SessionPolicy = {
  user_id: 'sample', username: 'sample', role: 'admin', administrator: true, policy_revision: 1,
  features: { kite: true, tv: true, radio: true },
};

afterEach(() => {
  clearStartupPreparation();
  history.replaceState(null, '', '/');
  vi.clearAllMocks();
});

it.each(['/kite', '/hub'])('does not warm media or administration on %s', path => {
  history.replaceState(null, '', path);
  const client = new QueryClient();
  const prefetch = vi.spyOn(client, 'prefetchQuery');
  prepareVerifiedStartup(client, session);
  expect(prefetch).not.toHaveBeenCalled();
  expect(prepareMediaAccess).not.toHaveBeenCalled();
  expect(client.getQueryData(['sterling-session-policy'])).toEqual(session);
  client.clear();
});

it.each(['tv', 'radio'] as const)('warms only the visible requested %s player', kind => {
  history.replaceState(null, '', '/' + kind);
  const client = new QueryClient();
  prepareVerifiedStartup(client, { ...session, visibility: { ...session.features, [kind]: false } });
  expect(prepareMediaAccess).not.toHaveBeenCalled();
  prepareVerifiedStartup(client, session);
  expect(prepareMediaAccess).toHaveBeenCalledExactlyOnceWith(kind);
  client.clear();
});

it('warms administration capabilities and directory when administrator opens /', () => {
  history.replaceState(null, '', '/');
  const client = new QueryClient();
  const prefetch = vi.spyOn(client, 'prefetchQuery').mockResolvedValue(undefined);
  prepareVerifiedStartup(client, session);
  expect(prefetch).toHaveBeenCalledTimes(3);
  expect(prefetch.mock.calls.map(([arg]) => arg.queryKey)).toEqual([
    ['sterling-configuration-capabilities'],
    ['admin-directory'],
    ['admin-access-requests'],
  ]);
  client.clear();
});

it('does not warm administration queries on / for non-administrators', () => {
  history.replaceState(null, '', '/');
  const client = new QueryClient();
  const prefetch = vi.spyOn(client, 'prefetchQuery').mockResolvedValue(undefined);
  prepareVerifiedStartup(client, { ...session, administrator: false });
  expect(prefetch).not.toHaveBeenCalled();
  client.clear();
});
