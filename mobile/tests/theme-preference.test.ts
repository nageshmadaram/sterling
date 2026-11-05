import {beforeEach,describe,expect,it,vi} from 'vitest';

const storage=vi.hoisted(()=>({
  getItem:vi.fn(),
  setItem:vi.fn(),
}));
vi.mock('@react-native-async-storage/async-storage',()=>({default:storage}));

import {isNativeThemeName,loadNativeTheme,saveNativeTheme,NATIVE_THEME_KEY} from '../src/services/themePreference';
import type {NativeThemeName} from '../src/styles/theme';

beforeEach(()=>{storage.getItem.mockReset();storage.setItem.mockReset();});

describe('device-local appearance persistence',()=>{
  it('accepts only registered theme IDs',()=>{
    for(const mode of ['light','dark','grey','stellar','stellar-dark'])expect(isNativeThemeName(mode)).toBe(true);
    for(const value of [null,undefined,'','investology','unknown',42,{},'__proto__'])
      expect(isNativeThemeName(value)).toBe(false);
  });
  it('restores a valid Stellar variant without reading credentials or trading state',async()=>{
    storage.getItem.mockResolvedValue('stellar-dark');
    await expect(loadNativeTheme()).resolves.toBe('stellar-dark');
    expect(storage.getItem).toHaveBeenCalledOnce();
    expect(storage.getItem).toHaveBeenCalledWith(NATIVE_THEME_KEY);
  });
  it('ignores corrupt and unavailable storage',async()=>{
    storage.getItem.mockResolvedValue('not-a-theme');
    await expect(loadNativeTheme()).resolves.toBeNull();
    storage.getItem.mockRejectedValue(new Error('storage unavailable'));
    await expect(loadNativeTheme()).resolves.toBeNull();
  });
  it('persists only the appearance value and never sensitive account information',async()=>{
    storage.setItem.mockResolvedValue(undefined);
    await saveNativeTheme('stellar');
    expect(storage.setItem).toHaveBeenCalledWith(NATIVE_THEME_KEY,'stellar');
    storage.setItem.mockClear();
    await saveNativeTheme('unknown' as NativeThemeName);
    expect(storage.setItem).not.toHaveBeenCalled();
  });
  it('does not block the interface when persistence fails',async()=>{
    storage.setItem.mockRejectedValue(new Error('full storage'));
    await expect(saveNativeTheme('stellar-dark')).resolves.toBeUndefined();
  });
});
