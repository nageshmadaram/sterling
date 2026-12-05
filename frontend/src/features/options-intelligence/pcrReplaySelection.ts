export type ReplayIndexRow={id:string;asof_ms:number};
export function replaySequence(rows:readonly ReplayIndexRow[],start:string,end:string):string[]|null {
  const a=rows.findIndex(r=>r.id===start),b=rows.findIndex(r=>r.id===end);
  if(a<0||b<a||b-a+1<3||b-a+1>120)return null;
  const selected=rows.slice(a,b+1);
  if(selected.some((r,i)=>! /^[a-f0-9]{64}$/.test(r.id)||!Number.isSafeInteger(r.asof_ms)||r.asof_ms<=0||
     (i>0&&r.asof_ms<=selected[i-1].asof_ms))||new Set(selected.map(r=>r.id)).size!==selected.length)return null;
  return selected.map(r=>r.id);
}
export function explicitNumber(value:string,min:number,max:number,integer=false):number|null{
  if(!value.trim())return null;
  const x=Number(value);
  return Number.isFinite(x)&&x>=min&&x<=max&&(!integer||Number.isSafeInteger(x))?x:null;
}
