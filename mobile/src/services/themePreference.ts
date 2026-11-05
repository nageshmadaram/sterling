/**
 * Device-local, presentation-only theme preference.
 * No broker credentials, trading mode or account identifiers are persisted.
 * The stored value is allowlisted to avoid corrupt/old values entering UI state.
 */
import AsyncStorage from '@react-native-async-storage/async-storage';
import type { NativeThemeName } from '../styles/theme';
import { useStore } from '../store/useStore';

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

/**
 * Commit a completed cold-start read only when no selection has occurred.
 * Comparing the visible theme is insufficient: reselecting that same theme
 * must still defeat an older asynchronous storage read.
 */
export function restoreNativeThemeIfUntouched(
  saved: NativeThemeName | null,
  initialRevision: number,
): boolean {
  if (!saved || !isNativeThemeName(saved)) return false;
  const state = useStore.getState();
  if (state.themeRevision !== initialRevision) return false;
  state.setTheme(saved);
  return true;
}

/**
 * Observe every deliberate theme selection, regardless of which control
 * initiated it. Revision changes distinguish theme selections from unrelated
 * store updates and also capture reselecting an existing theme.
 *
 * The caller owns the subscription lifetime. Restored preferences may be
 * written back unchanged, but an in-flight restore cannot overwrite a later
 * user selection because RootLayout checks the selection revision.
 */
export function watchNativeThemeSelections(): () => void {
  let lastRevision = useStore.getState().themeRevision;
  return useStore.subscribe(state => {
    if (state.themeRevision === lastRevision) return;
    lastRevision = state.themeRevision;
    void saveNativeTheme(state.theme);
  });
}
