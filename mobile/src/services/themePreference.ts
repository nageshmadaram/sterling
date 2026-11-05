/**
 * Device-local, presentation-only theme preference.
 * No broker credentials, trading mode or account identifiers are persisted.
 * The stored value is allowlisted to avoid corrupt/old values entering UI state.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import type { NativeThemeName } from '../styles/theme';

export const NATIVE_THEME_KEY = 'sterling.mobile.appearance.theme.v1';
const ALLOWED = ['light','dark','grey','stellar','stellar-dark'] as const satisfies readonly NativeThemeName[];

export const isNativeThemeName = (value: unknown): value is NativeThemeName =>
  typeof value === 'string' && (ALLOWED as readonly string[]).includes(value);

export async function loadNativeTheme(): Promise<NativeThemeName | null> {
  try {
    const value = await AsyncStorage.getItem(NATIVE_THEME_KEY);
    return isNativeThemeName(value) ? value : null;
  } catch {
    return null;
  }
}

// Serializing writes prevents a slow prior selection from overwriting
// the user's most recent theme when native storage resolves out of order.
let lastWrite: Promise<void> = Promise.resolve();

export async function saveNativeTheme(value: NativeThemeName): Promise<void> {
  if (!isNativeThemeName(value)) return;
  const write = lastWrite.then(async () => {
    try {
      await AsyncStorage.setItem(NATIVE_THEME_KEY, value);
    } catch {
      // Storage failures must not block theme switching or navigation.
    }
  });
  lastWrite = write;
  await write;
}
