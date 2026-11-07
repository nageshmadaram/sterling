import {describe,expect,it} from 'vitest';
import {accountTierName,isAccountTier,tierMatchesFilter} from './accountTier';

describe('server-reported Sterling account tiers',()=>{
 it('accepts only exact tier identifiers',()=>{
  expect(isAccountTier('basic')).toBe(true);
  expect(isAccountTier('pro')).toBe(true);
  expect(isAccountTier('pro_plus')).toBe(true);
  for(const unknown of [null,undefined,'admin','premium','pro+','',{},false]){
   expect(isAccountTier(unknown)).toBe(false);
   expect(accountTierName(unknown)).toBe('Tier unverified');
  }
 });
 it('filters role and tier metadata without granting any capabilities',()=>{
  expect(tierMatchesFilter('pro_plus','user','pro_plus')).toBe(true);
  expect(tierMatchesFilter('basic','user','pro_plus')).toBe(false);
  expect(tierMatchesFilter('admin','admin','unknown')).toBe(false);
  expect(tierMatchesFilter('premium','user','unknown')).toBe(true);
  expect(tierMatchesFilter(undefined,'user','unknown')).toBe(true);
  expect(tierMatchesFilter(undefined,'admin','all')).toBe(true);
 });
});
