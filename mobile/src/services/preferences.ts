/**
 * Mobile preference sync with outbox queue and backend compatibility checks.
 * Mirrors frontend/src/appearance/preferences.ts behavior for mobile.
 *
 * The mobile app previously had no preference sync or version compatibility
 * checking, causing settings to be silently lost when the backend rejected
 * unknown keys. This module provides:
 * - Backend version compatibility checking via /release-compat
 * - Persistent outbox for rejected/pending preferences
 * - Automatic retry with configurable intervals
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import { api } from './api';
import Constants from 'expo-constants';

const BUILD_SHA = Constants.expoConfig?.extra?.buildSha || 'UNKNOWN';
const OUTBOX_KEY = 'sterling.mobile.preferences.outbox';
const URL = '/api/v1/auth/preferences';

type Values = Record<string, string | null>;
type Response = {
  values: Values;
  initialized: boolean;
  rejected?: Record<string, string>;
  initialize_applied?: boolean | null;
};

let pending: Values = {};
let busy = false;
let retryTimer: ReturnType<typeof setInterval> | undefined;
// Back off on repeated 422 rejections to avoid retry storms
let backgroundRetryAfter = 0;

export type ReleaseCompat = {
  backend_sha: string | null;
  frontend_sha: string | null;
  status: 'ok' | 'backend_older' | 'unknown';
};

/**
 * Check if the backend is compatible with this mobile app build.
 * Returns the compatibility status and both SHA identifiers.
 */
export async function checkBackendCompat(): Promise<ReleaseCompat> {
  try {
    return await api.get<ReleaseCompat>(
      `/api/v1/auth/preferences/release-compat?frontend_sha=${encodeURIComponent(BUILD_SHA)}`
    );
  } catch {
    return { backend_sha: null, frontend_sha: BUILD_SHA, status: 'unknown' };
  }
}

/**
 * Load any previously persisted pending preferences from storage.
 * Called on app startup to restore the outbox after a cold start.
 */
export async function loadOutbox(): Promise<void> {
  try {
    const raw = await AsyncStorage.getItem(OUTBOX_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
        pending = parsed as Values;
      }
    }
  } catch {
    /* fresh start — no outbox to restore */
  }
}

async function persistOutbox(): Promise<void> {
  try {
    await AsyncStorage.setItem(OUTBOX_KEY, JSON.stringify(pending));
  } catch {
    /* quota: pending stays in memory and retries */
  }
}

/**
 * Attempt to flush all pending preferences to the backend.
 * Accepted entries are removed from the outbox; rejected entries stay queued.
 * Returns true if the outbox is now empty.
 */
export async function flushPreferences(): Promise<boolean> {
  if (busy || !Object.keys(pending).length) return true;
  if (Date.now() < backgroundRetryAfter) return false;
  const batch = { ...pending };
  busy = true;
  try {
    const result = await api.patch<Response>(URL, { values: batch });
    const rejected = new Set(
      Object.keys(result.rejected || {}).filter(
        (key) => Object.prototype.hasOwnProperty.call(batch, key)
      )
    );
    // Only clear entries the server actually accepted
    for (const [key, value] of Object.entries(batch)) {
      if (!rejected.has(key) && pending[key] === value) delete pending[key];
    }
    if (rejected.size) {
      // Back off on 422 rejections — the backend probably needs an update
      backgroundRetryAfter = Date.now() + 60_000;
    } else {
      backgroundRetryAfter = 0;
    }
    await persistOutbox();
    return !Object.keys(pending).length;
  } catch (error) {
    const status = (error as { status?: number })?.status;
    if (status === 422) {
      backgroundRetryAfter = Date.now() + 60_000;
    }
    await persistOutbox();
    return false;
  } finally {
    busy = false;
  }
}

/**
 * Queue a preference change for sync. Persists immediately to the outbox
 * and attempts an immediate flush.
 */
export async function queuePreference(
  key: string,
  value: string | null
): Promise<void> {
  pending[key] = value;
  await persistOutbox();
  void flushPreferences();
}

/**
 * Start the background retry loop. Call after authentication.
 */
export function startRetryLoop(): void {
  clearInterval(retryTimer);
  retryTimer = setInterval(() => void flushPreferences(), 10_000);
}

/**
 * Stop the background retry loop. Call on sign-out or app background.
 */
export function stopRetryLoop(): void {
  clearInterval(retryTimer);
}

/**
 * Number of preference changes waiting to be synced.
 */
export function pendingCount(): number {
  return Object.keys(pending).length;
}

/**
 * The build SHA embedded in this mobile app at compile time.
 */
export function mobileBuildSha(): string {
  return BUILD_SHA;
}
