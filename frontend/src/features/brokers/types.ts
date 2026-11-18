export type BrokerId='upstox'|'fyers'|'dhan';
export type BrokerConnection={id:string;broker:BrokerId;label:string;expected_client:string;broker_user:string;revision:number;status:'disconnected'|'login_pending'|'connected'|'verification_due'|'reconnect_required'|'archived';verified_at_ms:number|null;session_recheck_after_ms:number|null;credentials_saved:boolean;research_only:true};
export type BrokerProvider={id:BrokerId;name:string;login:'oauth'|'access_token';setup_url:string;redirect_uri?:string|null;research_only:true};
export type BrokerInventory={owner_id:string;permission:{enabled:boolean;revision:number;expires_at_ms:number|null};providers:BrokerProvider[];connections:BrokerConnection[]};
const ids=['upstox','fyers','dhan'];
const timestamp=(v:unknown)=>v===null||(typeof v==='number'&&Number.isSafeInteger(v)&&v>=0);
export function validInventory(value:unknown):value is BrokerInventory{
  if(!value||typeof value!=='object')return false;
  const v=value as BrokerInventory;
  if(typeof v.owner_id!=='string'||!v.owner_id||typeof v.permission?.enabled!=='boolean'||!Array.isArray(v.providers)||v.providers.length!==3||new Set(v.providers.map(p=>p?.id)).size!==3||!Array.isArray(v.connections)||v.connections.length>200)return false;
  if(!v.providers.every(p=>p&&ids.includes(p.id)&&typeof p.name==='string'&&typeof p.setup_url==='string'&&p.research_only===true&&(p.login===(p.id==='dhan'?'access_token':'oauth'))))return false;
  if(new Set(v.connections.map(c=>c?.id)).size!==v.connections.length)return false;
  return v.connections.every(c=>c&&ids.includes(c.broker)&&typeof c.id==='string'&&/^BRK-[a-f0-9]{24}$/.test(c.id)&&Number.isSafeInteger(c.revision)&&c.revision>0&&c.research_only===true&&typeof c.label==='string'&&typeof c.expected_client==='string'&&typeof c.broker_user==='string'&&typeof c.credentials_saved==='boolean'&&timestamp(c.verified_at_ms)&&timestamp(c.session_recheck_after_ms)&&['disconnected','login_pending','connected','verification_due','reconnect_required','archived'].includes(c.status));
}
export function safeLoginUrl(value:string,broker:BrokerId):boolean{
  if(broker==='dhan')return false;
  try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&u.hostname===(broker==='upstox'?'api.upstox.com':'api-t1.fyers.in')&&u.pathname===(broker==='upstox'?'/v2/login/authorization/dialog':'/api/v3/generate-authcode')&&!!u.searchParams.get('state');}catch{return false;}
}
export const brokerName=(id:BrokerId)=>({upstox:'Upstox',fyers:'FYERS',dhan:'Dhan'})[id];

export const brokerGuide=(id:BrokerId)=>({upstox:'https://upstox.com/developer/api-documentation/authentication/',fyers:'https://myapi.fyers.in/',dhan:'https://dhanhq.co/docs/v2/authentication/'})[id];
