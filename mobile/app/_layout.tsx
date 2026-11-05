import { useEffect } from 'react';
import LoginGate from '../src/components/LoginGate';
import { BackendSkewNotice } from '../src/components/BackendSkewNotice';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useStore, useTheme } from '../src/store/useStore';
import { loadNativeTheme, restoreNativeThemeIfUntouched, watchNativeThemeSelections } from '../src/services/themePreference';
import { themeFor } from '../src/styles/theme';

export default function RootLayout() {
  const currentTheme = useTheme();
  useEffect(() => {
    let active = true;
    // Subscribe before hydration: selections from every control (including
    // toggleTheme) must persist, not just ThemePicker presses.
    const stopWatching = watchNativeThemeSelections();
    const initialRevision = useStore.getState().themeRevision;
    void loadNativeTheme().then(saved => {
      // Do not override a deliberate selection made during asynchronous hydration.
      if (active) restoreNativeThemeIfUntouched(saved, initialRevision);
    });
    return () => { active = false; stopWatching(); };
  }, []);
  const palette = themeFor(currentTheme);
  const isLoggedIn = !!useStore(s => s.authToken);

  return (
    <>
      <StatusBar style={currentTheme === 'light' || currentTheme === 'stellar' ? 'dark' : 'light'} />
      <LoginGate>
      {/* Show skew notice after login, above the navigation stack */}
      {isLoggedIn && <BackendSkewNotice />}
      <Stack
        screenOptions={{
          headerShown: false,
          contentStyle: { backgroundColor: palette.colors.background },
        }}
      >
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
      </Stack>
      </LoginGate>
    </>
  );
}
