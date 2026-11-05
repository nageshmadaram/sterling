import { Tabs } from 'expo-router';
import { Glyph } from '../../src/art/Glyph';
import { themeFor,isStellarNativeTheme } from '../../src/styles/theme';
import { useTheme } from '../../src/store/useStore';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

export default function TabsLayout() {
  const currentTheme = useTheme();
  const palette = themeFor(currentTheme);
  const stellar = isStellarNativeTheme(currentTheme);
  const insets = useSafeAreaInsets();
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarStyle: {
          backgroundColor: palette.colors.bgHeader,
          borderTopColor: palette.colors.border,
          borderTopWidth: 1,
          height: stellar ? 76 : 60,
          paddingBottom: stellar ? 14 : 8,
          paddingTop: stellar ? 10 : 8,
          ...(stellar ? {
            borderRadius: 18,
            borderWidth: 1,
            borderColor: palette.colors.border,
            marginLeft: Math.max(12, insets.left),
            marginRight: Math.max(12, insets.right),
            marginBottom: Math.max(8, insets.bottom),
            elevation: 2,
          } : {}),
        },
        tabBarActiveTintColor: palette.colors.textBright,
        tabBarInactiveTintColor: palette.colors.textMuted,
        tabBarLabelStyle: {
          fontSize: 10,
          fontFamily: palette.fonts.sans,
          marginTop: 2,
        },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: 'Markets',
          tabBarIcon: ({ color, size }) => (
            <Glyph name="bars" size={size} color={typeof color === 'string' ? color : palette.colors.textMuted} />
          ),
        }}
      />
      <Tabs.Screen
        name="settings"
        options={{
          title: 'Settings',
          tabBarIcon: ({ color, size }) => (
            <Glyph name="settings" size={size} color={typeof color === 'string' ? color : palette.colors.textMuted} />
          ),
        }}
      />
    </Tabs>
  );
}
