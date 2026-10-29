/** Same-process output parity and table-formatting CPU benchmark; Node strips TS types. */
import fs from'node:fs';import os from'node:os';import path from'node:path';import{execFileSync}from'node:child_process';import{pathToFileURL}from'node:url';import assert from'node:assert/strict';
const root=process.cwd(),temp=fs.mkdtempSync(path.join(os.tmpdir(),'sterling-format-')),base=process.env.FORMAT_BASE||'20aa0621b';
try{
 const files=['frontend/src/lib/format.ts','frontend/src/components/kite/board/boardTypes.ts'],old=[],next=[];
 for(let i=0;i<files.length;i++){const file=path.join(temp,i+'.ts');fs.writeFileSync(file,execFileSync('git',['show',base+':'+files[i]]));old.push(await import(pathToFileURL(file)));next.push(await import(pathToFileURL(path.join(root,files[i]))));}
 const input=[null,undefined,NaN,Infinity,-Infinity,-0,-.004,-43.75,0,1,1234.56789,12345678,'100','bad'];
 for(const decimals of[0,1,2,3,7,12,20])for(const value of input)for(const fn of['fmtPx','fmtMoney','fmtPnl'])assert.equal(next[0][fn](value,decimals),old[0][fn](value,decimals));
 const at=Date.UTC(2026,9,29,9),now=at+17*60000;
 for(const ms of[at,at-86400000,Date.UTC(2025,11,31,20),0,NaN,1e100]){assert.deepEqual(next[1].parentStamp(ms,now),old[1].parentStamp(ms,now));assert.equal(next[1].hhmmss(ms),old[1].hhmmss(ms));}
 for(const key of['2026-10-29','2025-12-31','invalid','999999999-12-31'])assert.equal(next[1].sessionDayDate(key,now),old[1].sessionDayDate(key,now));
 function run(modules){let chars=0;const start=performance.now();for(let i=0;i<3000;i++){const value=12345.125+i/100;chars+=modules[0].fmtPx(value).length+modules[0].fmtMoney(value).length+modules[0].fmtPnl(-value).length;chars+=modules[1].parentStamp(at+i*1000,now).absolute.length+modules[1].hhmmss(at+i*1000).length+modules[1].sessionDayDate('2026-10-29',now).length;}return{ms:performance.now()-start,chars};}
 const before=[],after=[];for(let i=0;i<3;i++){before.push(run(old));after.push(run(next));}assert.equal(before[0].chars,after[0].chars);
 const median=rows=>rows.map(r=>r.ms).sort((a,b)=>a-b)[1],result={base,scope:'3000 table rows × six formatting calls; three same-process trials; exact edge-case output parity. CPU microbenchmark, not phone latency.',before,after,before_median_ms:median(before),after_median_ms:median(after),speedup:median(before)/median(after)};fs.writeFileSync('.runtime/responsiveness/formatter-benchmark.json',JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify(result));
}finally{fs.rmSync(temp,{recursive:true,force:true});}
