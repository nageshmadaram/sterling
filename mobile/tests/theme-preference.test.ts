import {beforeEach,describe,expect,it,vi} from 'vitest';

const storage=vi.hoisted(()=>({
  getItem:vi.fn(),
  setItem:vi.fn(),
}));
vi.mock('@react-native-async-storage/async-storage',()=>({default:storage}));

import {isNativeThemeName,loadNativeTheme,saveNativeTheme,watchNativeThemeSelections,NATIVE_THEME_KEY} from '../src/services/themePreference';
import {useStore} from '../src/store/useStore';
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
  it('serializes rapid selections so a slow earlier write cannot win',async()=>{
    let completeFirst: () => void = () => {};
    storage.setItem.mockImplementationOnce(() => new Promise<void>(resolve => { completeFirst = resolve; }))
      .mockResolvedValueOnce(undefined);
    const first=saveNativeTheme('stellar');
    const second=saveNativeTheme('stellar-dark');
    await vi.waitFor(()=>expect(storage.setItem).toHaveBeenCalledTimes(1));
    completeFirst();
    await Promise.all([first,second]);
    expect(storage.setItem.mock.calls).toEqual([
      [NATIVE_THEME_KEY,'stellar'],
      [NATIVE_THEME_KEY,'stellar-dark'],
    ]);
  });
  it('persists store selections and toggles, but not unrelated account/store state', async () => {
    storage.setItem.mockResolvedValue(undefined);
    useStore.setState({theme:'dark',themeRevision:0});
    const unsubscribe = watchNativeThemeSelections();
    try {
      useStore.getState().setTheme('stellar');
      useStore.getState().setSelectedUnderlying('BANKNIFTY');
      useStore.getState().toggleTheme();
      await vi.waitFor(() => expect(storage.setItem).toHaveBeenCalledTimes(2));
      expect(storage.setItem.mock.calls).toEqual([
        [NATIVE_THEME_KEY,'stellar'],
        [NATIVE_THEME_KEY,'stellar-dark'],
      ]);
    } finally {
      unsubscribe();
      useStore.setState({theme:'dark',themeRevision:0,selectedUnderlying:'NIFTY'});
    }
  });

  it('stops persisting changes after the owning layout unmounts', async () => {
    storage.setItem.mockResolvedValue(undefined);
    useStore.setState({theme:'dark',themeRevision:0});
    const unsubscribe = watchNativeThemeSelections();
    unsubscribe();
    useStore.getState().setTheme('stellar');
    await Promise.resolve();
    expect(storage.setItem).not.toHaveBeenCalled();
    useStore.setState({theme:'dark',themeRevision:0});
  });
  it('does not block the interface when persistence fails',async()=>{
    storage.setItem.mockRejectedValue(new Error('full storage'));
    await expect(saveNativeTheme('stellar-dark')).resolves.toBeUndefined();
  });
});
