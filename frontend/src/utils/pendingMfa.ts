import type {SterlingChallenge} from './auth';

export const PENDING_MFA_KEY = 'sterling.auth.pending-mfa.v1';
const MAX_AGE_MS = 10 * 60 * 1000; // Existing server challenge lifetime; never renewed by reload.
export type PendingMfa = SterlingChallenge & {expires_at: number; remember?: boolean};

export function clearPendingMfa(): void {
  try { sessionStorage.removeItem(PENDING_MFA_KEY); } catch { /* Restricted storage must not block login. */ }
}

export function readPendingMfa(): PendingMfa | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(PENDING_MFA_KEY) || 'null');
    if (value && value.requires_totp === true && typeof value.setup_required === 'boolean' &&
        typeof value.challenge_token === 'string' && value.challenge_token.length > 0 && value.challenge_token.length <= 8192 &&
        Number.isFinite(value.expires_at) && value.expires_at > Date.now() && value.expires_at <= Date.now() + MAX_AGE_MS &&
        (value.remember === undefined || typeof value.remember === 'boolean')) {
      return {requires_totp: true, setup_required: value.setup_required, challenge_token: value.challenge_token,
        expires_at: value.expires_at, ...(value.remember === undefined ? {} : {remember: value.remember})};
    }
  } catch { /* Corrupt or unavailable storage is not an authentication decision. */ }
  clearPendingMfa();
  return null;
}

/** Same-tab continuation only. No password, OTP, enrollment secret or recovery codes. */
export function savePendingMfa(challenge: SterlingChallenge): void {
  try {
    const previous = readPendingMfa();
    let expires = Date.now() + MAX_AGE_MS;
    // Decoded expiry only limits UI continuation; the server still validates the signed challenge.
    try {
      const payload = challenge.challenge_token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
      const exp = JSON.parse(atob(payload)).exp;
      if (Number.isFinite(exp)) expires = Math.min(expires, exp * 1000);
    } catch { /* Opaque challenge remains bounded by the local ten-minute cap. */ }
    if (previous?.challenge_token === challenge.challenge_token) expires = Math.min(expires, previous.expires_at);
    sessionStorage.setItem(PENDING_MFA_KEY, JSON.stringify({requires_totp: true,
      challenge_token: challenge.challenge_token, setup_required: challenge.setup_required, expires_at: expires,
      ...(previous?.challenge_token === challenge.challenge_token && previous.remember !== undefined ? {remember: previous.remember} : {})}));
  } catch { /* The current in-memory verification flow remains available. */ }
}

export function isInvalidMfaChallenge(error: unknown): boolean {
  return error instanceof Error && /invalid or expired authentication challenge|enrollment state changed|already enrolled/i.test(error.message);
}
