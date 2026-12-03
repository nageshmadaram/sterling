import {describe,it,expect} from 'vitest';
import {explicitNumber,replaySequence} from './pcrReplaySelection';
const rows=Array.from({length:5},(_,i)=>({id:String(i).repeat(64),asof_ms:1000+i}));
describe('PCR replay selection',()=>{
  it('includes every observation between the chosen endpoints',()=>{
    expect(replaySequence(rows,rows[1].id,rows[4].id)).toEqual(rows.slice(1).map(r=>r.id));
    expect(replaySequence(rows,rows[4].id,rows[0].id)).toBeNull();
    expect(replaySequence(rows,rows[0].id,rows[1].id)).toBeNull();
  });
  it('rejects tied times or malformed identity without reordering',()=>{
    expect(replaySequence([rows[0],{...rows[1],asof_ms:1000},rows[2]],rows[0].id,rows[2].id)).toBeNull();
    expect(replaySequence([rows[0],{...rows[1],id:'bad'},rows[2]],rows[0].id,rows[2].id)).toBeNull();
  });
  it('distinguishes explicit zero from omitted costs',()=>{
    expect(explicitNumber('',0,100)).toBeNull();expect(explicitNumber('0',0,100)).toBe(0);
    expect(explicitNumber('1.5',1,20,true)).toBeNull();expect(explicitNumber('Infinity',0,100)).toBeNull();
  });
});
