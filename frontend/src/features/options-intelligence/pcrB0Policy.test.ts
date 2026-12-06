import {expect,it} from 'vitest';
import {b0Features,b0Fields,parseB0Policy,validB0Policy} from './pcrB0Policy';
it('requires explicit definitions for all six principles in both directions',()=>{
 const values:Record<string,string>={};
 expect(parseB0Policy(values)).toBeNull();
 for(const side of ['call','put'])for(const g of b0Features){
  values[side+'_'+g+'_field']=b0Fields[g][0];
  values[side+'_'+g+'_op']='gte';values[side+'_'+g+'_value']='0';
 }
 const p=parseB0Policy(values);
 expect(p).not.toBeNull();expect(validB0Policy(p)).toBe(true);
 values.call_price_oi_value='';expect(parseB0Policy(values)).toBeNull();
 values.call_price_oi_value='NaN';expect(parseB0Policy(values)).toBeNull();
});
