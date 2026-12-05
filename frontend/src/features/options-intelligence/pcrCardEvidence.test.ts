import {expect,it} from 'vitest';
import {formatChange,readIntelligence} from './pcrCardEvidence';
import type {Card} from './PcrAutomaticScan';
it('formats consistent signed numbers without an arrow or signed zero',()=>{
 expect(formatChange(2.8,true)).toEqual({text:'+2.80',tone:'up'});
 expect(formatChange(-.59,true)).toEqual({text:'−0.59',tone:'down'});
 expect(formatChange(0,true)).toEqual({text:'0.00',tone:'neutral'});
 expect(formatChange(-.001,true)).toEqual({text:'−<0.01',tone:'down'});
 expect(formatChange(12600)).toEqual({text:'+12,600',tone:'up'});
});
it('does not accept an evidence object for an unrelated or invalid card',()=>{
 expect(readIntelligence({intelligence:null} as Card)).toBeNull();
});
