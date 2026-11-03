import {expect,it} from 'vitest';
import {normalizeLiveStatus,type LiveStatusResult} from '../../../hooks/useLiveStatus';
import {footerHealth} from '../MobileFooterToggle';

const verified=(over:Record<string,unknown>={}):LiveStatusResult=>({
  available:true,
  status:normalizeLiveStatus({
    safe_mode:{state:'NORMAL',triggers:[]},
    live_execution:{enabled:true,kill_switch:false},
    recovery_state:'NORMAL',
    exposure_observation:{observed:true,fresh:true,age_s:1},
    ...over,
  })!,
});

it('only shows green with a verified broker and healthy live safety state',()=>{
  expect(footerHealth({connected:true},verified()).tone).toBe('success');
  expect(footerHealth({connected:true},undefined).tone).toBe('warning');
  expect(footerHealth({connected:true},{available:false,status:null}).tone).toBe('warning');
  expect(footerHealth(undefined,verified()).tone).toBe('warning');
  expect(footerHealth({connected:false,transient:true},verified()).tone).toBe('warning');
});
it('shows red for confirmed connection loss, kill switch, safe mode or recovery',()=>{
  expect(footerHealth({connected:false},verified()).tone).toBe('error');
  expect(footerHealth({connected:true},verified({operator_kill_switch:{enabled:true}})).tone).toBe('error');
  expect(footerHealth({connected:true},verified({safe_mode:{state:'SAFE_MODE'}})).tone).toBe('error');
  expect(footerHealth({connected:true},verified({recovery_state:'RECOVERY_REQUIRED'})).tone).toBe('error');
});
it('does not mistake entries disabled, unknown safeguards or stale exposure for success',()=>{
  expect(footerHealth({connected:true},verified({live_execution:false})).tone).toBe('warning');
  expect(footerHealth({connected:true},verified({safe_mode:{state:'UNKNOWN'}})).tone).toBe('error');
  expect(footerHealth({connected:true},verified({safe_mode:{state:'NORMAL'},live_execution:{enabled:true}})).tone).toBe('warning');
  expect(footerHealth({connected:true},verified({exposure_observation:{fresh:false,observed:true}})).tone).toBe('warning');
});

it('reflects critical alerts, order errors, warning alerts and unknown alert feeds',()=>{
  const kite={connected:true}, live=verified();
  expect(footerHealth(kite,live,{known:true,critical:1,warnings:0,errors:0}).tone).toBe('error');
  expect(footerHealth(kite,live,{known:true,critical:0,warnings:0,errors:2}).tone).toBe('error');
  expect(footerHealth(kite,live,{known:true,critical:0,warnings:1,errors:0}).tone).toBe('warning');
  expect(footerHealth(kite,live,{known:false,critical:0,warnings:0,errors:0}).tone).toBe('warning');
  expect(footerHealth(kite,live,{known:true,critical:0,warnings:0,errors:0}).tone).toBe('success');
});
it('refuses a green all-clear when recovery state is absent',()=>{
  expect(footerHealth({connected:true},verified({recovery_state:null})).tone).toBe('warning');
});
