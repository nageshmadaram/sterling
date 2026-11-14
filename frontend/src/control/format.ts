/** Display only. Missing/nonfinite observations are never coerced to a measured zero. */
export function observedNumber(value:unknown):number|null {
 if(value===null||value===undefined||value===''||typeof value==='boolean')return null;
 const n=typeof value==='number'?value:typeof value==='string'?Number(value):NaN;
 return Number.isFinite(n)?n:null;
}
export function financialFigure(value:unknown,digits=2):string {
 const n=observedNumber(value);
 return n===null?'—':n.toLocaleString('en-IN',{minimumFractionDigits:digits,maximumFractionDigits:digits});
}
