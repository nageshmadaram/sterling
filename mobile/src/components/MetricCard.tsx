import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { themeFor,isStellarNativeTheme,type NativeThemePalette } from '../styles/theme';
import { useTheme } from '../store/useStore';

interface MetricCardProps {
  label: string;
  value: string | number;
  subValue?: string | number;
  type?: 'neutral' | 'green' | 'red' | 'amber';
}

export default function MetricCard({ label, value, subValue, type = 'neutral' }: MetricCardProps) {
  const currentTheme = useTheme();
  const palette = React.useMemo(() => themeFor(currentTheme), [currentTheme]);
  const stellar = isStellarNativeTheme(currentTheme);
  const styles = React.useMemo(() => makeStyles(palette,stellar), [palette,stellar]);
  const getValueColor = () => {
    switch (type) {
      case 'green':
        return palette.colors.green;
      case 'red':
        return palette.colors.red;
      case 'amber':
        return palette.colors.amber;
      default:
        return palette.colors.textBright;
    }
  };

  return (
    <View style={styles.card}>
      <Text style={styles.label}>{label.toUpperCase()}</Text>
      <Text style={[styles.value, { color: getValueColor() }]}>{value}</Text>
      {subValue !== undefined && (
        <Text style={styles.subValue}>{subValue}</Text>
      )}
    </View>
  );
}

const makeStyles = (palette: NativeThemePalette, stellar = false) => StyleSheet.create({
  card: {
    backgroundColor: palette.colors.bgCard,
    borderColor: palette.colors.border,
    borderWidth: 1,
    borderRadius: stellar ? 17 : palette.borderRadius.md,
    padding: stellar ? 16 : palette.spacing.md,
    flex: 1,
    marginHorizontal: 4,
    minWidth: 100,
  },
  label: {
    color: palette.colors.textMuted,
    fontSize: 9,
    fontWeight: '700',
    letterSpacing: 0.5,
    marginBottom: 4,
  },
  value: {
    fontSize: stellar ? 20 : 16,
    fontWeight: '800',
    fontFamily: palette.fonts.mono,
  },
  subValue: {
    color: palette.colors.textDim,
    fontSize: 10,
    marginTop: 2,
    fontFamily: palette.fonts.mono,
  },
});
