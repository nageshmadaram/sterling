import {afterEach,describe,expect,it} from 'vitest';
import {useStore} from '../src/store/useStore';

afterEach(()=>useStore.setState({theme:'dark',themeRevision:0}));

describe('native theme selection lifecycle',()=>{
  it('increments revision even when reselecting the existing theme',()=>{
    useStore.setState({theme:'dark',themeRevision:0});
    useStore.getState().setTheme('dark');
    expect(useStore.getState()).toMatchObject({theme:'dark',themeRevision:1});
    useStore.getState().setTheme('stellar');
    expect(useStore.getState()).toMatchObject({theme:'stellar',themeRevision:2});
  });
  it('retains Stellar family when toggling, while versioning every selection',()=>{
    useStore.setState({theme:'stellar',themeRevision:7});
    useStore.getState().toggleTheme();
    expect(useStore.getState()).toMatchObject({theme:'stellar-dark',themeRevision:8});
    useStore.getState().toggleTheme();
    expect(useStore.getState()).toMatchObject({theme:'stellar',themeRevision:9});
  });
  it('keeps the historical three-mode cycle when Stellar is not selected',()=>{
    useStore.setState({theme:'dark',themeRevision:0});
    useStore.getState().toggleTheme();
    expect(useStore.getState().theme).toBe('grey');
    useStore.getState().toggleTheme();
    expect(useStore.getState().theme).toBe('light');
    useStore.getState().toggleTheme();
    expect(useStore.getState()).toMatchObject({theme:'dark',themeRevision:3});
  });
});
