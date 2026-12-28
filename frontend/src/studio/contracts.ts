export type Edition = 'current' | 'studio';
export type Domain = 'shell' | 'kite' | 'tv' | 'radio';
export type Tone = 'light' | 'dark' | 'system';
export type Identity = Readonly<{user:string;tenant:string|null}>;
export type Pref = Readonly<{schema:1;edition:Edition;tone:Tone;density:'comfortable'|'compact';inspectorWidth:number;pinned:boolean;revision:number}>;
export type ApplyResult = 'applied' | 'session-only' | 'cancelled' | 'blocked' | 'failed';
export type MediaEdition = Readonly<{edition:Edition;tone:'light'|'dark';reducedMotion:boolean;revision:number;layoutWidth?:number}>;
export type Region<T> = {kind:'loading'} | {kind:'denied'} | {kind:'empty';filtered:boolean} | {kind:'error';message:string} | {kind:'ready'|'stale'|'refreshing'|'partial';data:T;asOf:number|null};
