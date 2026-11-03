import {beforeEach,expect,it} from 'vitest';
import {
  DEFAULT_EXPERIENCE_OPTIONS,DEFAULT_MOBILE_BAR_VISIBLE,EXPERIENCE_KEY,
  MOBILE_BAR_ITEMS,normalizeExperienceOptions,readExperienceOptions,useExperienceOptions,
} from '../../../store/useExperienceOptions';

beforeEach(()=>{
  localStorage.clear();
  useExperienceOptions.setState({options:readExperienceOptions()});
});

it('migrates legacy experience records with Home, Signals and Watchlist only',()=>{
  const legacy=normalizeExperienceOptions({navHidden:['astro']});
  expect(legacy.mobileBarOrder).toEqual(MOBILE_BAR_ITEMS.map(([id])=>id));
  expect(legacy.mobileBarOrder.filter(id=>!legacy.mobileBarHidden.includes(id))).toEqual(DEFAULT_MOBILE_BAR_VISIBLE);
  expect(legacy.mobileBarHidden).toContain('terminal');
  expect(legacy.mobileBarHidden).toContain('replay');
  expect(legacy.mobilePnlVisible).toBe(false);
});

it('normalizes invalid and duplicate ids without eliminating all bottom navigation',()=>{
  const options=normalizeExperienceOptions({
    mobileBarOrder:['orders','orders','__invalid__','signals'],
    mobileBarHidden: (MOBILE_BAR_ITEMS.map(([id]) => id) as any[]).concat('unknown'),
  });
  expect(options.mobileBarOrder[0]).toBe('orders');
  expect(options.mobileBarOrder[1]).toBe('signals');
  expect(new Set(options.mobileBarOrder).size).toBe(MOBILE_BAR_ITEMS.length);
  expect(options.mobileBarOrder).not.toContain('__invalid__');
  expect(options.mobileBarHidden).not.toContain('dashboard');
});

it('persists independent bottom-bar choices without changing desktop navigation',()=>{
  useExperienceOptions.getState().update({
    mobileBarOrder:['orders',...DEFAULT_EXPERIENCE_OPTIONS.mobileBarOrder.filter(id=>id!=='orders')],
    mobileBarHidden:DEFAULT_EXPERIENCE_OPTIONS.mobileBarHidden.filter(id=>id!=='orders'),
  });
  const fromDisk=JSON.parse(localStorage.getItem(EXPERIENCE_KEY)!);
  expect(fromDisk.mobileBarOrder[0]).toBe('orders');
  expect(fromDisk.mobileBarHidden).not.toContain('orders');
  expect(fromDisk.navOrder).toEqual(DEFAULT_EXPERIENCE_OPTIONS.navOrder);
  expect(fromDisk.navHidden).toEqual(DEFAULT_EXPERIENCE_OPTIONS.navHidden);
});

it('persists the separate Live P&L option and never enables it from a truthy string',()=>{
  expect(DEFAULT_EXPERIENCE_OPTIONS.mobilePnlVisible).toBe(false);
  expect(normalizeExperienceOptions({mobilePnlVisible:'true'}).mobilePnlVisible).toBe(false);
  useExperienceOptions.getState().update({mobilePnlVisible:true});
  expect(useExperienceOptions.getState().options.mobilePnlVisible).toBe(true);
  expect(JSON.parse(localStorage.getItem(EXPERIENCE_KEY)!).mobilePnlVisible).toBe(true);
  expect(readExperienceOptions().mobilePnlVisible).toBe(true);
  useExperienceOptions.getState().update({mobilePnlVisible:false});
  expect(readExperienceOptions().mobilePnlVisible).toBe(false);
});
