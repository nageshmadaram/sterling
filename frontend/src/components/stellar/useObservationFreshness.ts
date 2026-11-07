import {useEffect, useReducer} from 'react';

// Two missed broker/control polls invalidate a current-state claim. Calendar
// sources poll every minute, so their snapshots have a separate allowance.
export const STELLAR_CONTROL_MAX_AGE_MS = 35_000;
export const STELLAR_ACCOUNT_MAX_AGE_MS = 65_000;
export const STELLAR_CALENDAR_MAX_AGE_MS = 185_000;

export function isObservationFresh(updatedAt: number, maxAge: number, now = Date.now()): boolean {
  return Number.isFinite(updatedAt) && updatedAt > 0 && Number.isFinite(maxAge) && maxAge > 0
    && now >= updatedAt && now - updatedAt < maxAge;
}

/** Expire display confidence without polling, mutating or discarding query data. */
export function useObservationFreshness(updatedAt: number, maxAge: number): boolean {
  const [revision, recheck] = useReducer(value => value + 1, 0);
  useEffect(() => {
    const now = Date.now();
    const timer = isObservationFresh(updatedAt, maxAge, now)
      ? window.setTimeout(recheck, Math.min(updatedAt + maxAge - now, 2_147_483_647))
      : undefined;
    // Browsers can suspend timers in background tabs. Recheck before treating
    // an old observation as current when the operator returns to the page.
    window.addEventListener('focus', recheck);
    document.addEventListener('visibilitychange', recheck);
    return () => {
      if (timer !== undefined) window.clearTimeout(timer);
      window.removeEventListener('focus', recheck);
      document.removeEventListener('visibilitychange', recheck);
    };
  }, [updatedAt, maxAge, revision]);
  return isObservationFresh(updatedAt, maxAge);
}
