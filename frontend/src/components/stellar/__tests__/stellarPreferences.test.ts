import {afterEach,beforeEach,expect,it,vi} from 'vitest';

const KEY='sterling.stellar.workspace.v1';
beforeEach(()=>{vi.resetModules();localStorage.clear();});
afterEach(()=>localStorage.clear());

it('gives existing installations a collapsed System group while preserving their saved layout',async()=>{
  localStorage.setItem(KEY,JSON.stringify({collapsed:true,density:'compact',research:false,researchTab:'watchlist',terminal:true}));
  const {useStellarPreferences}=await import('../stellarPreferences');
  expect(useStellarPreferences.getState()).toMatchObject({collapsed:true,density:'compact',research:false,researchTab:'watchlist',terminal:true,expandedGroups:{Trading:false,Research:false,System:false}});
});

it('restores chosen section states after a fresh store load',async()=>{
  const first=await import('../stellarPreferences');
  first.useStellarPreferences.getState().update({expandedGroups:{Trading:false,Research:true,System:true},density:'compact'});
  vi.resetModules();
  const second=await import('../stellarPreferences');
  expect(second.useStellarPreferences.getState()).toMatchObject({density:'compact',expandedGroups:{Trading:false,Research:true,System:true}});
});

it('starts with secondary panels closed while preserving an explicit saved choice',async()=>{
  const {normalizeWorkbenchPreferences}=await import('../workbenchPreferences');
  expect(normalizeWorkbenchPreferences(null).research).toBe(false);
  expect(normalizeWorkbenchPreferences({research:true}).research).toBe(true);
});
