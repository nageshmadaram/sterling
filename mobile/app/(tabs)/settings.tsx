import React, { useState, useEffect } from 'react';
import { 
  View, Text, StyleSheet, ScrollView, Switch, 
  TextInput, TouchableOpacity, Alert, ActivityIndicator 
} from 'react-native';
import Header from '../../src/components/Header';
import { ThemePicker } from '../../src/components/ThemePicker';
import { api } from '../../src/services/api';
import { signOutAndRevoke } from '../../src/services/signOut';
import { themeFor,isStellarNativeTheme,type NativeThemePalette } from '../../src/styles/theme';
import { useTheme } from '../../src/store/useStore';


export default function SettingsDashboard() {
  const currentTheme = useTheme();
  const palette = React.useMemo(() => themeFor(currentTheme), [currentTheme]);
  const stellar = isStellarNativeTheme(currentTheme);
  const styles = React.useMemo(() => makeStyles(palette,stellar), [palette,stellar]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  
  // States
  const [killSwitch, setKillSwitch] = useState({ enabled: false, reason: '' });
  const [killKnown, setKillKnown] = useState(false);
  const [lossKnown, setLossKnown] = useState(false);
  const [loadError, setLoadError] = useState('');
  // INR, and stored negative. The USD fields these used to carry went with the
  // crypto surface, along with every route this screen called.
  const [dailyLoss, setDailyLoss] = useState({ enabled: true, soft_warn_inr: 1000, hard_halt_inr: 1500 });
  const [telegram, setTelegram] = useState({ chat_id: '', reachable: false, hint: '' });
  const [systemInfo, setSystemInfo] = useState<any>(null);

  const fetchSettings = async () => {
    try {
      // allSettled, not all. One dead route used to reject the whole batch, so a
      // single 404 left the screen blank -- including the kill switch, which is
      // the control you most need when something else is already broken.
      const [ks, dl, tg] = await Promise.allSettled([
        api.get<any>('/api/v1/kite/trading/kill-switch'),
        api.get<any>('/api/v1/kite/risk/daily-loss'),
        api.get<any>('/api/v1/kite/telegram'),
      ]);

      setKillKnown(ks.status === 'fulfilled' && typeof ks.value.enabled === 'boolean');
      setLossKnown(dl.status === 'fulfilled');
      setLoadError(ks.status === 'rejected' || dl.status === 'rejected' ? 'Trading safety settings could not be verified. Refresh before changing them.' : '');
      if (ks.status === 'fulfilled') {
        setKillSwitch({ enabled: ks.value.enabled, reason: ks.value.reason || '' });
      }
      if (dl.status === 'fulfilled') {
        // Shown as a positive rupee figure; the backend stores a loss.
        setDailyLoss({
          enabled: dl.value.enabled !== false,
          soft_warn_inr: Math.abs(dl.value.soft_warn_inr ?? 1000),
          hard_halt_inr: Math.abs(dl.value.hard_halt_inr ?? 1500),
        });
      }
      if (tg.status === 'fulfilled') {
        // Endpoint returns { targets: [...] } (TargetListResponse)
        const targets = (tg.value as any)?.targets;
        const first = Array.isArray(targets) ? targets[0] : undefined;
        setTelegram({
          chat_id: first?.chat_id || '',
          reachable: first?.reachable || false,
          hint: first?.bot_token_hint || '',
        });
      }
      setSystemInfo(null);
    } catch (e) {
      console.warn('Error loading settings:', e);
    }
  };

  useEffect(() => {
    setLoading(true);
    fetchSettings().finally(() => setLoading(false));
  }, []);

  const handleToggleKill = async () => {
    if (!killKnown || busy) return;
    setBusy(true);
    try {
      const next = !killSwitch.enabled;
      await api.post('/api/v1/kite/trading/kill-switch', {
        enabled: next,
        reason: next ? 'manual mobile operator halt' : ''
      });
      Alert.alert(next ? 'New entries halted' : 'Entry halt removed', 'Existing positions remain managed. Other entry checks still apply.');
      await fetchSettings();
    } catch (e: any) {
      Alert.alert('Error', e.message || 'Failed to update kill switch.');
    } finally {
      setBusy(false);
    }
  };

  const handleSaveDailyLoss = async () => {
    if (!lossKnown || busy) return;
    const soft = Math.abs(Number(dailyLoss.soft_warn_inr));
    const hard = Math.abs(Number(dailyLoss.hard_halt_inr));
    if (!Number.isFinite(soft) || !Number.isFinite(hard) || (dailyLoss.enabled && (hard <= 0 || soft > hard))) {
      Alert.alert('Invalid loss limits', 'Use finite rupee values. The halt limit must be positive and at least the warning limit.');
      return;
    }
    setBusy(true);
    try {
      await api.put('/api/v1/kite/risk/daily-loss', {
        enabled: dailyLoss.enabled,
        // Typed as a positive rupee amount, stored as the loss it describes.
        soft_warn_inr: -Math.abs(Number(dailyLoss.soft_warn_inr)),
        hard_halt_inr: -Math.abs(Number(dailyLoss.hard_halt_inr)),
      });
      Alert.alert('Success', 'Daily loss limits updated successfully.');
      await fetchSettings();
    } catch (e: any) {
      Alert.alert('Error', e.message || 'Failed to save daily loss configurations.');
    } finally {
      setBusy(false);
    }
  };

  // Telegram targets (bots + chat IDs) are managed on the desktop app under
  // Connect > Notifications. The mobile screen shows read-only status only.
  const handleSaveTelegram = () => {
    Alert.alert(
      'Manage on desktop',
      'Telegram alert bots are added and configured from the desktop app under Connect → Notifications.',
    );
  };

  const handleTestTelegram = () => {
    Alert.alert(
      'Manage on desktop',
      'Send a test message from the desktop app under Connect → Notifications.',
    );
  };

  if (loading) {
    return (
      <View style={[styles.container, styles.center]}>
        <ActivityIndicator size="large" color={palette.colors.blue} />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <Header />
      <ScrollView contentContainerStyle={styles.scrollContainer}>
        {stellar && <View style={styles.stellarSettingsIntro}>
          <Text style={styles.stellarSettingsEyebrow}>STERLING / PREFERENCES</Text>
          <Text style={styles.stellarSettingsTitle}>Settings & safeguards</Text>
          <Text style={styles.stellarSettingsDescription}>Manage appearance, connected services and trading safety in one place.</Text>
        </View>}
        <ThemePicker />
        
        {loadError ? <View style={styles.card}><Text accessibilityRole="alert" style={{ color: palette.colors.red }}>{loadError}</Text><TouchableOpacity onPress={fetchSettings}><Text style={{ color: palette.colors.blue, paddingVertical: 12 }}>Refresh safety settings</Text></TouchableOpacity></View> : null}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>BROKER ACCOUNT</Text>
          <Text style={styles.cardSubtitle}>Orders use your connected Kite account. Check account readiness and entry safeguards before trading.</Text>
          <TouchableOpacity disabled={signingOut} onPress={() => {
            if (signingOut) return;
            setSigningOut(true);
            void signOutAndRevoke().then(revoked => {
              if (!revoked) Alert.alert('Signed out locally',
                'Server-wide token revocation could not be confirmed. Revoke other sessions when connected.');
            }).finally(() => setSigningOut(false));
          }}>
            <Text style={{ color: palette.colors.blue, paddingVertical: 12 }}>Sign out</Text>
          </TouchableOpacity>
        </View>

        {/* Global Safety (Kill Switch) */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>GLOBAL SAFETY</Text>
          <View style={styles.card}>
            <View style={styles.switchRow}>
              <View>
                <Text style={styles.cardTitle}>Kill Switch</Text>
                <Text style={styles.cardSubtitle}>
                  {!killKnown ? 'Status unavailable — refresh safety settings' : killSwitch.enabled ? `NEW ENTRIES HALTED: ${killSwitch.reason}` : 'Entry halt is off; other safety checks still apply'}
                </Text>
              </View>
              <Switch
                value={killSwitch.enabled}
                onValueChange={handleToggleKill}
                disabled={busy || !killKnown}
                trackColor={{ false: palette.colors.border, true: palette.colors.red }}
                thumbColor={killSwitch.enabled ? palette.colors.onAccent : palette.colors.textDim}
              />
            </View>
          </View>
        </View>

        {/* Daily Loss Control */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>DAILY LOSS CONFIG</Text>
          <View style={styles.card}>
            <View style={styles.switchRow}>
              <Text style={styles.cardTitle}>Enable Circuit Breaker</Text>
              <Switch
                value={dailyLoss.enabled}
                onValueChange={(val) => setDailyLoss({ ...dailyLoss, enabled: val })}
                trackColor={{ false: palette.colors.border, true: palette.colors.green }}
              />
            </View>

            <View style={styles.inputContainer}>
              <Text style={styles.inputLabel}>SOFT WARN LIMIT (₹)</Text>
              <TextInput
                style={styles.input}
                value={String(dailyLoss.soft_warn_inr)}
                onChangeText={(val) => setDailyLoss({ ...dailyLoss, soft_warn_inr: Number(val) || 0 })}
                keyboardType="numeric"
                placeholderTextColor={palette.colors.textMuted}
              />
            </View>

            <View style={styles.inputContainer}>
              <Text style={styles.inputLabel}>HARD HALT LIMIT (₹)</Text>
              <TextInput
                style={styles.input}
                value={String(dailyLoss.hard_halt_inr)}
                onChangeText={(val) => setDailyLoss({ ...dailyLoss, hard_halt_inr: Number(val) || 0 })}
                keyboardType="numeric"
                placeholderTextColor={palette.colors.textMuted}
              />
            </View>

            <TouchableOpacity style={styles.saveButton} disabled={busy || !lossKnown} onPress={handleSaveDailyLoss}>
              <Text style={styles.saveButtonText}>SAVE LOSS PARAMETERS</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Telegram Notifications */}
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>TELEGRAM NOTIFICATIONS</Text>
          <View style={styles.card}>
            <View style={styles.statusRow}>
              <Text style={styles.cardTitle}>Alert Bot Status</Text>
              <View style={styles.statusBadge}>
                <View style={[styles.dot, { backgroundColor: telegram.reachable ? palette.colors.green : palette.colors.red }]} />
                <Text style={[styles.statusText, { color: telegram.reachable ? palette.colors.green : palette.colors.red }]}>
                  {telegram.reachable ? 'CONNECTED' : 'DISCONNECTED'}
                </Text>
              </View>
            </View>

            {telegram.chat_id ? (
              <View style={styles.inputContainer}>
                <Text style={styles.inputLabel}>
                  CHAT ID{telegram.hint ? `  ·  TOKEN ···${telegram.hint}` : ''}
                </Text>
                <View style={[styles.input, { justifyContent: 'center' }]}>
                  <Text style={{ color: palette.colors.textDim, fontFamily: palette.fonts.mono, fontSize: 13 }}>
                    {telegram.chat_id}
                  </Text>
                </View>
              </View>
            ) : (
              <Text style={[styles.cardSubtitle, { marginTop: 8 }]}>
                No alert bot configured yet. Add one from the desktop app.
              </Text>
            )}

            <Text style={[styles.cardSubtitle, { marginTop: 10, lineHeight: 16 }]}>
              Alert bots are managed from the desktop app under Connect → Notifications.
            </Text>

            <View style={styles.actionsRow}>
              <TouchableOpacity style={[styles.saveButton, { flex: 1, marginRight: 8 }]} onPress={handleSaveTelegram}>
                <Text style={styles.saveButtonText}>MANAGE BOTS ↗</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.testButton, { backgroundColor: palette.colors.bgHeader, borderColor: palette.colors.blue, borderWidth: 1 }]}
                onPress={handleTestTelegram}
              >
                <Text style={[styles.saveButtonText, { color: palette.colors.blue }]}>SEND TEST ↗</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>

        {/* System Info */}
        {systemInfo && (
          <View style={styles.section}>
            <Text style={styles.sectionTitle}>SYSTEM DIAGNOSTICS</Text>
            <View style={styles.card}>
              <View style={styles.diagRow}>
                <Text style={styles.diagLabel}>Version</Text>
                <Text style={styles.diagValue}>{systemInfo.version}</Text>
              </View>
              <View style={styles.diagRow}>
                <Text style={styles.diagLabel}>Environment</Text>
                <Text style={styles.diagValue}>{systemInfo.environment}</Text>
              </View>
              <View style={styles.diagRow}>
                <Text style={styles.diagLabel}>Exchange Adapter</Text>
                <Text style={styles.diagValue}>{systemInfo.exchange_adapter}</Text>
              </View>
              <View style={styles.diagRow}>
                <Text style={styles.diagLabel}>Database File</Text>
                <Text style={styles.diagValue} numberOfLines={1}>{systemInfo.db_path}</Text>
              </View>
            </View>
          </View>
        )}
        
      </ScrollView>
    </View>
  );
}

const makeStyles = (palette: NativeThemePalette, stellar = false) => StyleSheet.create({
  stellarSettingsIntro: {
    borderWidth: 1, borderColor: palette.colors.border, borderRadius: 19,
    padding: 20, backgroundColor: palette.colors.bgHeader, marginBottom: 16, gap: 6,
  },
  stellarSettingsEyebrow: {color:palette.colors.orange,fontSize:10,fontWeight:'800',letterSpacing:1.3},
  stellarSettingsTitle: {color:palette.colors.textBright,fontSize:24,fontWeight:'700',letterSpacing:-0.5},
  stellarSettingsDescription: {color:palette.colors.textDim,fontSize:11,lineHeight:17},
  container: {
    flex: 1,
    backgroundColor: palette.colors.background,
  },
  center: {
    justifyContent: 'center',
    alignItems: 'center',
  },
  scrollContainer: {
    padding: stellar ? 16 : palette.spacing.md,
    paddingBottom: stellar ? 55 : 40,
  },
  section: {
    marginBottom: stellar ? 22 : palette.spacing.lg,
  },
  sectionTitle: {
    color: palette.colors.textMuted,
    fontSize: 10,
    fontWeight: '800',
    letterSpacing: 1,
    marginBottom: palette.spacing.sm,
  },
  modeRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  modeButton: {
    flex: 1,
    height: 44,
    backgroundColor: palette.colors.bgCard,
    borderWidth: 1,
    borderColor: palette.colors.border,
    borderRadius: palette.borderRadius.sm,
    justifyContent: 'center',
    alignItems: 'center',
    marginHorizontal: 4,
  },
  modeButtonText: {
    fontSize: 11,
    fontWeight: '800',
  },
  card: {
    backgroundColor: palette.colors.bgCard,
    borderColor: palette.colors.border,
    borderWidth: 1,
    borderRadius: stellar ? 17 : palette.borderRadius.md,
    padding: stellar ? 18 : palette.spacing.md,
  },
  switchRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  cardTitle: {
    color: palette.colors.textBright,
    fontSize: 13,
    fontWeight: '700',
  },
  cardSubtitle: {
    color: palette.colors.textMuted,
    fontSize: 10,
    marginTop: 2,
  },
  inputContainer: {
    marginTop: palette.spacing.md,
  },
  inputLabel: {
    color: palette.colors.textMuted,
    fontSize: 8,
    fontWeight: '800',
    letterSpacing: 0.5,
    marginBottom: 6,
  },
  input: {
    height: 40,
    backgroundColor: palette.colors.bgHeader,
    borderColor: palette.colors.border,
    borderWidth: 1,
    borderRadius: palette.borderRadius.sm,
    paddingHorizontal: palette.spacing.sm,
    color: palette.colors.textBright,
    fontFamily: palette.fonts.mono,
    fontSize: 13,
  },
  saveButton: {
    height: 38,
    backgroundColor: palette.colors.border,
    borderRadius: palette.borderRadius.sm,
    justifyContent: 'center',
    alignItems: 'center',
    marginTop: palette.spacing.md,
  },
  saveButtonText: {
    color: palette.colors.textBright,
    fontSize: 10,
    fontWeight: '800',
    letterSpacing: 0.5,
  },
  statusRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    borderBottomWidth: 1,
    borderBottomColor: palette.colors.border,
    paddingBottom: palette.spacing.sm,
    marginBottom: palette.spacing.xs,
  },
  statusBadge: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  dot: {
    width: 6,
    height: 6,
    borderRadius: 3,
    marginRight: 6,
  },
  statusText: {
    fontSize: 10,
    fontWeight: '800',
  },
  actionsRow: {
    flexDirection: 'row',
    marginTop: palette.spacing.xs,
  },
  testButton: {
    height: 38,
    borderRadius: palette.borderRadius.sm,
    justifyContent: 'center',
    alignItems: 'center',
    marginTop: palette.spacing.md,
    paddingHorizontal: 16,
  },
  diagRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 6,
    borderBottomWidth: 1,
    borderBottomColor: palette.colors.border,
  },
  diagLabel: {
    color: palette.colors.textMuted,
    fontSize: 11,
  },
  diagValue: {
    color: palette.colors.textDim,
    fontSize: 11,
    fontFamily: palette.fonts.mono,
  },
});
