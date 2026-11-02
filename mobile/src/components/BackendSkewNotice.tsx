/**
 * Warns mobile users when the backend is older than the app build.
 * Mirrors frontend/src/components/BackendSkewNotice.tsx behavior.
 *
 * When the backend is older, new preference keys are rejected (HTTP 422)
 * and queued on the device. This banner informs the user and provides
 * a manual retry button to check if the backend has been updated.
 */
import { useEffect, useState, useCallback } from 'react';
import { View, Text, TouchableOpacity, StyleSheet } from 'react-native';
import {
  checkBackendCompat,
  flushPreferences,
  pendingCount,
  type ReleaseCompat,
} from '../services/preferences';

export function BackendSkewNotice() {
  const [compat, setCompat] = useState<ReleaseCompat | null>(null);
  const [checking, setChecking] = useState(false);
  const [dismissed, setDismissed] = useState('');

  useEffect(() => {
    checkBackendCompat().then(setCompat);
    const interval = setInterval(
      () => checkBackendCompat().then(setCompat),
      120_000
    );
    return () => clearInterval(interval);
  }, []);

  const checkAgain = useCallback(async () => {
    if (checking) return;
    setChecking(true);
    try {
      const fresh = await checkBackendCompat();
      setCompat(fresh);
      if (fresh.status === 'ok') await flushPreferences();
    } catch {
      /* retry stays queued */
    } finally {
      setChecking(false);
    }
  }, [checking]);

  if (!compat || compat.status === 'ok') return null;

  const mismatchKey = `${compat.frontend_sha}:${compat.backend_sha}`;
  if (dismissed === mismatchKey) return null;

  const backend = (compat.backend_sha || 'unknown').slice(0, 8);
  const queued = pendingCount();

  return (
    <View style={styles.container}>
      <View style={styles.content}>
        <Text style={styles.text}>
          {compat.status === 'backend_older'
            ? `Backend (${backend}) is older than this app.${queued ? ` ${queued} setting(s) queued.` : ''}`
            : `Backend compatibility unverified.${queued ? ` ${queued} setting(s) queued.` : ''}`}
        </Text>
        <View style={styles.actions}>
          <TouchableOpacity
            style={[styles.button, checking && styles.buttonDisabled]}
            disabled={checking}
            onPress={checkAgain}
            accessibilityLabel="Check backend compatibility and retry settings"
            accessibilityRole="button"
          >
            <Text style={styles.buttonText}>
              {checking ? 'Checking…' : 'Check again'}
            </Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.dismissButton}
            onPress={() => setDismissed(mismatchKey)}
            accessibilityLabel="Dismiss backend version notice"
            accessibilityRole="button"
          >
            <Text style={styles.dismissText}>×</Text>
          </TouchableOpacity>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    backgroundColor: '#FFF3E0',
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#FFB74D',
  },
  content: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 10,
  },
  text: {
    flex: 1,
    fontSize: 13,
    color: '#E65100',
    lineHeight: 18,
  },
  actions: {
    flexDirection: 'row',
    alignItems: 'center',
    marginLeft: 8,
  },
  button: {
    backgroundColor: '#FF9800',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 4,
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  buttonText: {
    color: '#FFF',
    fontSize: 12,
    fontWeight: '600',
  },
  dismissButton: {
    marginLeft: 8,
    padding: 4,
  },
  dismissText: {
    color: '#BF360C',
    fontSize: 18,
    fontWeight: '700',
  },
});
