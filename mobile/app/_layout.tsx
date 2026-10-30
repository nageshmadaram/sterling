import LoginGate from '../src/components/LoginGate';
import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { useTheme } from '../src/store/useStore';
import { themeFor } from '../src/styles/theme';

export default function RootLayout() {
  const currentTheme = useTheme();
  const palette = themeFor(currentTheme);

  return (
    <>
      <StatusBar style={currentTheme === 'light' ? 'dark' : 'light'} />
      <LoginGate>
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
