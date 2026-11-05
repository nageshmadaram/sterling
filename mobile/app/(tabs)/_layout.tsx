import { Tabs } from 'expo-router';
import { Glyph } from '../../src/art/Glyph';
import { themeFor } from '../../src/styles/theme';
import { useTheme } from '../../src/store/useStore';

export default function TabsLayout() {
  const currentTheme = useTheme();
  const palette = themeFor(currentTheme);
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarStyle: {
          backgroundColor: palette.colors.bgHeader,
          borderTopColor: palette.colors.border,
          borderTopWidth: 1,
          height: 60,
          paddingBottom: 8,
          paddingTop: 8,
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
