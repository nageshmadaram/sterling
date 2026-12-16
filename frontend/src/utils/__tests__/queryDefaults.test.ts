import { expect, it } from 'vitest';
import { appQueryDefaults } from '../queryDefaults';

it('avoids unconditional reconnect refetches while keeping trading resync explicit', () => {
  expect(appQueryDefaults.queries?.staleTime).toBe(30_000);
  expect(appQueryDefaults.queries?.refetchOnReconnect).toBe(true);
  expect(appQueryDefaults.queries?.refetchOnWindowFocus).toBe(false);
});
