/**
 * Sterling-original IV strike slice built from the authenticated option-chain
 * response. No external volatility surface, interpolation or invented IV points.
 */
export type RawIvLeg={iv?:unknown}|null|undefined;
export type RawIvStrike={strike:number;call?:RawIvLeg;put?:RawIvLeg};
export type SmileRow={strike:number;callIv:number|null;putIv:number|null};
export type ObservedSmile={
  rows:SmileRow[];
  callCount:number;
  putCount:number;
  unavailable:number;
  minStrike:number;
  maxStrike:number;
  maxIv:number;
};

/** Quotes report annualised IV in percentage points. Missing and zero IV are
 * unavailable, not evidence that implied volatility is zero.
 */
function validIv(value:unknown):number|null {
  return typeof value==='number'&&Number.isFinite(value)&&value>0&&value<=1000
    ?value:null;
}

export function observedVolatilitySmile(
  input:readonly RawIvStrike[],
):ObservedSmile|null {
  if(!Array.isArray(input)||!input.length)return null;
  const seen=new Set<number>();
  const rows:SmileRow[]=[];
  let callCount=0,putCount=0,unavailable=0,maxIv=0;
  for(const item of input){
    if(!item||typeof item.strike!=='number'||!Number.isFinite(item.strike)||
      item.strike<=0||seen.has(item.strike))return null;
    seen.add(item.strike);
    const callIv=validIv(item.call?.iv);
    const putIv=validIv(item.put?.iv);
    if(callIv!==null){callCount++;maxIv=Math.max(maxIv,callIv);}
    if(putIv!==null){putCount++;maxIv=Math.max(maxIv,putIv);}
    if(callIv===null&&putIv===null)unavailable++;
    rows.push({strike:item.strike,callIv,putIv});
  }
  rows.sort((a,b)=>a.strike-b.strike);
  if(!callCount&&!putCount)return null;
  return {
    rows,callCount,putCount,unavailable,
    minStrike:rows[0].strike,maxStrike:rows[rows.length-1].strike,maxIv,
  };
}

/** Split at every missing observation to avoid drawing interpolated segments
 * across absent contracts. Invariant: geometry does not create new IV values.
 */
export function smileLineSegments(
  rows:readonly SmileRow[],
  side:'callIv'|'putIv',
  x:(strike:number)=>number,y:(iv:number)=>number,
):string[] {
  const segments:string[]=[];
  let current:string[]=[];
  for(const row of rows){
    const iv=row[side];
    if(iv===null||!Number.isFinite(iv)){
      if(current.length>1)segments.push(current.join(' '));
      current=[];
      continue;
    }
    current.push((current.length?'L':'M')+x(row.strike).toFixed(2)+' '+y(iv).toFixed(2));
  }
  if(current.length>1)segments.push(current.join(' '));
  return segments;
}
