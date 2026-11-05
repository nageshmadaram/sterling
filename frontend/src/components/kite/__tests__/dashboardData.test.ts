import {describe,it,expect} from 'vitest';
import {dashboardState,finiteValue,holdingTotals,openPosition,positionPnl,quoteChangePercent} from '../dashboardData';

describe('verified broker display values',()=>{
 it('keeps legitimate zero and negatives but rejects missing and malformed data',()=>{
  for(const value of [null,undefined,'',' ',[],{},true,NaN,Infinity,'n/a'])expect(finiteValue(value)).toBeNull();
  expect(finiteValue(0)).toBe(0);expect(finiteValue('-12.5')).toBe(-12.5);
 });
 it('does not invent portfolio value or a loss from a missing last price',()=>{
  expect(holdingTotals([{quantity:2,average_price:100}])).toEqual({investment:200,current:null,pnl:null});
  expect(holdingTotals([{quantity:0}])).toEqual({investment:0,current:0,pnl:0});
  expect(holdingTotals([{quantity:2,average_price:100,last_price:120}])).toEqual({investment:200,current:240,pnl:40});
  expect(holdingTotals([{quantity:2,last_price:120}])).toEqual({investment:null,current:240,pnl:null});
 });
 it('treats zero quantity as closed and missing P&L as unknown',()=>{
  expect(openPosition({quantity:0,net_quantity:10})).toBe(false);
  expect(openPosition({quantity:-3})).toBe(true);
  expect(openPosition({})).toBe(false);
  expect(positionPnl({pnl:0,m2m:80})).toBe(0);
  expect(positionPnl({})).toBeNull();expect(positionPnl({pnl:'bad'})).toBeNull();
 });
 it('derives percentage movement from the last close without treating absolute net_change as percent',()=>{
  expect(quoteChangePercent({last_price:110,ohlc:{close:100},net_change:10})).toBe(10);
  expect(quoteChangePercent({last_price:55,ohlc:{close:50},change:999})).toBe(10);
  expect(quoteChangePercent({last_price:110,net_change:10})).toBeNull();
  expect(quoteChangePercent({change:null})).toBeNull();
  expect(quoteChangePercent({change:0})).toBe(0);
 });
});

describe('data availability language',()=>{
 it('separates checking, offline, failed, stale and confirmed results',()=>{
  expect(dashboardState({connected:false,loading:true,error:false,hasData:false})).toBe('loading');
  expect(dashboardState({connected:false,loading:false,error:false,hasData:true})).toBe('offline');
  expect(dashboardState({connected:true,loading:false,error:true,hasData:false})).toBe('unavailable');
  expect(dashboardState({connected:true,loading:false,error:true,hasData:true})).toBe('stale');
  expect(dashboardState({connected:true,loading:false,error:false,hasData:true})).toBe('ready');
 });
});
